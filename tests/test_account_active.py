"""Hesap pasifleştirme: users.is_active, students.set_active, giriş reddi, sonuçlar, Öğrenciler sekmesi."""

from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text

from tests.qt_utils import qapp  # önce gelmeli (offscreen)

from instructor_app.ui import students as students_ui  # noqa: E402
from instructor_app.ui.students import StudentsPage  # noqa: E402
from server.db import session as db_session  # noqa: E402
from server.db.models import EventLog, User  # noqa: E402
from server.db.session import get_session  # noqa: E402
from server.net.ws_server import WsServer  # noqa: E402
from server.services import exam_session, grading, results, students  # noqa: E402
from server.services.auth import authenticate  # noqa: E402
from server.services.students import StudentAdminError  # noqa: E402
from tests.result_helpers import create_small_exam, take_exam  # noqa: E402
from tests.test_ws_exam_flow import (  # noqa: E402,F401 — fixture'lar
    T0,
    clock,
    exam_id,
    grading_spy,
    login,
    observer,
    open_client,
    recv,
    recv_type,
    send,
    server,
)


def student_id(username: str) -> int:
    with get_session() as session:
        return session.scalar(select(User.id).where(User.username == username))


def test_init_db_adds_missing_is_active_column(tmp_path: Path) -> None:
    db_session.configure(tmp_path / "old.db")
    engine = db_session.get_engine()
    db_session.init_db()
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE users DROP COLUMN is_active"))
        connection.execute(text(
            "INSERT INTO users (username, full_name, password_hash, role) VALUES ('eski', 'Eski', 'x', 'student')"
        ))
    db_session.init_db()
    assert "is_active" in {c["name"] for c in inspect(engine).get_columns("users")}
    with get_session() as session:
        assert session.scalar(select(User.is_active).where(User.username == "eski")) is True
    engine.dispose()


def test_new_students_are_active(seeded_db) -> None:
    rows = students.list_students(students.list_classes()[0].id)
    assert rows and all(row.is_active for row in rows)


def test_set_active_toggles(seeded_db) -> None:
    sid = student_id("260101001")
    students.set_active(sid, False)
    row = next(r for r in students.list_students(students.list_classes()[0].id) if r.id == sid)
    assert row.is_active is False
    students.set_active(sid, True)
    with get_session() as session:
        assert session.get(User, sid).is_active is True


def test_set_active_rejects_instructor(seeded_db) -> None:
    with pytest.raises(StudentAdminError):
        students.set_active(student_id("egitmen"), False)


def test_cannot_deactivate_during_exam_but_results_kept(seeded_db) -> None:
    small = create_small_exam()
    grading.grade_submission(take_exam(small, "260101001", option_id=small.right_option, text="İstanbul"))
    take_exam(small, "260101004", option_id=small.right_option, submit=False)   # devam ediyor

    with pytest.raises(StudentAdminError, match="devam eden sınavı"):
        students.set_active(student_id("260101004"), False)

    students.set_active(student_id("260101001"), False)  # sınavını göndermiş: pasifleştirilebilir
    rows = {r.student_no: r for r in results.student_results(small.exam_id)}
    assert rows["260101001"].status == "submitted" and rows["260101001"].score == 15


def test_inactive_student_has_no_active_exam(seeded_db, exam_id: int) -> None:
    exam_session.start_exam(exam_id, T0)
    sid = student_id("260101001")
    assert exam_session.find_active_exam_for_student(sid, T0) == exam_id
    students.set_active(sid, False)
    assert exam_session.find_active_exam_for_student(sid, T0) is None


def test_inactive_student_cannot_login(server: WsServer) -> None:
    students.set_active(student_id("260101001"), False)
    with open_client(server) as ws:
        send(ws, "login", {"username": "260101001", "password": "260101001"})
        reply = recv(ws)
    assert reply["payload"]["code"] == "ACCOUNT_INACTIVE"
    assert reply["payload"]["message"] == "Hesabınız pasif, eğitmene başvurun."
    with get_session() as session:
        logged = session.scalar(select(EventLog).where(EventLog.event == "login_failed"))
    assert logged is not None and "Pasif" in logged.detail


def test_inactive_wrong_password_gets_normal_error(server: WsServer) -> None:
    """Pasif olduğu, ancak doğru şifreyle öğrenilebilir."""
    students.set_active(student_id("260101001"), False)
    with open_client(server) as ws:
        send(ws, "login", {"username": "260101001", "password": "yanlis"})
        assert recv(ws)["payload"]["code"] == "INVALID_CREDENTIALS"


def test_reactivated_student_can_login(server: WsServer) -> None:
    sid = student_id("260101001")
    students.set_active(sid, False)
    students.set_active(sid, True)
    with open_client(server) as ws:
        login(ws, "260101001")


def test_instructor_login_unaffected(seeded_db) -> None:
    assert authenticate("egitmen", "egitmen123") is not None


def test_students_page_toggle_button(seeded_db, monkeypatch) -> None:
    qapp()
    monkeypatch.setattr(students_ui, "ask_yes_no", lambda *_args, **_kw: True)
    page = StudentsPage()
    page.table.selectRow(0)
    assert page.active_button.isEnabled() and page.active_button.text() == "Pasifleştir"
    page.active_button.click()
    assert page.table.item(0, 2).text() == "Pasif"
    assert page.active_button.text() == "Etkinleştir"  # seçim korunur
    page.active_button.click()
    assert page.table.item(0, 2).text() == "Etkin"
