"""Klasik soru penceresindeki kabul edilen cevap listesi (ClassicEditor)."""

from tests.qt_utils import qapp  # önce gelmeli (offscreen)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from instructor_app.ui.question_dialog import ClassicEditor  # noqa: E402


def listed(editor: ClassicEditor) -> list[str]:
    return [editor.list_widget.item(i).text() for i in range(editor.list_widget.count())]


def test_add_button_adds_answer_once() -> None:
    qapp()
    editor = ClassicEditor()
    editor.answer_input.setText("İstanbul")
    editor.add_button.click()
    assert listed(editor) == ["İstanbul"]
    assert editor.answer_input.text() == ""

    editor.answer_input.setText("İstanbul")  # tekrar
    editor.add_button.click()
    assert listed(editor) == ["İstanbul"]
    assert editor.answer_input.text() == ""


def test_enter_adds_answer_once() -> None:
    qapp()
    editor = ClassicEditor()
    editor.answer_input.setText("Ankara")
    QTest.keyClick(editor.answer_input, Qt.Key.Key_Return)
    assert listed(editor) == ["Ankara"]
    assert editor.answer_input.text() == ""

    editor.answer_input.setText("Ankara")
    QTest.keyClick(editor.answer_input, Qt.Key.Key_Return)
    assert listed(editor) == ["Ankara"]


def test_answers_still_include_pending_text() -> None:
    """Kaydet'te kutuda yazılı kalmış cevap da alınır (davranış değişmedi)."""
    qapp()
    editor = ClassicEditor()
    editor.set_answers(["İstanbul"])
    editor.answer_input.setText("  Konstantinopolis ")
    assert editor.answers() == ["İstanbul", "Konstantinopolis"]
    assert listed(editor) == ["İstanbul"]
