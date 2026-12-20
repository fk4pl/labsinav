"""Kod sorusu sonuç raporları (FİNAL). (Sahibi: D)

İki parça var:
  - CodeReportWidget: TEK bir kod cevabının raporu (öğrenci detayındaki kartın içi).
      Rozetler (derleme, testler, zaman, bellek) → test tablosu → ölçüm tablosu → puan dökümü → kod.
  - CodeAnalysisTab: "Kod Analizi" sekmesi. Sınıf geneli özet kartları, zaman karmaşıklığı dağılımı
      ve öğrencilerin süre/bellek sonuçlarını yan yana gösteren tablo.

Veriler server/services/results.py'den gelir (CodeReport, CodeQuestionStat, CodeStudentRow);
bu dosya veri tabanına dokunmaz, sadece gösterir.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from instructor_app.ui.bar_chart import Bar, BarChart
from instructor_app.ui.result_widgets import (
    PaddedDelegate,
    ROW_ROLE,
    WARNING_COLOR,
    SummaryCard,
    format_percent,
    make_item,
    make_table,
)
from instructor_app.ui.widgets import format_points, set_monospace
from server.services import results
from server.services.results import (
    UNDETERMINED,
    CodeQuestionStat,
    CodeReport,
    CodeStudentRow,
)
from shared import config
from shared.theme import DANGER, MUTED, SUCCESS

STATUS_TEXT = {
    "passed": "✓ Geçti",
    "wrong_answer": "✗ Yanlış çıktı",
    "time_limit": "⏱ Süre aşıldı",
    "memory_limit": "Bellek aşıldı",
    "runtime_error": "Çalışma hatası",
}
FIT_SYMBOL = {1: "✓", 0.5: "~", 0: "✗"}
FIT_COLOR = {1: SUCCESS, 0.5: WARNING_COLOR, 0: DANGER}

# Ölçülemeyen karmaşıklığın puana etkisi (K8)
CAUSE_TEXT = {
    "program_error": "Program büyük girdide hata verdi → 0",
    "insufficient": "Ölçüm yetersiz → 0,5, elle kontrol",
}
BLANK_REASON = "Boş cevap"
REVIEW_TEXT = "Karmaşıklık belirlenemedi, elle kontrol edin"

TABLE_ROW_HEIGHT = 26
MAX_TABLE_ROWS = 8        # daha fazla satır tablonun içinde kayar
NARROW_COLUMN_WIDTH = 150   # test tablosunda girdi / beklenen çıktı sütunlarının genişliği
MAX_CELL_CHARS = 48       # test tablosunda uzun girdi/çıktılar bu kadar gösterilir (tamamı ipucunda)


# ---------------------------------------------------------------------------
# Küçük biçimlendirme yardımcıları (saf fonksiyonlar, ekransız test edilebilir)
# ---------------------------------------------------------------------------

def format_number(value: float | None, digits: int = 1) -> str:
    """12.34 → '12,3' (Türkçe ondalık virgülü); None → '—'."""
    return "—" if value is None else f"{value:.{digits}f}".replace(".", ",")


def format_complexity(label: str | None) -> str:
    """'O(n^2)' → 'O(n²)'; ölçülemeyenler 'belirlenemedi'."""
    return config.complexity_display(label) if label else "belirlenemedi"


def format_size(n: int) -> str:
    """1000000 → '1.000.000' (Türkçede binlik ayracı nokta)."""
    return f"{n:,}".replace(",", ".")


def one_line(text: str | None, limit: int = MAX_CELL_CHARS) -> str:
    """Çok satırlı çıktıyı tabloda tek satıra sığdırır: satır sonu '⏎', uzunsa sonu '…'."""
    if not text:
        return ""
    flat = text.replace("\r", "").strip("\n").replace("\n", " ⏎ ")
    return flat if len(flat) <= limit else flat[:limit - 1] + "…"


def _percent(weight: float) -> str:
    return f"%{round(weight * 100, 1):g}"


def _points(value: float) -> str:
    return format_points(round(value, 2))


def score_breakdown(report: CodeReport) -> str:
    """K8'deki orantılı formülün açık yazılışı.

    Örnek: "Test: 7/10 × %70 × 20 = 9,8 · Karmaşıklık: 0,5 × 7/10 × %30 × 20 = 2,1 → 11,9"
    Puan dökümü kayıtlı değilse (eski kayıt) boş metin döner.
    """
    if report.test_part is None or report.total_points is None:
        return ""
    ratio = f"{report.passed}/{report.total}"
    full = _points(report.max_points)
    test = f"Test: {ratio} × {_percent(report.weight_tests)} × {full} = {_points(report.test_part)}"
    if report.combined_fit is None or report.complexity_part is None:
        complexity = "Karmaşıklık: ölçülmedi = 0"
    else:
        complexity = (f"Karmaşıklık: {_points(report.combined_fit)} × {ratio} × "
                      f"{_percent(report.weight_complexity)} × {full} = {_points(report.complexity_part)}")
    return f"{test} · {complexity} → {_points(report.total_points)}"


def cause_lines(report: CodeReport) -> list[str]:
    """Ölçülemeyen karmaşıklığın nedeni ve puana etkisi (yoksa boş liste)."""
    lines = []
    for name, cause, note in (("Zaman", report.time_cause, report.time_note),
                              ("Bellek", report.space_cause, report.space_note)):
        if cause is None:
            continue
        # Programın çok yavaş olması ile çökmesi aynı etkiyi yapar ama farklı yazılır
        text = f"{note.rstrip('.')} → 0" if cause == "program_error" and note else CAUSE_TEXT.get(cause, "")
        suffix = "" if name == "Zaman" or config.SPACE_COMPLEXITY_IN_SCORE else " (bellek puana katılmıyor)"
        lines.append(f"{name}: {text}{suffix}")
    return lines


def make_badge(text: str, color: str) -> QLabel:
    """Yuvarlak köşeli renkli rozet."""
    red, green, blue = QColor(color).red(), QColor(color).green(), QColor(color).blue()
    label = QLabel(text)
    label.setStyleSheet(
        f"background: rgba({red},{green},{blue},35); color: {color}; border: 1px solid {color};"
        "border-radius: 11px; padding: 3px 12px; font-weight: 600;"
    )
    return label


def _fit_badge(name: str, measured: str | None, expected: str | None, fit: float | None) -> tuple[str, str]:
    """Zaman/bellek rozetinin metni ve rengi: 'Zaman: O(n²) — beklenen O(n) ✗'."""
    shown = format_complexity(measured) if (measured or fit is not None) else "ölçülmedi"
    text = f"{name}: {shown}"
    if expected:
        text += f" — beklenen {config.complexity_display(expected)}"
    if fit is not None:
        text += f" {FIT_SYMBOL.get(fit, '')}"
    return text, FIT_COLOR.get(fit, MUTED)


def _style_table(table: QTableWidget, rows: int, narrow_columns: tuple[int, ...] = ()) -> None:
    """Sadece okunur, satır sayısına göre yüksekliği ayarlanan küçük tablo.

    narrow_columns: uzun metin içeren sütunlar sabit genişlikte kalır (sığmayan metin '…' ile kısalır,
    tamamı fare ipucunda görünür); yoksa tablo pencereden taşıp yatay kaydırma çıkarır.
    """
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
    table.setItemDelegate(PaddedDelegate(table))
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(TABLE_ROW_HEIGHT)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    for column in narrow_columns:
        table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
        table.horizontalHeader().resizeSection(column, NARROW_COLUMN_WIDTH)
    table.horizontalHeader().setStretchLastSection(True)
    visible = min(max(rows, 1), MAX_TABLE_ROWS)
    table.setFixedHeight(visible * TABLE_ROW_HEIGHT + table.horizontalHeader().sizeHint().height() + 4)


def _cell(text: str, tooltip: str | None = None, right: bool = False) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    if tooltip:
        item.setToolTip(tooltip)
    if right:
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return item


# ---------------------------------------------------------------------------
# Tek cevabın raporu
# ---------------------------------------------------------------------------

# ÖZELLİK: Kod raporu — Tek kod cevabının rapor kartını gösterir.
class CodeReportWidget(QWidget):
    """Bir kod cevabının raporu. code: öğrencinin yazdığı kod (salt okunur gösterilir).

    code None ise (eğitmenin referans çözümü) puan dökümü ve kod bölümü gösterilmez.
    """

    def __init__(self, report: CodeReport, code: str | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.report = report
        self.badge_texts: list[str] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        layout.addLayout(self._build_badges(report))
        self.review_label = self._build_review_strip(report)
        layout.addWidget(self.review_label)
        self._add_compile_output(layout, report)

        output_header = "Programın çıktısı" if code is None else "Öğrencinin çıktısı"
        self.test_table = self._build_test_table(report, output_header)
        self.measure_table = self._build_measure_table(report)
        if self.test_table is not None:
            layout.addWidget(self._caption("Testler (gizli testler de görünür):"))
            layout.addWidget(self.test_table)
        if self.measure_table is not None:
            layout.addWidget(self._caption(self._measure_caption(report)))
            layout.addWidget(self.measure_table)

        if code is None:
            return
        self.formula_label = self._build_score_box(report)
        layout.addWidget(self._caption("Puan dökümü:"))
        layout.addWidget(self.formula_label)
        layout.addWidget(self._caption("Öğrencinin kodu:"))
        layout.addWidget(self._build_code_box(code))

    # --- Parçalar ---------------------------------------------------------

    def _build_badges(self, report: CodeReport) -> QVBoxLayout:
        if report.skipped_reason == BLANK_REASON:
            compile_badge = (BLANK_REASON, MUTED)
        elif report.compiled:
            compile_badge = ("Derlendi ✓", SUCCESS)
        else:
            compile_badge = ("Derlenmedi ✗", DANGER)
        tests_color = MUTED if report.total == 0 else (
            SUCCESS if report.passed == report.total else DANGER if report.passed == 0 else WARNING_COLOR)
        badges = [
            compile_badge,
            (f"Testler {report.passed}/{report.total}", tests_color),
            _fit_badge("Zaman", report.time_complexity, report.expected_time, report.time_fit),
            _fit_badge("Bellek", report.space_complexity, report.expected_space, report.space_fit),
        ]
        self.badge_texts = [text for text, _ in badges]
        column = QVBoxLayout()
        for pair in (badges[:2], badges[2:3], badges[3:]):   # üç satır: pencere dar olunca taşmasın
            row = QHBoxLayout()
            for text, color in pair:
                row.addWidget(make_badge(text, color))
            row.addStretch()
            column.addLayout(row)
        return column

    @staticmethod
    def _build_review_strip(report: CodeReport) -> QLabel:
        label = QLabel(f"⚠ {REVIEW_TEXT}")
        label.setStyleSheet(
            f"background: #fef3c7; color: #92400e; border: 1px solid {WARNING_COLOR};"
            "border-radius: 6px; padding: 6px 10px; font-weight: 600;"
        )
        label.setVisible(report.needs_review)
        return label

    @staticmethod
    def _add_compile_output(layout: QVBoxLayout, report: CodeReport) -> None:
        if report.skipped_reason == BLANK_REASON:
            return
        if not report.compiled:
            box = QPlainTextEdit(report.compile_output or "Program derlenemedi.")
            box.setReadOnly(True)
            box.setMaximumHeight(110)
            set_monospace(box, True)
            layout.addWidget(CodeReportWidget._caption("Derleme çıktısı:"))
            layout.addWidget(box)
        elif report.skipped_reason:   # derlendi ama karmaşıklık ölçülmedi (ör. hiçbir test geçmedi)
            layout.addWidget(CodeReportWidget._caption(f"Karmaşıklık ölçülmedi: {report.skipped_reason}."))

    @staticmethod
    def _build_test_table(report: CodeReport, output_header: str) -> QTableWidget | None:
        if not report.tests:
            return None
        headers = ["#", "Tür", "Durum", "Süre (ms)", "Bellek (KB)", "Girdi", "Beklenen çıktı", output_header]
        table = QTableWidget(len(report.tests), len(headers))
        table.setHorizontalHeaderLabels(headers)
        for row, test in enumerate(report.tests):
            status = _cell(STATUS_TEXT.get(test.status, test.status), test.message)
            cells = [
                _cell(str(test.order), right=True),
                _cell("Gizli" if test.hidden else "Görünür"),
                status,
                _cell(format_number(test.time_ms), right=True),
                _cell("—" if test.memory_kb is None else str(test.memory_kb), right=True),
                _cell(one_line(test.input), test.input),
                _cell(one_line(test.expected_output), test.expected_output),
                _cell(one_line(test.actual_output), test.actual_output),
            ]
            if test.status != "passed":
                status.setForeground(QBrush(QColor(DANGER)))
            for column, cell in enumerate(cells):
                table.setItem(row, column, cell)
        _style_table(table, len(report.tests), narrow_columns=(5, 6))
        return table

    @staticmethod
    def _build_measure_table(report: CodeReport) -> QTableWidget | None:
        if not report.points:
            return None
        headers = ["n", "Süre (ms)", "Bellek (KB)", "Durum"]
        table = QTableWidget(len(report.points), len(headers))
        table.setHorizontalHeaderLabels(headers)
        for row, point in enumerate(report.points):
            table.setItem(row, 0, _cell(format_size(point.n), right=True))
            table.setItem(row, 1, _cell(format_number(point.time_ms), right=True))
            table.setItem(row, 2, _cell("—" if point.memory_kb is None else str(point.memory_kb), right=True))
            table.setItem(row, 3, _cell("✓ Tamam" if point.status == "ok" else STATUS_TEXT.get(point.status, point.status)))
        _style_table(table, len(report.points))
        return table

    @staticmethod
    def _measure_caption(report: CodeReport) -> str:
        slopes = []
        if report.time_slope is not None:
            slopes.append(f"zaman {format_number(report.time_slope, 2)}")
        if report.space_slope is not None:
            slopes.append(f"bellek {format_number(report.space_slope, 2)}")
        text = "Karmaşıklık ölçümü (programın kendi süre ve belleği):"
        return text + (f"   log-log eğimi: {', '.join(slopes)}" if slopes else "")

    def _build_score_box(self, report: CodeReport) -> QLabel:
        lines = [score_breakdown(report) or "Puan dökümü kaydedilmemiş."]
        lines += cause_lines(report)
        label = QLabel("\n".join(lines))
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        return label

    @staticmethod
    def _build_code_box(code: str) -> QPlainTextEdit:
        box = QPlainTextEdit(code)
        box.setReadOnly(True)
        box.setMaximumHeight(220)
        set_monospace(box, True)
        return box

    @staticmethod
    def _caption(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("subtitle")
        return label


# ---------------------------------------------------------------------------
# Kod Analizi sekmesi
# ---------------------------------------------------------------------------

STUDENT_HEADERS = ["Öğrenci No", "Ad Soyad", "Testler", "Derlendi", "Zaman", "Bellek",
                   "Süre (ms)", "Bellek (KB)", "Puan", "Not"]


def complexity_rank(label: str | None) -> int:
    """Sıralama için: küçük karmaşıklık küçük sayı; ölçülemeyen en sona."""
    classes = config.COMPLEXITY_CLASSES
    return classes.index(label) if label in classes else len(classes)


def distribution_color(label: str, expected: str | None) -> str:
    """Çubuk rengi: beklenen veya daha iyi yeşil, bir sınıf kötü turuncu, daha kötü kırmızı."""
    classes = config.COMPLEXITY_CLASSES
    if label not in classes or expected not in classes:
        return MUTED
    gap = classes.index(label) - classes.index(expected)
    return SUCCESS if gap <= 0 else WARNING_COLOR if gap == 1 else DANGER


# ÖZELLİK: Sınıf bazlı rapor — Sonuçlar ekranındaki Kod Analizi sekmesi.
class CodeAnalysisTab(QWidget):
    """Seçili sınavın kod sorularının sınıf geneli analizi. load(exam_id) ile doldurulur."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.exam_id: int | None = None
        self.stats: list[CodeQuestionStat] = []

        layout = QVBoxLayout(self)
        layout.addLayout(self._build_question_row())
        layout.addLayout(self._build_cards())
        self.expected_label = QLabel()
        self.expected_label.setObjectName("subtitle")
        self.expected_label.setWordWrap(True)
        layout.addWidget(self.expected_label)

        self.distribution_title = QLabel("Zaman karmaşıklığı dağılımı")
        self.distribution_title.setObjectName("subtitle")
        self.distribution_chart = BarChart("Henüz değerlendirilmiş kod cevabı yok")
        self.distribution_chart.setFixedHeight(190)
        layout.addWidget(self.distribution_title)
        layout.addWidget(self.distribution_chart)

        layout.addLayout(self._build_size_row())
        self.student_model = QStandardItemModel(0, len(STUDENT_HEADERS))
        self.student_table, self.student_proxy = make_table(self.student_model, stretch_column=1)
        layout.addWidget(self.student_table, stretch=1)
        self.student_model.setHorizontalHeaderLabels(STUDENT_HEADERS)   # boyut üstteki seçicide yazar

    # --- Kurulum ----------------------------------------------------------

    def _build_question_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.question_combo = QComboBox()
        self.question_combo.setMinimumWidth(420)
        self.question_combo.currentIndexChanged.connect(self.on_question_changed)
        row.addWidget(QLabel("Kod sorusu:"))
        row.addWidget(self.question_combo)
        row.addStretch()
        return row

    def _build_cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.answered_card = SummaryCard("Cevaplayan")
        self.compiled_card = SummaryCard("Derlenen")
        self.test_card = SummaryCard("Ort. test geçme")
        self.correct_card = SummaryCard("Tüm testleri geçen")
        self.average_card = SummaryCard("Ortalama puan")
        self.fit_card = SummaryCard("Beklenenle uyum (zaman / bellek)")
        for card in (self.answered_card, self.compiled_card, self.test_card,
                     self.correct_card, self.average_card, self.fit_card):
            row.addWidget(card)
        return row

    def _build_size_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.size_combo = QComboBox()
        self.size_combo.currentIndexChanged.connect(self.on_size_changed)
        hint = QLabel("Seçilen boyutta her öğrencinin programının süresi ve belleği yan yana görünür.")
        hint.setObjectName("subtitle")
        row.addWidget(QLabel("Boyut: n ="))
        row.addWidget(self.size_combo)
        row.addWidget(hint)
        row.addStretch()
        return row

    # --- Veri yükleme -----------------------------------------------------

    def load(self, exam_id: int | None) -> bool:
        """Sınavın kod sorularını yükler. Kod sorusu varsa True. ResultsError'u çağıran yakalar."""
        self.exam_id = exam_id
        self.stats = results.code_question_stats(exam_id) if exam_id is not None else []
        selected = self.question_combo.currentData()
        self.question_combo.blockSignals(True)
        self.question_combo.clear()
        for stat in self.stats:
            self.question_combo.addItem(f"Soru {stat.order} — {one_line(stat.text, 70)}", stat.question_id)
        index = self.question_combo.findData(selected)
        self.question_combo.setCurrentIndex(index if index >= 0 else 0)
        self.question_combo.blockSignals(False)
        self._show_question(keep_size=True)
        return bool(self.stats)

    def current_stat(self) -> CodeQuestionStat | None:
        question_id = self.question_combo.currentData()
        return next((s for s in self.stats if s.question_id == question_id), None)

    def current_size(self) -> int | None:
        return self.size_combo.currentData()

    def on_question_changed(self) -> None:
        self._show_question(keep_size=False)

    def on_size_changed(self) -> None:
        self._show_students()

    def _show_question(self, keep_size: bool) -> None:
        stat = self.current_stat()
        self._fill_sizes(stat, keep_size)
        self._show_cards(stat)
        self._show_distribution(stat)
        self._show_students()

    def _fill_sizes(self, stat: CodeQuestionStat | None, keep_size: bool) -> None:
        previous = self.current_size() if keep_size else None
        self.size_combo.blockSignals(True)
        self.size_combo.clear()
        sizes = stat.sizes if stat else []
        for n in sizes:
            self.size_combo.addItem(format_size(n), n)
        index = self.size_combo.findData(previous)
        self.size_combo.setCurrentIndex(index if index >= 0 else len(sizes) - 1)  # varsayılan: en büyük
        self.size_combo.setEnabled(bool(sizes))
        self.size_combo.blockSignals(False)

    def _show_cards(self, stat: CodeQuestionStat | None) -> None:
        if stat is None:
            for card in (self.answered_card, self.compiled_card, self.test_card,
                         self.correct_card, self.average_card, self.fit_card):
                card.set_value("—")
            self.expected_label.setText("Bu sınavda kod sorusu yok.")
            return
        self.answered_card.set_value(str(stat.answered))
        self.compiled_card.set_value(format_percent(stat.compiled_rate))
        self.test_card.set_value(format_percent(stat.test_rate))
        self.correct_card.set_value(f"{stat.correct} / {stat.answered}")
        average = "—" if stat.average_points is None else _points(stat.average_points)
        self.average_card.set_value(f"{average} / {format_points(stat.max_points)}")
        self.fit_card.set_value(f"{format_percent(stat.time_fit_rate)} / {format_percent(stat.space_fit_rate)}")
        self.expected_label.setText(
            f"Beklenen: zaman {format_complexity(stat.expected_time)} · "
            f"bellek {format_complexity(stat.expected_space)}   •   "
            "İstatistikler sadece puanlanmış kâğıtlardan, boş cevaplar hariç hesaplanır."
        )

    def _show_distribution(self, stat: CodeQuestionStat | None) -> None:
        distribution = stat.time_distribution if stat else {}
        total = sum(distribution.values())
        expected = stat.expected_time if stat else None
        self.distribution_title.setText(
            "Zaman karmaşıklığı dağılımı"
            + (f" — beklenen {format_complexity(expected)} (yeşil: uygun, turuncu: bir sınıf kötü, kırmızı: daha kötü)"
               if expected else "")
        )
        self.distribution_chart.set_bars([
            Bar(UNDETERMINED if label == UNDETERMINED else config.complexity_display(label),
                count / total, f"{count} kişi", distribution_color(label, expected))
            for label, count in distribution.items()
        ])

    # --- Öğrenci tablosu --------------------------------------------------

    def _show_students(self) -> None:
        stat, n = self.current_stat(), self.current_size()
        self.student_model.setRowCount(0)
        if stat is None or self.exam_id is None:
            return
        for row in results.code_student_rows(self.exam_id, stat.question_id, n):
            self.student_model.appendRow(self._student_items(row))

    @staticmethod
    def _complexity_item(measured: str | None, fit: float | None) -> QStandardItem:
        if fit is None:
            return make_item("—", complexity_rank(None) + 1)
        text = f"{format_complexity(measured)} {FIT_SYMBOL.get(fit, '')}"
        item = make_item(text, complexity_rank(measured))
        item.setForeground(QBrush(QColor(FIT_COLOR.get(fit, MUTED))))
        return item

    @staticmethod
    def _size_text(value: float | None, status: str | None, digits: int | None) -> str:
        """Seçilen boyuttaki değer; ölçüm başarısızsa işaret eklenir ('2000,0 ⏱')."""
        if value is None:
            return "—"
        text = format_number(value, digits) if digits is not None else str(int(value))
        mark = {None: "", "ok": "", "time_limit": " ⏱"}.get(status, " ✗")
        return text + mark

    @classmethod
    def _student_items(cls, row: CodeStudentRow) -> list[QStandardItem]:
        ratio = -1.0 if not row.total else (row.passed or 0) / row.total
        tests = "—" if row.passed is None else f"{row.passed}/{row.total}"
        compiled = "Boş" if row.is_blank else "—" if row.compiled is None else "Evet" if row.compiled else "Hayır"
        notes = [row.skipped_reason, "elle kontrol edin" if row.needs_review else None,
                 "puan elle verildi" if row.is_manual else None]
        items = [
            make_item(row.student_no),
            make_item(row.full_name),
            make_item(tests, ratio, align_right=True),
            make_item(compiled),
            cls._complexity_item(row.time_complexity, row.time_fit),
            cls._complexity_item(row.space_complexity, row.space_fit),
            make_item(cls._size_text(row.time_ms_at_n, row.status_at_n, 1),
                      -1.0 if row.time_ms_at_n is None else row.time_ms_at_n, align_right=True),
            make_item(cls._size_text(row.memory_kb_at_n, row.status_at_n, None),
                      -1 if row.memory_kb_at_n is None else row.memory_kb_at_n, align_right=True),
            make_item("—" if row.points is None else _points(row.points),
                      -1.0 if row.points is None else row.points, align_right=True),
            make_item("; ".join(note for note in notes if note)),
        ]
        items[0].setData(row, ROW_ROLE)
        if row.is_blank:
            for item in items:
                item.setForeground(QBrush(QColor(MUTED)))
        return items
