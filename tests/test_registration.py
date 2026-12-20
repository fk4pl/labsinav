"""Öğrencinin kendi kaydı: kayıt kodu, register_student, register mesajı, istemci ve pencere."""

import threading
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError

from tests.qt_utils import qapp, qt_wait_until  # önce gelmeli (offscreen)

from server.db import session as db_session  # noqa: E402
from server.db.models import EventLog, Exam, SchoolClass, User  # noqa: E402
from server.db.session import get_session, write_session  # noqa: E402
from server.net.ws_server import MAX_WRONG_JOIN_CODES, WsServer  # noqa: E402
from server.services import exam_session, registration, students  # noqa: E402
from server.services.auth import authenticate  # noqa: E402
from server.services.registration import ALREADY_REGISTERED, RegistrationError  # noqa: E402
from shared.protocol import RegisterRequest  # noqa: E402
from student_app.net.client import ServerClient  # noqa: E402
from student_app.ui.register_dialog import RegisterDialog  # noqa: E402
from tests.test_ws_exam_flow import (  # noqa: E402,F401 — fixture'lar
    DURATION,
    T0,
    FakeClock,
    clock,
    exam_id,
    grading_spy,
    login,
    observer,
    open_client,
    recv,
    send,
    server,
)

NEW_NO = "260199001"
PASSWORD = "gizli-sifre"


def class_a_id() -> int:
    return students.list_classes()[0].id


@pytest.fixture
def code(seeded_db) -> str:
    return registration.generate_join_code(class_a_id())


def register(code: str, student_no: str = NEW_NO, **changes: str) -> int:
    form = dict(first_name="Deniz", last_name="Kaya", student_no=student_no, join_code=code,
                password=PASSWORD, password_again=PASSWORD)
    form.update(changes)
    return registration.register_student(**form)


# --- Kayıt kodu ---

def test_new_join_code_uses_unambiguous_alphabet() -> None:
    for _ in range(200):
        value = registration.new_join_code()
        assert len(value) == 8
        assert not set(value) & set("O0I1L")
        assert set(value) <= set(registration.JOIN_CODE_ALPHABET)


def test_generate_renew_and_clear(seeded_db) -> None:
    class_id = class_a_id()
    assert registration.get_join_code(class_id) is None
    first = registration.generate_join_code(class_id)
    second = registration.generate_join_code(class_id)
    assert first != second and registration.get_join_code(class_id) == second
    with pytest.raises(RegistrationError) as exc:
        register(first)  # eski kod geçersiz
    assert exc.value.wrong_code
    registration.clear_join_code(class_id)
    with pytest.raises(RegistrationError):
        register(second)  # kodu olmayan sınıfa kayıt yapılamaz


def test_join_codes_are_unique_in_database(seeded_db, code: str) -> None:
    other = students.list_classes()[1].id
    with pytest.raises(IntegrityError):
        with write_session() as session:
            session.get(SchoolClass, other).join_code = code


def test_init_db_adds_join_code_column_and_unique_index(tmp_path: Path) -> None:
    db_session.configure(tmp_path / "old.db")
    engine = db_session.get_engine()
    db_session.init_db()
    with engine.begin() as connection:  # eski sürümü taklit et
        connection.execute(text("DROP INDEX ix_classes_join_code"))
        connection.execute(text("ALTER TABLE classes DROP COLUMN join_code"))
        connection.execute(text("INSERT INTO classes (name) VALUES ('A'), ('B')"))
    db_session.init_db()
    db_session.init_db()
    assert "join_code" in {c["name"] for c in inspect(engine).get_columns("classes")}
    with pytest.raises(Exception):
        with engine.begin() as connection:
            connection.execute(text("UPDATE classes SET join_code = 'AAAA2222'"))
    engine.dispose()


# --- register_student ---

def test_register_creates_active_student(code: str) -> None:
    user_id = register(code.lower()[:4] + "-" + code.lower()[4:])  # küçük harf ve tire de kabul
    user = authenticate(NEW_NO, PASSWORD)
    assert user is not None and user.id == user_id
    assert user.role == "student" and user.is_active
    assert user.full_name == "Deniz Kaya" and user.class_id == class_a_id()


@pytest.mark.parametrize(("changes", "message"), [
    ({"student_no": "26A01"}, "sadece rakam"),
    ({"student_no": "1" * 21}, "en fazla 20"),
    ({"first_name": "  "}, "Ad boş"),
    ({"last_name": ""}, "Soyad boş"),
    ({"first_name": "a" * 71}, "en fazla 70"),
    ({"password": "kisa", "password_again": "kisa"}, "en az 6"),
    ({"password_again": "baska-sifre"}, "aynı değil"),
    ({"password": "ş" * 40, "password_again": "ş" * 40}, "72 bayt"),
])
def test_register_validation(code: str, changes: dict, message: str) -> None:
    with pytest.raises(RegistrationError, match=message):
        register(code, **changes)
    with get_session() as session:
        assert session.scalar(select(User).where(User.username == NEW_NO)) is None


def test_register_existing_number(code: str) -> None:
    with pytest.raises(RegistrationError) as exc:
        register(code, student_no="260101001")
    assert exc.value.message == ALREADY_REGISTERED and not exc.value.wrong_code
    assert authenticate("260101001", "260101001") is not None  # eski hesap değişmedi


def test_wrong_code_checked_before_number(code: str) -> None:
    """Kodu bilmeyen, hangi numaranın kayıtlı olduğunu öğrenemez."""
    with pytest.raises(RegistrationError) as exc:
        register("YANLIS22", student_no="260101001")
    assert exc.value.wrong_code


def test_integrity_error_becomes_already_registered(code: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """Ön kontrolü geçen ikinci kayıt (yarış durumu) veri tabanının UNIQUE kuralına takılır."""
    register(code)
    monkeypatch.setattr(registration, "_username_taken", lambda _session, _name: False)
    with pytest.raises(RegistrationError) as exc:
        register(code)
    assert exc.value.message == ALREADY_REGISTERED


def test_two_simultaneous_registrations(code: str) -> None:
    results: list[str] = []

    def attempt() -> None:
        try:
            register(code)
            results.append("ok")
        except RegistrationError as error:
            results.append(error.message)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == sorted(["ok", ALREADY_REGISTERED])
    with get_session() as session:
        assert len(session.scalars(select(User).where(User.username == NEW_NO)).all()) == 1


# --- register mesajı (sunucu) ---

def payload(code: str, student_no: str = NEW_NO) -> dict:
    return {"first_name": "Deniz", "last_name": "Kaya", "student_no": student_no, "join_code": code,
            "password": PASSWORD, "password_again": PASSWORD}


def test_ws_register_logs_in_and_logs_event(server: WsServer, code: str) -> None:
    with open_client(server) as ws:
        send(ws, "register", payload(code), "reg")
        reply = recv(ws)
        assert reply["type"] == "login_ok" and reply["id"] == "reg"
        assert reply["payload"]["user"]["username"] == NEW_NO
        assert reply["payload"]["user"]["class_name"] == "1. Öğretim A"
        send(ws, "ping", {}, "p")
        assert recv(ws)["type"] == "pong"  # oturum açık
    assert [s.username for s in server.connected_students()] in ([NEW_NO], [])
    with get_session() as session:
        events = [e.event for e in session.scalars(select(EventLog).where(EventLog.username == NEW_NO))]
    assert "registered" in events and "login" in events


def test_ws_register_repeated_request_does_not_duplicate(server: WsServer, code: str) -> None:
    with open_client(server) as ws:
        send(ws, "register", payload(code))
        assert recv(ws)["type"] == "login_ok"
    with open_client(server) as ws:  # bağlantı koptu, istek tekrar gönderildi
        send(ws, "register", payload(code))
        reply = recv(ws)
    assert reply["payload"]["code"] == "REGISTER_REJECTED"
    assert reply["payload"]["message"] == ALREADY_REGISTERED


def test_ws_wrong_codes_lock_ip_for_60_seconds(server: WsServer, code: str, clock: FakeClock) -> None:
    for _ in range(MAX_WRONG_JOIN_CODES):
        with open_client(server) as ws:  # her denemede yeni bağlantı: sayaç IP'ye bağlı
            send(ws, "register", payload("YANLIS22"))
            assert recv(ws)["payload"]["code"] == "REGISTER_REJECTED"
    with open_client(server) as ws:
        send(ws, "register", payload(code))  # doğru kod bile bekletilir
        reply = recv(ws)
        assert reply["payload"]["code"] == "TOO_MANY_ATTEMPTS"
        assert "60 saniye" in reply["payload"]["message"]
        clock.advance(timedelta(seconds=61))
        send(ws, "register", payload(code))
        assert recv(ws)["type"] == "login_ok"


def test_ws_fewer_wrong_codes_do_not_lock(server: WsServer, code: str) -> None:
    with open_client(server) as ws:
        for _ in range(MAX_WRONG_JOIN_CODES - 1):
            send(ws, "register", payload("YANLIS22"))
            recv(ws)
        send(ws, "register", payload(code))
        assert recv(ws)["type"] == "login_ok"


def test_ws_register_validation_error(server: WsServer, code: str) -> None:
    with open_client(server) as ws:
        send(ws, "register", payload(code, student_no="abc"))
        reply = recv(ws)
    assert reply["payload"]["code"] == "REGISTER_REJECTED" and "rakam" in reply["payload"]["message"]


# --- İstemci ve pencere ---

@pytest.fixture
def client() -> Iterator[ServerClient]:
    qapp()
    c = ServerClient()
    yield c
    c.close()


def form(code: str, student_no: str = NEW_NO) -> RegisterRequest:
    return RegisterRequest(**payload(code, student_no))


def test_client_register_then_credentials_saved(server: WsServer, code: str, client: ServerClient) -> None:
    users: list = []
    client.logged_in.connect(users.append)
    client.register("127.0.0.1", server.port, form(code))
    qt_wait_until(lambda: bool(users))
    assert users[0].username == NEW_NO
    assert client._credentials is not None and client._credentials.username == NEW_NO
    assert client._credentials.password == PASSWORD  # yeniden bağlanınca normal giriş


def test_client_register_failed(server: WsServer, code: str, client: ServerClient) -> None:
    failures: list[str] = []
    client.register_failed.connect(failures.append)
    client.register("127.0.0.1", server.port, form(code, student_no="260101001"))
    qt_wait_until(lambda: bool(failures))
    assert failures == [ALREADY_REGISTERED]
    assert client._credentials is None


def test_register_dialog_checks_and_emits() -> None:
    qapp()
    dialog = RegisterDialog()
    sent: list[RegisterRequest] = []
    dialog.register_requested.connect(sent.append)
    dialog.save_button.click()
    assert not sent and "Bütün alanları" in dialog.error_label.text()
    for field, value in ((dialog.first_name_input, "Deniz"), (dialog.last_name_input, "Kaya"),
                         (dialog.student_no_input, NEW_NO), (dialog.join_code_input, "abcd2345"),
                         (dialog.password_input, PASSWORD), (dialog.again_input, "baska")):
        field.setText(value)
    dialog.save_button.click()
    assert not sent and "aynı değil" in dialog.error_label.text()
    dialog.again_input.setText(PASSWORD)
    dialog.save_button.click()
    assert len(sent) == 1 and sent[0].student_no == NEW_NO
    assert not dialog.save_button.isEnabled()


def test_students_page_join_code_buttons(seeded_db, monkeypatch: pytest.MonkeyPatch) -> None:
    from instructor_app.ui import students as students_ui
    from instructor_app.ui.students import StudentsPage

    qapp()
    monkeypatch.setattr(students_ui, "ask_yes_no", lambda *_args, **_kw: True)
    page = StudentsPage()
    assert page.join_code_button.text() == "Kayıt kodu oluştur"
    assert not page.close_registration_button.isEnabled()
    page.join_code_button.click()
    current = registration.get_join_code(page.current_class_id())
    assert current and current in page.join_code_label.text()
    assert page.join_code_button.text() == "Kodu yenile"
    page.join_code_button.click()
    assert registration.get_join_code(page.current_class_id()) != current
    page.close_registration_button.click()
    assert registration.get_join_code(page.current_class_id()) is None


# --- Sınav devam ederken kayıt ---


def exam_class_id(exam_id: int) -> int:
    with get_session() as session:
        return session.get(Exam, exam_id).class_id


def exam_class_code(exam_id: int) -> str:
    return registration.generate_join_code(exam_class_id(exam_id))


def test_register_rejected_while_exam_running(seeded_db, exam_id: int) -> None:
    code = exam_class_code(exam_id)
    exam_session.start_exam(exam_id, T0)
    with pytest.raises(RegistrationError) as exc:
        register(code)
    assert exc.value.message == registration.EXAM_RUNNING and not exc.value.wrong_code
    with get_session() as session:
        assert session.scalar(select(User).where(User.username == NEW_NO)) is None


def test_register_allowed_after_exam_finished(seeded_db, exam_id: int) -> None:
    code = exam_class_code(exam_id)
    exam_session.start_exam(exam_id, T0)
    exam_session.stop_exam(exam_id, T0 + timedelta(minutes=5))
    register(code)
    assert authenticate(NEW_NO, PASSWORD) is not None


def test_instructor_can_still_add_student_during_exam(seeded_db, exam_id: int) -> None:
    exam_session.start_exam(exam_id, T0)
    students.create_student(NEW_NO, "Deniz Kaya", exam_class_id(exam_id))
    assert authenticate(NEW_NO, NEW_NO) is not None


def test_ws_register_rejected_during_exam_but_late_student_joins(
    server: WsServer, exam_id: int,
) -> None:
    code = exam_class_code(exam_id)
    ends_at = server.start_exam(exam_id)
    with open_client(server) as ws:
        send(ws, "register", payload(code))
        reply = recv(ws)
    assert reply["payload"]["code"] == "REGISTER_REJECTED"
    assert reply["payload"]["message"] == "Sınav devam ederken kayıt yapılamaz. Eğitmene başvurun."

    with open_client(server) as ws:  # kayıtlı öğrenci geç geldi: sınava girer, süre değişmez
        login(ws, "260101001")
        start = recv(ws)
    assert start["type"] == "exam_start"
    assert start["payload"]["exam"]["id"] == exam_id
    assert start["payload"]["ends_at"].replace("Z", "+00:00") == ends_at.isoformat()
    assert ends_at == T0 + DURATION
