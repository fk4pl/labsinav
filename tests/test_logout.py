"""Güvenli çıkış: bekleme / gönderildi ekranındaki "Çıkış yap" (gerçek sunucuyla)."""

import time
from collections.abc import Iterator
from datetime import datetime, timezone

import pytest

from tests.qt_utils import qapp, qt_wait_until  # önce gelmeli (offscreen)

from server.net.ws_server import WsServer  # noqa: E402
from student_app.main import StudentWindow  # noqa: E402
from student_app.net import client as client_module  # noqa: E402
from student_app.net.client import ConnectionState, ServerClient  # noqa: E402
from student_app.ui.finished import FinishedPage  # noqa: E402
from tests.test_ws_exam_flow import (  # noqa: E402,F401 — fixture'lar
    RecordingObserver,
    clock,
    exam_id,
    grading_spy,
    observer,
    server,
)

STUDENT = "260101001"


@pytest.fixture(autouse=True)
def fast_reconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module, "RECONNECT_DELAYS_SEC", [0.1])
    monkeypatch.setattr(client_module.random, "uniform", lambda a, b: 0)


@pytest.fixture
def window(server: WsServer) -> Iterator[StudentWindow]:
    qapp()
    win = StudentWindow(ServerClient(), kiosk=True)
    states: list[str] = []
    win.backend.connection_changed.connect(states.append)
    win.states = states  # type: ignore[attr-defined]
    win.login_page.password_input.setText(STUDENT)
    win._on_login_requested("127.0.0.1", server.port, STUDENT, STUDENT)
    qt_wait_until(lambda: win.pages.currentWidget() is win.waiting_page)
    yield win
    win.backend.close()


def test_logout_returns_to_login_and_closes_connection(
    window: StudentWindow, server: WsServer, observer: RecordingObserver,
) -> None:
    assert window.waiting_page.logout_button.isVisibleTo(window.waiting_page)
    window.waiting_page.logout_button.click()

    assert window.pages.currentWidget() is window.login_page
    assert window.login_page.password_input.text() == ""
    qt_wait_until(lambda: ("disconnected", STUDENT) in observer.events)
    # Yeniden bağlanma denenmez: bir süre bekleyince de bağlı öğrenci yok.
    deadline = time.monotonic() + 0.5
    while time.monotonic() < deadline:
        qapp().processEvents()
    assert server.connected_students() == []
    assert ConnectionState.RECONNECTING not in window.states  # type: ignore[attr-defined]
    assert window.backend._credentials is None


def test_can_login_again_after_logout(window: StudentWindow, server: WsServer) -> None:
    window.waiting_page.logout_button.click()
    window._on_login_requested("127.0.0.1", server.port, STUDENT, STUDENT)
    qt_wait_until(lambda: window.pages.currentWidget() is window.waiting_page)


def test_logout_ignored_during_exam(window: StudentWindow, server: WsServer, exam_id: int) -> None:
    server.start_exam(exam_id)
    qt_wait_until(lambda: window.pages.currentWidget() is window.exam_view)
    window._logout()  # sınav ekranında düğme yok; doğrudan çağrılsa da bir şey olmaz
    assert window.pages.currentWidget() is window.exam_view
    assert window.backend.is_connected


def test_finished_page_shows_logout_only_when_confirmed() -> None:
    qapp()
    page = FinishedPage()
    page.show_result(datetime.now(timezone.utc), "Cevapların kaydedildi.")
    assert page.logout_button.isVisibleTo(page)
    page.show_warning("Teslimi kontrol et", "Eğitmenine haber ver.")
    assert not page.logout_button.isVisibleTo(page)
