"""Kod sorusu paneli ve sınav ağırlığı arayüz testleri (offscreen)."""

from tests.qt_utils import qapp, qt_wait_until  # noqa: F401  QT_QPA_PLATFORM'u ayarlar; önce gelmeli

from sqlalchemy import select

from instructor_app.ui.code_question_panel import DEFAULT_SIZES, CodeQuestionPanel, parse_sizes
from instructor_app.ui.exam_editor_dialog import ExamEditorDialog
from instructor_app.ui.question_dialog import QuestionDialog
from instructor_app.ui.question_preview import QuestionPreviewDialog
from instructor_app.ui.reference_dialog import ReferenceDialog
from scripts.seed import CODE_EXAM_TITLE
from server.db.models import Exam
from server.db.session import get_session
from server.services import exam_admin, question_bank
from server.services.question_bank import CodeDraft, TestCaseDraft
from tests.code_helpers import CORRECT, needs_gcc


def test_parse_sizes() -> None:
    assert parse_sizes("1000, 2000;4000") == [1000, 2000, 4000]
    assert parse_sizes("") == []
    assert parse_sizes("10, abc") is None


def test_panel_defaults_and_generator_sizes() -> None:
    qapp()
    panel = CodeQuestionPanel()
    assert "int main(void)" in panel.starter_edit.toPlainText()
    panel.generator_combo.setCurrentIndex(panel.generator_combo.findData("int_n"))
    assert panel.draft().sizes == DEFAULT_SIZES["int_n"]
    assert panel.draft().sizes[0] == 1_000_000 and panel.draft().sizes[-1] == 256_000_000
    panel.generator_combo.setCurrentIndex(panel.generator_combo.findData("string_n"))
    assert panel.draft().sizes[0] == 125 and panel.draft().sizes[-1] == 1_024_000
    assert panel.time_combo.itemText(panel.time_combo.findData("O(n^2)")) == "O(n²)"


def test_panel_test_table_move_and_delete() -> None:
    qapp()
    panel = CodeQuestionPanel()
    panel.tests = [TestCaseDraft("a\nb", "1", False), TestCaseDraft("c", "2", True)]
    panel._refresh_table(0)
    assert panel.table.item(0, 1).text() == "a …" and panel.table.item(1, 3).text() == "☑"
    panel._move(1)
    assert [t.input for t in panel.tests] == ["c", "a\nb"]
    panel._delete()
    assert [t.input for t in panel.tests] == ["c"]


def test_dialog_saves_code_question(seeded_db) -> None:
    qapp()
    dialog = QuestionDialog(question_bank.list_categories())
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("code"))
    dialog.text_input.setPlainText("Toplamı yazdırın.")
    dialog.code_panel.tests = [TestCaseDraft("1\n", "1\n", False)]
    dialog._save()
    assert dialog.saved_id is not None
    code = question_bank.get_question(dialog.saved_id).draft.code
    assert code.expected_time == "O(n)" and len(code.test_cases) == 1


def test_dialog_shows_validation_error_for_code(seeded_db) -> None:
    qapp()
    dialog = QuestionDialog(question_bank.list_categories())
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("code"))
    dialog.text_input.setPlainText("Soru")
    dialog.code_panel.sizes_input.setText("abc")
    dialog._save()
    assert dialog.saved_id is None and not dialog.error_box.isHidden()


def test_preview_of_seeded_code_question(seeded_db) -> None:
    qapp()
    code_id = question_bank.list_questions(question_type="code")[0].id
    dialog = QuestionPreviewDialog(question_bank.preview_question(code_id))
    assert dialog is not None


def test_exam_editor_weights(seeded_db) -> None:
    qapp()
    with get_session() as session:
        exam_id = session.scalar(select(Exam.id).where(Exam.title == CODE_EXAM_TITLE))
    dialog = ExamEditorDialog(exam_id, None)
    assert dialog.weight_spin.value() == 70 and dialog.complexity_weight_label.text() == "30 %"
    dialog.weight_spin.setValue(55)
    assert dialog.complexity_weight_label.text() == "45 %"
    draft = dialog.build_draft()
    assert (draft.weight_tests, draft.weight_complexity) == (0.55, 0.45)
    dialog._save()
    assert exam_admin.get_exam(exam_id).row.weight_tests == 0.55


@needs_gcc
def test_reference_dialog_shows_report(seeded_db) -> None:
    qapp()
    draft = CodeDraft(expected_time="O(1)", expected_space="O(1)", input_generator="int_n", sizes=[10, 20, 40],
                      test_cases=[TestCaseDraft("3\n", "6\n", False)])
    dialog = ReferenceDialog(draft, CORRECT)
    dialog.start()
    assert not dialog.run_button.isEnabled()
    qt_wait_until(lambda: dialog.run_button.isEnabled(), timeout=30)
    assert "hazır" in dialog.status_label.text() and dialog.warning_box.isHidden()
    assert "Testler 1/1" in dialog.report_widget.badge_texts


def test_reference_dialog_shows_errors(seeded_db) -> None:
    qapp()
    dialog = ReferenceDialog(CodeDraft(), "")
    dialog.start()
    qt_wait_until(lambda: dialog.run_button.isEnabled())
    assert "En az bir test ekleyin." in dialog.warning_box.text()


def test_question_dialog_fits_small_screen(seeded_db) -> None:
    """Kod sorusunun formu uzundur; pencere ekrandan taşarsa Kaydet düğmesine basılamaz."""
    qapp()
    dialog = QuestionDialog(question_bank.list_categories())
    dialog.type_combo.setCurrentIndex(dialog.type_combo.findData("code"))
    assert dialog.minimumSizeHint().height() < 600
