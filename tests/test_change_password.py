"""Öğrenci şifre değiştirme: change_password mesajı (sunucu), ServerClient ve pencere."""

from collections.abc import Iterator

import pytest

from tests.qt_utils import qapp, qt_wait_until  # QT_QPA_PLATFORM'u ayarlar; önce gelmeli

from server.net.ws_server import WsServer
from server.services.auth import authenticate
from student_app.net.client import ServerClient
from student_app.ui.password_dialog import ChangePasswordDialog
from tests.test_ws_exam_flow import (  # noqa: F401 — fixture'lar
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

STUDENT = "260101001"


def change(ws, old: str, new: str) -> dict:
    send(ws, "change_password", {"old_password": old, "new_password": new}, "cp")
    return recv(ws)


# --- Sunucu ---

def test_change_password_ok(server: WsServer) -> None:
    with open_client(server) as ws:
        login(ws, STUDENT)
        reply = change(ws, STUDENT, "yeni-sifre")
    assert reply["type"] == "change_password_ok" and reply["id"] == "cp"
    assert authenticate(STUDENT, "yeni-sifre") is not None
    assert authenticate(STUDENT, STUDENT) is None


@pytest.mark.parametrize(("old", "new", "message"), [
    ("yanlis", "yeni-sifre", "Mevcut şifre hatalı"),
    (STUDENT, "kisa", "en az 6"),
    (STUDENT, STUDENT, "eskisiyle aynı"),
])
def test_change_password_rejected(server: WsServer, old: str, new: str, message: str) -> None:
    with open_client(server) as ws:
        login(ws, STUDENT)
        reply = change(ws, old, new)
    assert reply["type"] == "error"
    assert reply["payload"]["code"] == "PASSWORD_REJECTED"
    assert message in reply["payload"]["message"]
    assert authenticate(STUDENT, STUDENT) is not None


def test_change_password_rejected_during_exam(server: WsServer, exam_id: int) -> None:
    with open_client(server) as ws:
        login(ws, STUDENT)
        server.start_exam(exam_id)
        recv_type(ws, "exam_start")
        reply = change(ws, STUDENT, "yeni-sifre")
    assert reply["payload"]["code"] == "PASSWORD_REJECTED"
    assert "Sınav sırasında" in reply["payload"]["message"]
    assert authenticate(STUDENT, STUDENT) is not None


def test_change_password_requires_login(server: WsServer) -> None:
    with open_client(server) as ws:
        reply = change(ws, STUDENT, "yeni-sifre")
    assert reply["payload"]["code"] == "NOT_AUTHENTICATED"


# --- İstemci ---

@pytest.fixture
def client() -> Iterator[ServerClient]:
    qapp()
    c = ServerClient()
    yield c
    c.close()


def test_client_change_password_updates_saved_credentials(server: WsServer, client: ServerClient) -> None:
    events: list[tuple] = []
    client.logged_in.connect(lambda user: events.append(("logged_in",)))
    client.password_changed.connect(lambda: events.append(("changed",)))
    client.login("127.0.0.1", server.port, STUDENT, STUDENT)
    qt_wait_until(lambda: ("logged_in",) in events)
    assert client.change_password(STUDENT, "yeni-sifre")
    qt_wait_until(lambda: ("changed",) in events)
    # Otomatik yeniden giriş yeni şifreyle yapılmalı.
    assert client._credentials is not None and client._credentials.password == "yeni-sifre"


def test_client_change_password_failure(server: WsServer, client: ServerClient) -> None:
    failures: list[str] = []
    logged: list[bool] = []
    client.logged_in.connect(lambda user: logged.append(True))
    client.password_change_failed.connect(failures.append)
    client.login("127.0.0.1", server.port, STUDENT, STUDENT)
    qt_wait_until(lambda: bool(logged))
    client.change_password("yanlis", "yeni-sifre")
    qt_wait_until(lambda: bool(failures))
    assert "Mevcut şifre hatalı" in failures[0]
    assert client._credentials is not None and client._credentials.password == STUDENT


def test_client_change_password_needs_connection(client: ServerClient) -> None:
    assert client.change_password("a", "b") is False


# --- Pencere ---

def test_dialog_checks_repeat_and_emits() -> None:
    qapp()
    dialog = ChangePasswordDialog()
    sent: list[tuple[str, str]] = []
    dialog.change_requested.connect(lambda old, new: sent.append((old, new)))
    dialog.old_input.setText("eski")
    dialog.new_input.setText("yeni-sifre")
    dialog.again_input.setText("baska")
    dialog.save_button.click()
    assert sent == [] and "aynı değil" in dialog.error_label.text()
    dialog.again_input.setText("yeni-sifre")
    dialog.save_button.click()
    assert sent == [("eski", "yeni-sifre")]
    assert not dialog.save_button.isEnabled()  # sunucu cevabı bekleniyor
    dialog.show_error("Mevcut şifre hatalı.")
    assert dialog.save_button.isEnabled()
