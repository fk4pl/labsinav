"""F9 P2/P3 regresyonları. Ön denetimdeki açık yedi senaryoyu doğrular."""

from datetime import timedelta
from pathlib import Path

import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from tests.qt_utils import qapp
from server.db.models import Exam, Question, User
from server.db.session import get_session, write_session
from server.services import auth, exam_admin, exam_session, grading, import_export, question_bank, results, students
from shared.protocol import SaveAnswerRequest
from student_app.exam_state import ExamState
from tests.code_helpers import CORRECT, STARTER, create_code_exam, submit_code
from tests.code_report_helpers import add_code_result, measurement
from tests.result_helpers import IP, T0, create_small_exam, student_id, take_exam
from tests.test_question_bank import code_draft

A = "260101001"
B = "260101016"


def workbook_rows(sheet):
    headers = [cell.value for cell in sheet[1]]
    return [dict(zip(headers, row)) for row in sheet.iter_rows(min_row=2, values_only=True)]


def test_LS09_starter_code_is_empty_everywhere(seeded_db, tmp_path):
    exam = create_code_exam()
    uid = student_id(A)
    # Başka cevaplar etkilenmemeli: sadece şık seçili kalsın.
    request = SaveAnswerRequest(exam_id=exam.exam_id, question_id=exam.mcq_id,
                                selected_option_id=exam.right_option)
    assert exam_session.save_answer(uid, request, IP, T0).answered_count == 1

    for code, filled in [(CORRECT, True), (STARTER, False),
                         ("  " + STARTER.strip() + "\n", False), ("  ", False),
                         (CORRECT, True), (STARTER, False)]:
        request = SaveAnswerRequest(exam_id=exam.exam_id, question_id=exam.code_id, code=code)
        saved = exam_session.save_answer(uid, request, IP, T0)
        assert saved.answered_count == 1 + int(filled)
        state = ExamState()
        state.load(exam_session.join_exam(exam.exam_id, uid, IP, T0))
        assert state.is_answered(exam.code_id) is filled
        assert state.unanswered_numbers() == ([] if filled else [1])
        live = exam_admin.get_live_snapshot(exam.exam_id)
        assert next(row for row in live.students if row.user_id == uid).answered_count == saved.answered_count

    sid = exam_session.submit(uid, exam.exam_id, IP, T0).submission_id
    grading.grade_submission(sid)
    row = results.student_results(exam.exam_id)[0]
    assert (row.blank, row.correct, row.score) == (1, 1, 10)
    code_row = results.code_student_rows(exam.exam_id, exam.code_id)[0]
    assert code_row.is_blank and code_row.points == 0
    path = tmp_path / "blank.xlsx"
    import_export.export_results_xlsx(exam.exam_id, path)
    with_workbook = load_workbook(path)
    try:
        assert workbook_rows(with_workbook["Öğrenciler"])[0]["Boş"] == 1
        assert workbook_rows(with_workbook["Kod Sonuçları"])[0]["Derlendi"] == "Boş"
    finally:
        with_workbook.close()


@pytest.mark.parametrize("password,accepted", [
    ("a" * 71, True), ("a" * 72, True), ("a" * 73, False),
    ("ü" * 36, True), ("ü" * 37, False),
])
def test_LS10_setup_and_change_password_byte_limit(empty_db, password, accepted):
    from instructor_app.ui.login import ChangePasswordDialog, FirstSetupDialog
    from tests.test_instructor_login_ui import fill

    qapp()
    first = FirstSetupDialog()
    fill(first, "Örnek Eğitmen", "ornek", password, password)
    first._submit()
    assert bool(first.result()) is accepted
    old = "gecerli123"
    if accepted:
        user = auth.authenticate("ornek", password)
        assert user is not None
        auth.change_password(user.id, password, old)
    else:
        assert not first.error_label.isHidden()
        assert "72 bayt" in first.error_label.text()
        assert not auth.has_instructor()
        user = auth.create_first_instructor("Örnek Eğitmen", "ornek", old, old)
    change = ChangePasswordDialog(user.id)
    change.old_input.setText(old)
    change.new_input.setText(password)
    change.repeat_input.setText(password)
    change._submit()
    assert bool(change.result()) is accepted
    if accepted:
        assert auth.authenticate("ornek", password)
        assert auth.authenticate("ornek", old) is None
    else:
        assert not change.error_label.isHidden()
        assert "72 bayt" in change.error_label.text()
        assert auth.authenticate("ornek", old)
        assert auth.authenticate("ornek", password) is None


def test_NX03_report_count_matches_students_after_moves(seeded_db, tmp_path):
    exam = create_small_exam()
    grading.grade_submission(take_exam(exam, A, option_id=exam.right_option))
    exam_session.stop_exam(exam.exam_id, T0 + timedelta(minutes=10))
    with get_session() as session:
        class_a = session.get(User, student_id(A)).class_id
        class_b = session.get(User, student_id(B)).class_id

    def assert_report(current, listed):
        summary = results.exam_summary(exam.exam_id)
        rows = results.student_results(exam.exam_id)
        assert summary.current_class_count == current
        assert summary.expected_count == len(rows) == listed
        assert summary.participant_count == 1
        assert next(row for row in rows if row.student_no == A).score == 10
        return summary, rows

    assert_report(15, 15)
    students.move_students([student_id(A)], class_b)
    assert_report(14, 15)  # eski sınav kâğıdı listede kalır
    students.move_students([student_id("260101002")], class_b)
    _, rows = assert_report(13, 14)
    assert not any(row.student_no == "260101002" for row in rows)
    students.move_students([student_id(B)], class_a)
    summary, rows = assert_report(14, 15)
    assert next(row for row in rows if row.student_no == B).status == "absent"

    path = tmp_path / "moved.xlsx"
    import_export.export_results_xlsx(exam.exam_id, path)
    workbook = load_workbook(path)
    try:
        values = dict(workbook["Özet"].iter_rows(min_row=3, values_only=True))
        assert values["Sınıf mevcudu (güncel)"] == 14
        assert values["Rapor öğrenci sayısı"] == workbook["Öğrenciler"].max_row - 1 == 15
    finally:
        workbook.close()

    from instructor_app.ui.results import ResultsPage
    qapp()
    page = ResultsPage()
    page.show_summary(summary)
    page.show_students(rows)
    assert "Güncel sınıf mevcudu: 14" in page.info_label.text()
    assert page.attendance_card.value_label.text() == "1 / 15"
    assert page.student_model.rowCount() == 15


def test_NX07_excel_distinguishes_unmeasured_complexity(seeded_db, tmp_path):
    exam = create_code_exam()
    cases = [
        (A, measurement(None, "O(n)", .5, .5, time_cause="insufficient"),
         "Ölçüm yetersiz", "Bir sınıf kötü", True),
        ("260101002", measurement("O(log n)", None, .5, .5),
         "Bir sınıf kötü", "Ölçüm yetersiz", True),
        ("260101003", measurement(None, None, 0, 0, time_cause="program_error"),
         "Belirlenemedi (uygun değil)", "Belirlenemedi (uygun değil)", False),
    ]
    for username, analysis, _, _, review in cases:
        sid = submit_code(exam, username, CORRECT)
        add_code_result(sid, exam.code_id, 4, analysis, needs_review=review)
    path = tmp_path / "fit.xlsx"
    import_export.export_results_xlsx(exam.exam_id, path)
    workbook = load_workbook(path)
    try:
        rows = {row["Öğrenci No"]: row for row in workbook_rows(workbook["Kod Sonuçları"])}
        for username, _, time_fit, space_fit, review in cases:
            row = rows[username]
            assert (row["Zaman Uyumu"], row["Bellek Uyumu"]) == (time_fit, space_fit)
            assert row["Elle Kontrol"] == ("Evet" if review else "Hayır")
    finally:
        workbook.close()


@pytest.mark.parametrize("length", [99_999, 100_000, 100_001])
def test_NX09_starter_code_limit_on_create_and_update(empty_db, length):
    # Çok satırlı metin; öğrencinin editöründeki karakter sınırıyla aynı uzunluk.
    starter = ("x" * 999 + "\n") * (length // 1000) + "x" * (length % 1000)
    draft = code_draft(starter_code=starter)
    original_id = question_bank.create_question(code_draft())
    original = question_bank.get_question(original_id).draft.code.starter_code
    if length > 100_000:
        assert any("100.000" in error for error in question_bank.validate_draft(draft))
        with pytest.raises(question_bank.QuestionBankError, match="100.000"):
            question_bank.create_question(draft)
        with pytest.raises(question_bank.QuestionBankError, match="100.000"):
            question_bank.update_question(original_id, draft)
        assert question_bank.get_question(original_id).draft.code.starter_code == original
    else:
        assert not question_bank.validate_draft(draft)
        question_id = question_bank.create_question(draft)
        question_bank.update_question(original_id, draft)
        assert question_bank.get_question(original_id).draft.code.starter_code == starter
        preview = question_bank.preview_question(question_id)
        assert preview.starter_code == starter
        if length == 100_000:
            from student_app.ui.exam_widgets import CodeEditor
            qapp()
            editor = CodeEditor(preview.starter_code)
            assert editor.value().code == starter


def test_NX09_legacy_oversized_starter_blocks_exam_start(seeded_db):
    exam = create_code_exam(start=False)
    with write_session() as session:
        session.get(Question, exam.code_id).code_question.starter_code = "a" * 100_001
    with pytest.raises(exam_session.ExamSessionError, match="100.000"):
        exam_session.start_exam(exam.exam_id, T0)
    with get_session() as session:
        assert session.get(Exam, exam.exam_id).status == "draft"


@pytest.mark.parametrize("length", [10, 199, 200])
def test_NX11_copy_keeps_suffix(seeded_db, length):
    exam = create_code_exam(start=False)
    original = "A" * length
    with write_session() as session:
        session.get(Exam, exam.exam_id).title = original
    new_id = exam_admin.duplicate_exam(exam.exam_id)
    with get_session() as session:
        copy = session.get(Exam, new_id)
        assert copy.id != exam.exam_id and copy.status == "draft"
        assert copy.title.endswith(" (kopya)")
        assert len(copy.title) <= 200 and copy.title != original
        assert session.get(Exam, exam.exam_id).title == original


def test_NX10_instructor_window_fits_logical_screen(seeded_db, monkeypatch):
    from PySide6.QtGui import QFont, QFontDatabase
    from instructor_app.main import MainWindow
    from instructor_app.server_bridge import ServerBridge
    from instructor_app.ui.results import ResultsPage
    from shared.theme import STYLESHEET
    from tests.test_instructor_exam_ui import FakeServer

    app = qapp()
    old_font, old_style = app.font(), app.styleSheet()
    registered = []
    for name in ("segoeui", "segoeuib", "consola", "arial"):
        font_path = Path("C:/Windows/Fonts") / f"{name}.ttf"
        if font_path.exists():
            registered.append(QFontDatabase.addApplicationFont(str(font_path)))
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)
    monkeypatch.setattr("instructor_app.main.get_local_ip", lambda: "127.0.0.1")
    server = FakeServer()
    server.port = 8765
    exam = create_code_exam()
    grading.grade_submission(submit_code(exam, A, STARTER))
    exam_session.stop_exam(exam.exam_id, T0 + timedelta(minutes=1))
    with get_session() as session:
        user = session.scalar(select(User).where(User.role == "instructor"))
    window = MainWindow(server, ServerBridge(), user)
    try:
        window.show()
        for width, height in [(1093, 614), (910, 512), (1366, 768)]:
            window.resize(width, height)
            app.processEvents()
            for index in range(window.tabs.count()):
                window.tabs.setCurrentIndex(index)
                app.processEvents()
                assert window.width() <= width and window.height() <= height, (
                    window.tabs.tabText(index), window.size(), (width, height)
                )
                page = window.tabs.currentWidget()
                if isinstance(page, ResultsPage):
                    assert page.student_model.rowCount() == 15
                    page.tabs.setCurrentIndex(2)
                    app.processEvents()
                    if height <= 614:
                        bar = page.content_scroll.verticalScrollBar()
                        assert bar.maximum() > 0
                        bar.setValue(bar.maximum())
                        assert bar.value() == bar.maximum()
                    assert window.width() <= width and window.height() <= height
    finally:
        window.hide()
        window.deleteLater()
        app.processEvents()
        app.setStyleSheet(old_style)
        app.setFont(old_font)
        for font_id in registered:
            if font_id >= 0:
                QFontDatabase.removeApplicationFont(font_id)


def test_NX11_duplicate_of_maximum_length_copy_changes_title(seeded_db):
    exam = create_code_exam(start=False)
    original = "A" * 192 + " (kopya)"
    with write_session() as session:
        session.get(Exam, exam.exam_id).title = original
    copied_id = exam_admin.duplicate_exam(exam.exam_id)
    with get_session() as session:
        copied = session.get(Exam, copied_id)
        assert copied.title != original
        assert copied.title.endswith(" (2. kopya)") and len(copied.title) <= 200
