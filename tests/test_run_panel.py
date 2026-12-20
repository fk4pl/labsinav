"""RunPanel (Derle ve Test Et / Karmaşıklığı Ölç) ve kod editörü için ekransız testler."""

from tests.qt_utils import qapp  # önce gelmeli (offscreen)

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent

from shared.protocol import MeasurePoint, MeasureResult, RunResult, SampleTest, TestResultForStudent
from student_app.demo import DemoBackend, fake_measure_result, fake_run_result
from student_app.main import StudentWindow
from student_app.ui.exam_widgets import CodeEditor, SampleTestsView
from student_app.ui.run_panel import (
    HIDDEN_TEXT,
    MEASURE_BUSY_TEXT,
    RUN_BUSY_TEXT,
    RUN_STALE_TEXT,
    STALE_TEXT,
    RunPanel,
)
from tests.qt_utils import qt_wait_until


class Env:
    def __init__(self) -> None:
        qapp()
        self.code = "int main(){}"
        self.panel = RunPanel(lambda: self.code)
        self.panel.set_online(True)
        self.run_requests: list[str] = []
        self.measure_requests: list[str] = []
        self.panel.run_requested.connect(self.run_requests.append)
        self.panel.measure_requested.connect(self.measure_requests.append)


@pytest.fixture
def env() -> Env:
    return Env()


def rows(table) -> list[list[str]]:
    return [[table.item(r, c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]


def test_run_shows_busy_and_disables_button(env: Env) -> None:
    env.panel.start_run()
    assert env.run_requests == ["int main(){}"]
    assert env.panel.run_status.text() == RUN_BUSY_TEXT
    assert not env.panel.run_button.isEnabled()
    env.panel.start_run()  # meşgulken ikinci istek gitmez
    assert len(env.run_requests) == 1


def test_compile_error_box(env: Env) -> None:
    env.panel.start_run()
    env.panel.show_run_result(RunResult(question_id=1, compiled=False, compile_output="main.c:3: error"))
    assert not env.panel.compile_error.isHidden()
    assert env.panel.compile_error.toPlainText() == "main.c:3: error"
    assert env.panel.compile_error.isReadOnly()
    assert env.panel.compile_title.text() == "Derleme hatası:"
    assert env.panel.test_table.isHidden() and env.panel.summary.isHidden()
    assert env.panel.run_button.isEnabled()


def test_result_table_and_summary(env: Env) -> None:
    env.panel.show_run_result(fake_run_result(1))
    assert env.panel.summary.text() == "3 / 4 test geçti"
    assert env.panel.summary.property("level") == "warning"
    assert env.panel.hidden_summary.text() == "Gizli testler: 1 / 2"
    assert rows(env.panel.test_table) == [
        ["1", "Örnek", "✓ Geçti", "2.1"],
        ["2", "Örnek", "✓ Geçti", "2.4"],
        ["3", "Gizli", "✓ Geçti", "—"],
        ["4", "Gizli", "✗ Yanlış çıktı", "—"],
    ]


@pytest.mark.parametrize("passed,total,level", [(5, 5, "ok"), (2, 5, "warning"), (0, 5, "danger")])
def test_summary_colors(env: Env, passed: int, total: int, level: str) -> None:
    env.panel.show_run_result(RunResult(question_id=1, compiled=True, passed=passed, total=total))
    assert env.panel.summary.property("level") == level


def test_status_texts(env: Env) -> None:
    tests = [TestResultForStudent(order=i, hidden=False, status=s, input="", expected_output="", actual_output="")
             for i, s in enumerate(["time_limit", "memory_limit", "runtime_error"], start=1)]
    env.panel.show_run_result(RunResult(question_id=1, compiled=True, tests=tests, passed=0, total=3))
    assert [r[2] for r in rows(env.panel.test_table)] == ["⏱ Süre aşıldı", "Bellek aşıldı", "Çalışma hatası"]


def test_visible_test_detail_and_hidden_test_has_none(env: Env) -> None:
    env.panel.show_run_result(fake_run_result(1))
    env.panel.test_table.selectRow(0)  # görünür test
    assert not env.panel.detail_widget.isHidden()
    boxes = env.panel.detail_boxes
    assert (boxes["input"].toPlainText(), boxes["expected"].toPlainText(), boxes["actual"].toPlainText()) \
        == ("5\n", "15\n", "15\n")
    env.panel.test_table.selectRow(3)  # gizli test
    assert env.panel.detail_widget.isHidden()
    assert env.panel.detail_note.text() == HIDDEN_TEXT


def test_messages_shown_in_panel_and_button_reenabled(env: Env) -> None:
    env.panel.start_run()
    env.panel.show_run_message("Önceki işlem bitmeden tekrar çalıştırılamaz.")
    assert env.panel.run_status.text().startswith("Önceki işlem")
    assert env.panel.run_button.isEnabled()


def test_buttons_disabled_offline_and_when_locked(env: Env) -> None:
    env.panel.set_online(False)
    assert not env.panel.run_button.isEnabled() and not env.panel.measure_button.isEnabled()
    env.panel.set_online(True)
    assert env.panel.run_button.isEnabled()
    env.panel.set_locked(True)  # sınav bitti / gönderildi
    assert not env.panel.run_button.isEnabled() and not env.panel.measure_button.isEnabled()
    env.panel.start_run()
    assert env.run_requests == []


def test_going_offline_clears_busy_state(env: Env) -> None:
    env.panel.start_run()
    env.panel.set_online(False)
    assert not env.panel.run_busy
    assert "Bağlantı koptu" in env.panel.run_status.text()


def test_measure_busy_and_run_still_works(env: Env) -> None:
    env.panel.start_measure()
    assert env.panel.measure_status.text() == MEASURE_BUSY_TEXT
    assert not env.panel.measure_button.isEnabled()
    assert env.panel.run_button.isEnabled()  # ölçüm sürerken Derle ve Test Et çalışır
    env.panel.start_run()
    assert env.run_requests == ["int main(){}"]


@pytest.mark.parametrize("fit,symbol,level", [(1, "✓", "ok"), (0.5, "~", "warning"), (0, "✗", "danger")])
def test_fit_colors(env: Env, fit, symbol: str, level: str) -> None:
    env.panel.start_measure()
    env.panel.show_measure_result(MeasureResult(
        question_id=1, compiled=True, time_complexity="O(n^2)", space_complexity="O(1)",
        expected_time="O(n)", expected_space="O(1)", time_fit=fit, space_fit=1))
    assert env.panel.time_line.text() == f"Zaman: O(n²) — beklenen O(n) {symbol}"
    assert env.panel.time_line.property("level") == level
    assert env.panel.space_line.text() == "Bellek: O(1) — beklenen O(1) ✓"
    assert env.panel.space_line.property("level") == "ok"


def test_unknown_complexity_shows_note(env: Env) -> None:
    env.panel.start_measure()
    env.panel.show_measure_result(MeasureResult(
        question_id=1, compiled=True, expected_time="O(n)", note="Program büyük girdide hata verdi.",
        points=[MeasurePoint(n=1000, time_ms=None, memory_kb=None, status="runtime_error")]))
    assert env.panel.time_line.text() == "Zaman: belirlenemedi — beklenen O(n)"
    assert env.panel.measure_note.text() == "Program büyük girdide hata verdi."
    assert rows(env.panel.measure_table) == [["1000", "—", "—"]]


def test_measure_table_and_explanation(env: Env) -> None:
    env.panel.start_measure()
    env.panel.show_measure_result(fake_measure_result(1, quadratic=True))
    assert rows(env.panel.measure_table)[0] == ["1000", "40.0", "800"]
    assert not env.panel.explanation.isHidden()
    assert "Puanın bir kısmı buna göre verilir" in env.panel.explanation.text()


def test_stale_warning_when_code_changes(env: Env) -> None:
    env.panel.start_measure()
    env.panel.show_measure_result(fake_measure_result(1, quadratic=False))
    assert env.panel.stale_label.isHidden()
    env.code = "int main(){ return 1; }"
    env.panel.update_stale_warning()
    assert env.panel.stale_label.text() == STALE_TEXT and not env.panel.stale_label.isHidden()
    env.code = "  int main(){}  "  # sadece baş/son boşluk farkı: uyarı yok
    env.panel.update_stale_warning()
    assert env.panel.stale_label.isHidden()


def test_stale_warning_for_test_results(env: Env) -> None:
    env.panel.start_run()
    env.panel.show_run_result(fake_run_result(1))
    env.panel.update_stale_warning()
    assert env.panel.run_stale_label.isHidden()
    env.code = "int main(){ return 1; }"
    env.panel.update_stale_warning()
    assert env.panel.run_stale_label.text() == RUN_STALE_TEXT and not env.panel.run_stale_label.isHidden()
    env.panel.start_run()  # yeni test: eski uyarı kalkar
    assert env.panel.run_stale_label.isHidden()


def test_code_error_affects_only_its_question() -> None:
    qapp()
    window = StudentWindow(DemoBackend(30))
    window.backend.start()
    view = window.exam_view
    page = next(p for p in view._pages if p.question.type == "code")
    page.run_panel.start_measure()
    window.backend.code_error_received.emit("measure_code", 9999, "RUN_BUSY", "meşgul")  # başka soru
    assert page.run_panel.measure_busy
    window.backend.code_error_received.emit("measure_code", page.question.id, "MEASURE_DISABLED", "Ölçüm kapalı.")
    assert not page.run_panel.measure_busy and page.run_panel.measure_button.isHidden()
    assert page.run_panel.measure_status.text() == "Ölçüm kapalı."


def test_measure_disabled_hides_button(env: Env) -> None:
    env.panel.disable_measure()
    assert env.panel.measure_button.isHidden()


def test_results_survive_question_navigation() -> None:
    qapp()
    backend = DemoBackend(30)
    window = StudentWindow(backend)
    backend.start()
    view = window.exam_view
    code_index = next(i for i, p in enumerate(view._pages) if p.question.type == "code")
    panel = view._pages[code_index].run_panel
    view.on_run_result(fake_run_result(view._pages[code_index].question.id))
    view.go_to(0)
    view.go_to(code_index)
    assert panel.summary.text() == "3 / 4 test geçti"


def test_demo_end_to_end_signals() -> None:
    qapp()
    backend = DemoBackend(30)
    window = StudentWindow(backend)
    backend.start()
    view = window.exam_view
    page = next(p for p in view._pages if p.question.type == "code")
    panel = page.run_panel
    assert len(page.question.sample_tests) == 2
    page.editor._edit.setPlainText("HATA")
    panel.start_run()
    qt_wait_until(lambda: not panel.compile_error.isHidden())
    assert "HATA" in panel.compile_error.toPlainText()
    page.editor._edit.setPlainText("for(;;){} for(;;){}")
    panel.start_run()
    qt_wait_until(lambda: not panel.summary.isHidden())
    panel.start_measure()
    qt_wait_until(lambda: not panel.time_line.isHidden() and panel.time_line.text().startswith("Zaman: O(n²)"))
    assert panel.time_line.text() == "Zaman: O(n²) — beklenen O(n) ✗"


def test_sample_tests_view_has_readonly_boxes() -> None:
    qapp()
    view = SampleTestsView([SampleTest(input="5\n", expected_output="15\n")])
    from PySide6.QtWidgets import QPlainTextEdit
    boxes = view.findChildren(QPlainTextEdit)
    assert [b.toPlainText() for b in boxes] == ["5\n", "15\n"]
    assert all(b.isReadOnly() for b in boxes)


def press_enter(edit) -> None:
    edit.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Return, Qt.KeyboardModifier.NoModifier, "\r"))


def test_editor_keeps_indent_and_tab_is_four_spaces() -> None:
    qapp()
    editor = CodeEditor("")
    edit = editor._edit
    edit.setPlainText("    int x;")
    edit.moveCursor(edit.textCursor().MoveOperation.End)
    press_enter(edit)
    assert edit.toPlainText() == "    int x;\n    "
    edit.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Tab, Qt.KeyboardModifier.NoModifier, "\t"))
    assert edit.toPlainText().endswith("\n        ")  # 4 + 4 boşluk


def test_editor_line_numbers_follow_block_count() -> None:
    qapp()
    editor = CodeEditor("a\nb\nc\n")
    edit = editor._edit
    assert edit.blockCount() == 4
    assert edit.viewportMargins().left() == edit.line_number_width() > 0


def test_new_student_does_not_inherit_unsaved_answers() -> None:
    """A'nın kaydedilmemiş cevabı, aynı bilgisayarda giriş yapan B'nin adına gönderilmemeli."""
    qapp()
    from shared.protocol import LoginOk, SavedAnswer, UserInfo
    from student_app.net.client import ServerClient

    demo = DemoBackend(30)
    window = StudentWindow(ServerClient())
    window._on_logged_in(UserInfo(id=1, username="A", full_name="A"))
    starts = []
    demo.exam_started.connect(starts.append)
    demo.start()
    window._on_exam_started(starts[0])
    question_id = window.exam_view.state.questions[0].id
    window.exam_view.state.set_answer(question_id, SavedAnswer(text_answer="A'nın cevabı"))
    sent = []
    window.exam_view.save_requested.connect(sent.append)
    window.backend._on_login_ok(LoginOk(user=UserInfo(id=2, username="B", full_name="B")))
    assert sent == []
