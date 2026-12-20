"""Kod sorusu diyaloğunun kod kısmı: başlangıç kodu, karmaşıklık, boyutlar ve test case'ler. (Sahibi: B)

Panel kullanıcının girdilerinden bir CodeDraft üretir (`draft()`); doğrulama ve kaydetme
server/services/question_bank.py'de yapılır. Panel veri tabanına dokunmaz.
"Referans çözümle dene…" düğmesi reference_dialog.py'deki pencereyi açar.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from instructor_app.ui.reference_dialog import ReferenceDialog
from instructor_app.ui.widgets import PaddedDelegate, make_button, set_monospace
from server.services.question_bank import DEFAULT_STARTER_CODE, CodeDraft, TestCaseDraft
from shared import config

LOG_N_HINT = "Ölçümde O(1)'den ayrılamaz; O(1) ölçülürse beklenenden iyi sayılır."
SIZES_HINT = (
    "Boyutları, beklenen çözüm en büyük boyutlarda 0,05–0,5 sn sürecek şekilde seçin "
    "(aşağıdaki \"Referans çözümle dene…\" düğmesiyle kontrol edin)."
)
HIDDEN_HINT = "Gizli testlerin girdisi ve çıktısı öğrenciye hiçbir zaman gösterilmez."

# Üreteç başına varsayılan boyutlar (ikişer kat artar)
_BIG_INT_SIZES = [1_000_000 * 2 ** i for i in range(9)]       # 1.000.000 … 256.000.000
_ARRAY_SIZES = [125 * 2 ** i for i in range(14)]               # 125 … 1.024.000
DEFAULT_SIZES = {
    "int_n": _BIG_INT_SIZES,
    "array_n": _ARRAY_SIZES,
    "sorted_array_n": _ARRAY_SIZES,
    "string_n": _ARRAY_SIZES,
}

COLUMNS = ["#", "Girdi (ilk satır)", "Beklenen çıktı (ilk satır)", "Gizli"]
COL_NUMBER, COL_INPUT, COL_OUTPUT, COL_HIDDEN = range(len(COLUMNS))


def parse_sizes(text: str) -> list[int] | None:
    """'1000, 2000' → [1000, 2000]. Sayı olmayan bir parça varsa None."""
    parts = [p.strip() for p in text.replace(";", ",").split(",") if p.strip()]
    try:
        return [int(p) for p in parts]
    except ValueError:
        return None


def format_sizes(sizes: list[int]) -> str:
    return ", ".join(str(n) for n in sizes)


def _first_line(text: str) -> str:
    lines = text.splitlines()
    first = lines[0] if lines else ""
    return first + (" …" if len(lines) > 1 else "")


class TestCaseDialog(QDialog):
    """Tek bir test case: iki çok satırlı alan ve 'Gizli test' kutusu."""

    __test__ = False  # pytest bu sınıfı test sınıfı sanmasın

    def __init__(self, test: TestCaseDraft | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Test ekle" if test is None else "Testi düzenle")
        self.resize(560, 420)
        self.input_edit = QPlainTextEdit(test.input if test else "")
        self.output_edit = QPlainTextEdit(test.expected_output if test else "")
        for edit in (self.input_edit, self.output_edit):
            set_monospace(edit, True)
        self.hidden_check = QCheckBox("Gizli test")
        self.hidden_check.setChecked(test.is_hidden if test else False)

        boxes = QHBoxLayout()
        for title, edit in (("Girdi", self.input_edit), ("Beklenen çıktı", self.output_edit)):
            column = QVBoxLayout()
            column.addWidget(QLabel(title))
            column.addWidget(edit)
            boxes.addLayout(column)

        cancel = make_button("Vazgeç", "secondary")
        cancel.clicked.connect(self.reject)
        ok = make_button("Tamam")
        ok.clicked.connect(self.accept)
        bottom = QHBoxLayout()
        bottom.addWidget(self.hidden_check)
        bottom.addStretch()
        bottom.addWidget(cancel)
        bottom.addWidget(ok)

        layout = QVBoxLayout(self)
        layout.addLayout(boxes, stretch=1)
        layout.addLayout(bottom)

    def test(self) -> TestCaseDraft:
        return TestCaseDraft(
            self.input_edit.toPlainText(), self.output_edit.toPlainText(),
            self.hidden_check.isChecked(),
        )


class CodeQuestionPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.tests: list[TestCaseDraft] = []
        self._reference_code = ""   # pencere tekrar açılınca yazılan çözüm kaybolmasın

        self.starter_edit = QPlainTextEdit()
        set_monospace(self.starter_edit, True)
        self.starter_edit.setMinimumHeight(110)

        self.time_combo = QComboBox()
        for label in config.COMPLEXITY_CLASSES:
            self.time_combo.addItem(config.complexity_display(label), label)
        self.space_combo = QComboBox()
        for label in config.SPACE_COMPLEXITY_CLASSES:
            self.space_combo.addItem(config.complexity_display(label), label)
        index = self.time_combo.findData("O(log n)")
        self.time_combo.setItemData(index, LOG_N_HINT, Qt.ItemDataRole.ToolTipRole)
        self.time_combo.setToolTip(LOG_N_HINT)

        self.generator_combo = QComboBox()
        for name, text in config.INPUT_GENERATORS.items():
            self.generator_combo.addItem(text, name)
        self.sizes_input = QLineEdit()
        self.sizes_input.setPlaceholderText("ör. 1000, 2000, 4000, 8000")
        sizes_hint = QLabel(SIZES_HINT)
        sizes_hint.setObjectName("subtitle")
        sizes_hint.setWordWrap(True)

        self.time_limit_spin = QSpinBox()
        self.time_limit_spin.setRange(*config.TIME_LIMIT_RANGE_MS)
        self.time_limit_spin.setSingleStep(100)
        self.time_limit_spin.setSuffix(" ms")
        self.memory_limit_spin = QSpinBox()
        self.memory_limit_spin.setRange(*config.MEMORY_LIMIT_RANGE_MB)
        self.memory_limit_spin.setSuffix(" MB")

        form = QFormLayout()
        form.addRow("Başlangıç kodu:", self.starter_edit)
        form.addRow("Beklenen zaman karmaşıklığı:", self.time_combo)
        form.addRow("Beklenen bellek karmaşıklığı:", self.space_combo)
        form.addRow("Girdi üreteci:", self.generator_combo)
        form.addRow("Boyutlar:", self.sizes_input)
        form.addRow("", sizes_hint)
        limits = QHBoxLayout()
        limits.addWidget(self.time_limit_spin)
        limits.addWidget(self.memory_limit_spin)
        limits.addStretch()
        form.addRow("Süre / bellek sınırı:", limits)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(form)
        layout.addWidget(self._build_tests_area(), stretch=1)

        self.generator_combo.currentIndexChanged.connect(self._on_generator_changed)
        self.set_draft(None)

    # --- Test tablosu ---

    def _build_tests_area(self) -> QWidget:
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(COLUMNS)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setItemDelegate(PaddedDelegate(self.table))
        self.table.verticalHeader().hide()
        self.table.setMinimumHeight(110)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_INPUT, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_OUTPUT, QHeaderView.ResizeMode.Stretch)
        self.table.doubleClicked.connect(self._edit)
        self.table.itemSelectionChanged.connect(self._update_buttons)

        self.add_button = make_button("Ekle", "secondary")
        self.edit_button = make_button("Düzenle", "secondary")
        self.delete_button = make_button("Sil", "secondary")
        self.up_button = make_button("Yukarı", "secondary")
        self.down_button = make_button("Aşağı", "secondary")
        self.add_button.clicked.connect(self._add)
        self.edit_button.clicked.connect(self._edit)
        self.delete_button.clicked.connect(self._delete)
        self.up_button.clicked.connect(lambda: self._move(-1))
        self.down_button.clicked.connect(lambda: self._move(1))
        buttons = QHBoxLayout()
        for button in (self.add_button, self.edit_button, self.delete_button,
                       self.up_button, self.down_button):
            buttons.addWidget(button)
        buttons.addStretch()
        self.reference_button = make_button("Referans çözümle dene…", "secondary")
        self.reference_button.setToolTip("Kendi çözümünüzü bu testler ve boyutlarla çalıştırır; hiçbir şey kaydedilmez.")
        self.reference_button.clicked.connect(self._try_reference)
        buttons.addWidget(self.reference_button)

        hint = QLabel(HIDDEN_HINT)
        hint.setObjectName("subtitle")
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel("Testler:"))
        layout.addWidget(self.table, stretch=1)
        layout.addLayout(buttons)
        layout.addWidget(hint)
        return box

    def _refresh_table(self, select_row: int | None = None) -> None:
        self.table.setRowCount(len(self.tests))
        for row, test in enumerate(self.tests):
            values = [str(row + 1), _first_line(test.input), _first_line(test.expected_output),
                      "☑" if test.is_hidden else "☐"]
            for column, text in enumerate(values):
                item = QTableWidgetItem(text)
                if column in (COL_NUMBER, COL_HIDDEN):
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                self.table.setItem(row, column, item)
        if select_row is not None and 0 <= select_row < len(self.tests):
            self.table.selectRow(select_row)
        self._update_buttons()

    def _selected_row(self) -> int | None:
        rows = self.table.selectionModel().selectedRows()
        return rows[0].row() if rows else None

    def _update_buttons(self) -> None:
        row = self._selected_row()
        self.edit_button.setEnabled(row is not None)
        self.delete_button.setEnabled(row is not None)
        self.up_button.setEnabled(row is not None and row > 0)
        self.down_button.setEnabled(row is not None and row < len(self.tests) - 1)

    def _ask_test(self, test: TestCaseDraft | None) -> TestCaseDraft | None:
        dialog = TestCaseDialog(test, self)
        accepted = dialog.exec()
        result = dialog.test() if accepted else None
        dialog.deleteLater()
        return result

    def _add(self) -> None:
        test = self._ask_test(None)
        if test is not None:
            self.tests.append(test)
            self._refresh_table(len(self.tests) - 1)

    def _edit(self, *_) -> None:
        row = self._selected_row()
        if row is None:
            return
        test = self._ask_test(self.tests[row])
        if test is not None:
            self.tests[row] = test
            self._refresh_table(row)

    def _delete(self) -> None:
        row = self._selected_row()
        if row is not None:
            del self.tests[row]
            self._refresh_table(min(row, len(self.tests) - 1))

    def _move(self, step: int) -> None:
        row = self._selected_row()
        if row is None or not 0 <= row + step < len(self.tests):
            return
        self.tests[row], self.tests[row + step] = self.tests[row + step], self.tests[row]
        self._refresh_table(row + step)

    def _try_reference(self) -> None:
        dialog = ReferenceDialog(self.draft(), self._reference_code, self)
        dialog.exec()
        self._reference_code = dialog.code()
        dialog.deleteLater()

    # --- Alanlar ---

    def _on_generator_changed(self) -> None:
        """Üreteç değişince boyutlar o üretecin varsayılanıyla dolar."""
        self.sizes_input.setText(format_sizes(DEFAULT_SIZES[self.generator_combo.currentData()]))

    def set_draft(self, code: CodeDraft | None) -> None:
        """None: yeni soru için varsayılanlar."""
        code = code or CodeDraft(
            starter_code=DEFAULT_STARTER_CODE, expected_time="O(n)", expected_space="O(1)",
            input_generator="array_n", sizes=DEFAULT_SIZES["array_n"],
        )
        self.starter_edit.setPlainText(code.starter_code)
        self.time_combo.setCurrentIndex(max(0, self.time_combo.findData(code.expected_time)))
        self.space_combo.setCurrentIndex(max(0, self.space_combo.findData(code.expected_space)))
        self.generator_combo.blockSignals(True)
        self.generator_combo.setCurrentIndex(max(0, self.generator_combo.findData(code.input_generator)))
        self.generator_combo.blockSignals(False)
        self.sizes_input.setText(format_sizes(code.sizes))
        self.time_limit_spin.setValue(code.time_limit_ms)
        self.memory_limit_spin.setValue(code.memory_limit_mb)
        self.tests = [TestCaseDraft(t.input, t.expected_output, t.is_hidden) for t in code.test_cases]
        self._refresh_table()

    def draft(self) -> CodeDraft:
        """Boyut metni sayıya çevrilemezse boyut listesi boş kalır; doğrulama bunu hata sayar."""
        return CodeDraft(
            starter_code=self.starter_edit.toPlainText(),
            expected_time=self.time_combo.currentData(),
            expected_space=self.space_combo.currentData(),
            input_generator=self.generator_combo.currentData(),
            sizes=parse_sizes(self.sizes_input.text()) or [],
            time_limit_ms=self.time_limit_spin.value(),
            memory_limit_mb=self.memory_limit_spin.value(),
            test_cases=list(self.tests),
        )
