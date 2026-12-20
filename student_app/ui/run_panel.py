"""Kod sorusunun altındaki "Derle ve Test Et" / "Karmaşıklığı Ölç" paneli. (Sahibi: C)

Panel ağdan habersizdir: düğmeye basılınca run_requested / measure_requested sinyali yayar,
sonucu ExamView'dan show_run_result / show_measure_result ile alır. Her kod sorusunun kendi
paneli vardır; bu yüzden sorular arasında gezinince son sonuç ekranda kalır.
"""

from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from shared import config
from shared.protocol import MeasureResult, RunResult, TestResultForStudent
from student_app.ui.style import repolish

RUN_BUSY_TEXT = "Derleniyor ve test ediliyor…"
MEASURE_BUSY_TEXT = "Ölçülüyor… (sıra varsa 1–2 dakika sürebilir)"
RUN_TIMEOUT_TEXT = "Sunucu yoğun, biraz sonra tekrar deneyin."
MEASURE_TIMEOUT_TEXT = "Ölçüm sırası çok uzun, biraz sonra tekrar deneyin."
MEASURE_EXPLANATION = (
    "Girdi büyüdükçe programının süresinin nasıl arttığına bakılarak hesaplandı. "
    "Puanın bir kısmı buna göre verilir."
)
HIDDEN_TEXT = "Bu testin ayrıntıları gizlidir."
STALE_TEXT = "Kod değişti, tekrar ölçün"
RUN_STALE_TEXT = "Kod değişti, tekrar test edin"

STATUS_TEXT = {
    "passed": "✓ Geçti",
    "wrong_answer": "✗ Yanlış çıktı",
    "time_limit": "⏱ Süre aşıldı",
    "memory_limit": "Bellek aşıldı",
    "runtime_error": "Çalışma hatası",
}
FIT_SYMBOL = {1: ("✓", "ok"), 0.5: ("~", "warning"), 0: ("✗", "danger")}
ROW_HEIGHT = 26
MAX_TABLE_ROWS = 8  # daha fazlası tablonun içinde kaydırılır


def set_line(label: QLabel, text: str, level: str) -> None:
    """Etiketin metnini ve renk seviyesini (ok / warning / danger / busy) değiştirir."""
    label.setText(text)
    label.setProperty("level", level)
    repolish(label)


def _make_label(object_name: str = "runLine") -> QLabel:
    label = QLabel()
    label.setObjectName(object_name)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    label.hide()
    return label


def _make_text_box(object_name: str, min_height: int = 60) -> QPlainTextEdit:
    """Eşit genişlikli, salt okunur, kopyalanabilir metin kutusu."""
    box = QPlainTextEdit()
    box.setObjectName(object_name)
    box.setReadOnly(True)
    box.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
    box.setMinimumHeight(min_height)
    return box


def _make_table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.hide()
    return table


def _fit_table_height(table: QTableWidget) -> None:
    rows = min(table.rowCount(), MAX_TABLE_ROWS)
    table.setFixedHeight(table.horizontalHeader().height() + rows * ROW_HEIGHT + 4)


def _cell(text: str, align_center: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    if align_center:
        item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    return item


def _fit_text(value: float | int | None, decimals: int = 0) -> str:
    if value is None:
        return "—"
    return f"{value:.{decimals}f}" if decimals else f"{value:g}"


class RunPanel(QWidget):
    run_requested = Signal(str)      # editördeki kod
    measure_requested = Signal(str)

    def __init__(self, get_code: Callable[[], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._get_code = get_code
        self._online = False
        self._locked = False
        self._run_busy = False
        self._measure_busy = False
        self._measure_available = True
        self._requested_measure_code = ""   # ölçüm istenirken editördeki kod
        self._measured_code: str | None = None  # son ölçülen kod ("Kod değişti" uyarısı için)
        self._requested_run_code = ""           # test istenirken editördeki kod
        self._tested_code: str | None = None     # son test edilen kod
        self._tests: list[TestResultForStudent] = []
        self._build_ui()
        self._refresh_buttons()

    # ------------------------------------------------------------------
    # Arayüz
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(8)

        buttons = QHBoxLayout()
        self.run_button = QPushButton("▶ Derle ve Test Et")
        self.run_button.setToolTip("Ctrl+Enter")
        self.run_button.clicked.connect(self.start_run)
        self.measure_button = QPushButton("📈 Karmaşıklığı Ölç")
        self.measure_button.setObjectName("secondary")
        self.measure_button.clicked.connect(self.start_measure)
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.measure_button)
        buttons.addStretch()
        layout.addLayout(buttons)

        # --- Derle ve Test Et sonucu ---
        self.run_status = _make_label()
        self.run_stale_label = _make_label()
        self.compile_title = _make_label()
        self.compile_title.setText("Derleme hatası:")
        self.compile_error = _make_text_box("compileError", 90)
        self.compile_error.hide()
        self.summary = _make_label()
        self.hidden_summary = _make_label()
        self.test_table = _make_table(["#", "Tür", "Sonuç", "Süre (ms)"])
        self.test_table.itemSelectionChanged.connect(self._on_test_selected)
        self.detail_note = _make_label("runNote")
        self.detail_widget = QWidget()
        detail = QHBoxLayout(self.detail_widget)
        detail.setContentsMargins(0, 0, 0, 0)
        self.detail_boxes: dict[str, QPlainTextEdit] = {}
        for key, title in (("input", "Girdi"), ("expected", "Beklenen"), ("actual", "Senin çıktın")):
            column = QVBoxLayout()
            column.addWidget(QLabel(title))
            box = _make_text_box("sampleBox", 60)
            self.detail_boxes[key] = box
            column.addWidget(box)
            detail.addLayout(column, stretch=1)  # üç kutu eşit genişlikte
        self.detail_widget.hide()
        for widget in (self.run_status, self.run_stale_label, self.compile_title, self.compile_error,
                       self.summary, self.hidden_summary, self.test_table, self.detail_note,
                       self.detail_widget):
            layout.addWidget(widget)

        # --- Karmaşıklık ölçümü sonucu ---
        self.measure_status = _make_label()
        self.stale_label = _make_label()
        self.time_line = _make_label()
        self.space_line = _make_label()
        self.measure_note = _make_label("runNote")
        self.measure_compile_error = _make_text_box("compileError", 90)
        self.measure_compile_error.hide()
        self.measure_table = _make_table(["n", "Süre (ms)", "Bellek (KB)"])
        self.explanation = _make_label("runNote")
        self.explanation.setText(MEASURE_EXPLANATION)
        for widget in (self.measure_status, self.stale_label, self.measure_compile_error,
                       self.time_line, self.space_line, self.measure_note, self.measure_table,
                       self.explanation):
            layout.addWidget(widget)

    # ------------------------------------------------------------------
    # Durum (bağlantı, kilit, düğmeler)
    # ------------------------------------------------------------------

    def set_online(self, online: bool) -> None:
        self._online = online
        if not online:
            # Bağlantı koptu: cevap gelmeyecek, "bekleniyor" durumunda kalmasın.
            if self._run_busy:
                self._run_busy = False
                self._show_run_message("Bağlantı koptu, tekrar deneyin.", "warning")
            if self._measure_busy:
                self._measure_busy = False
                self._show_measure_message("Bağlantı koptu, tekrar deneyin.", "warning")
        self._refresh_buttons()

    def set_locked(self, locked: bool) -> None:
        self._locked = locked
        self._refresh_buttons()

    def disable_measure(self) -> None:
        """Sunucu MEASURE_DISABLED döndü: ölçme düğmesi gizlenir."""
        self._measure_available = False
        self._measure_busy = False
        self._refresh_buttons()

    @property
    def run_busy(self) -> bool:
        return self._run_busy

    @property
    def measure_busy(self) -> bool:
        return self._measure_busy

    def _can_act(self) -> bool:
        return self._online and not self._locked

    def _refresh_buttons(self) -> None:
        self.run_button.setEnabled(self._can_act() and not self._run_busy)
        self.measure_button.setVisible(self._measure_available)
        self.measure_button.setEnabled(self._can_act() and not self._measure_busy)

    # ------------------------------------------------------------------
    # Derle ve Test Et
    # ------------------------------------------------------------------

    def start_run(self) -> None:
        if not self._can_act() or self._run_busy:
            return
        self._run_busy = True
        self._requested_run_code = self._get_code()
        self._clear_run_result()
        self._show_label(self.run_status, RUN_BUSY_TEXT, "busy")
        self._refresh_buttons()
        self.run_requested.emit(self._requested_run_code)

    def show_run_result(self, result: RunResult) -> None:
        self._run_busy = False
        self._clear_run_result()
        self._tested_code = self._requested_run_code
        if not result.compiled:
            self.compile_title.setText("Derleme hatası:")
            self.compile_title.show()
            self.compile_error.setPlainText(result.compile_output or "Program derlenemedi.")
            self.compile_error.show()
        else:
            self._show_tests(result)
        self.update_stale_warning()
        self._refresh_buttons()

    def show_run_message(self, text: str, level: str = "danger") -> None:
        """RUN_BUSY, zaman aşımı, COMPILER_MISSING gibi durumlar (pencere açmadan)."""
        self._run_busy = False
        self._show_run_message(text, level)
        self._refresh_buttons()

    def _show_run_message(self, text: str, level: str) -> None:
        self._clear_run_result()
        self._show_label(self.run_status, text, level)

    def _clear_run_result(self) -> None:
        for widget in (self.run_status, self.run_stale_label, self.compile_title, self.compile_error,
                       self.summary, self.hidden_summary, self.test_table, self.detail_note,
                       self.detail_widget):
            widget.hide()
        self._tested_code = None
        self.test_table.setRowCount(0)
        self._tests = []

    def _show_tests(self, result: RunResult) -> None:
        level = "ok" if result.passed == result.total and result.total > 0 else (
            "danger" if result.passed == 0 else "warning")
        self._show_label(self.summary, f"{result.passed} / {result.total} test geçti", level)
        hidden = [t for t in result.tests if t.hidden]
        if hidden:
            hidden_passed = sum(1 for t in hidden if t.status == "passed")
            self._show_label(self.hidden_summary,
                             f"Gizli testler: {hidden_passed} / {len(hidden)}", "busy")
        self._tests = list(result.tests)
        self.test_table.setRowCount(len(self._tests))
        for row, test in enumerate(self._tests):
            self.test_table.setRowHeight(row, ROW_HEIGHT)
            self.test_table.setItem(row, 0, _cell(str(test.order), True))
            self.test_table.setItem(row, 1, _cell("Gizli" if test.hidden else "Örnek"))
            self.test_table.setItem(row, 2, _cell(STATUS_TEXT[test.status]))
            self.test_table.setItem(row, 3, _cell(_fit_text(test.time_ms, 1), True))
        _fit_table_height(self.test_table)
        self.test_table.setVisible(bool(self._tests))
        if self._tests:
            self.test_table.selectRow(0)

    def _on_test_selected(self) -> None:
        rows = self.test_table.selectionModel().selectedRows()
        if not rows or rows[0].row() >= len(self._tests):
            return
        test = self._tests[rows[0].row()]
        if test.hidden:
            self.detail_widget.hide()
            self._show_label(self.detail_note, HIDDEN_TEXT, "busy")
            return
        self.detail_note.hide()
        self.detail_boxes["input"].setPlainText(test.input or "")
        self.detail_boxes["expected"].setPlainText(test.expected_output or "")
        self.detail_boxes["actual"].setPlainText(test.actual_output or "")
        if test.message:  # ör. "Bellek erişim hatası"
            self._show_label(self.detail_note, test.message, "danger")
        self.detail_widget.show()

    # ------------------------------------------------------------------
    # Karmaşıklığı Ölç
    # ------------------------------------------------------------------

    def start_measure(self) -> None:
        if not self._can_act() or self._measure_busy or not self._measure_available:
            return
        self._measure_busy = True
        self._requested_measure_code = self._get_code()
        self._clear_measure_result()
        self._show_label(self.measure_status, MEASURE_BUSY_TEXT, "busy")
        self._refresh_buttons()
        self.measure_requested.emit(self._requested_measure_code)

    def show_measure_result(self, result: MeasureResult) -> None:
        self._measure_busy = False
        self._clear_measure_result()
        self._measured_code = self._requested_measure_code
        if not result.compiled:
            self.measure_compile_error.setPlainText(result.compile_output or "Program derlenemedi.")
            self.measure_compile_error.show()
            self._show_label(self.measure_status, "Derleme hatası:", "danger")
        else:
            self._show_complexity(result)
        self.update_stale_warning()
        self._refresh_buttons()

    def show_measure_message(self, text: str, level: str = "danger") -> None:
        self._measure_busy = False
        self._show_measure_message(text, level)
        self._refresh_buttons()

    def _show_measure_message(self, text: str, level: str) -> None:
        self._clear_measure_result()
        self._show_label(self.measure_status, text, level)

    def _clear_measure_result(self) -> None:
        for widget in (self.measure_status, self.stale_label, self.time_line, self.space_line,
                       self.measure_note, self.measure_compile_error, self.measure_table,
                       self.explanation):
            widget.hide()
        self.measure_table.setRowCount(0)
        self._measured_code = None

    def _show_complexity(self, result: MeasureResult) -> None:
        self._fill_line(self.time_line, "Zaman", result.time_complexity,
                        result.expected_time, result.time_fit)
        self._fill_line(self.space_line, "Bellek", result.space_complexity,
                        result.expected_space, result.space_fit)
        if result.note:
            self._show_label(self.measure_note, result.note, "busy")
        self.measure_table.setRowCount(len(result.points))
        for row, point in enumerate(result.points):
            self.measure_table.setRowHeight(row, ROW_HEIGHT)
            self.measure_table.setItem(row, 0, _cell(str(point.n), True))
            time_item = _cell(_fit_text(point.time_ms, 1), True)
            if point.status != "ok":
                time_item.setToolTip(STATUS_TEXT.get(point.status, point.status))
            self.measure_table.setItem(row, 1, time_item)
            self.measure_table.setItem(row, 2, _cell(_fit_text(point.memory_kb), True))
        _fit_table_height(self.measure_table)
        self.measure_table.setVisible(bool(result.points))
        self.explanation.show()

    def _fill_line(self, label: QLabel, name: str, measured: str | None,
                   expected: str | None, fit: float | None) -> None:
        shown = config.complexity_display(measured) if measured else "belirlenemedi"
        text = f"{name}: {shown}"
        if expected:
            text += f" — beklenen {config.complexity_display(expected)}"
        symbol, level = FIT_SYMBOL.get(fit, ("", "busy")) if fit is not None else ("", "busy")
        if symbol:
            text += f" {symbol}"
        self._show_label(label, text, level)

    def update_stale_warning(self) -> None:
        """Editördeki kod son test edilen / ölçülenden farklıysa uyarı göster (kod her değiştiğinde çağrılır)."""
        code = self._get_code().strip()
        for label, old_code, text in ((self.run_stale_label, self._tested_code, RUN_STALE_TEXT),
                                      (self.stale_label, self._measured_code, STALE_TEXT)):
            if old_code is not None and code != old_code.strip():
                self._show_label(label, text, "warning")
            else:
                label.hide()

    # ------------------------------------------------------------------

    @staticmethod
    def _show_label(label: QLabel, text: str, level: str) -> None:
        set_line(label, text, level)
        label.show()
