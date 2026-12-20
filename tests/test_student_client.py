"""ServerClient'ın gerçek WebSocket sunucusuyla testleri (Qt ekransız çalışır)."""

from collections.abc import Iterator

import pytest

from tests.qt_utils import qapp, qt_wait_until  # QT_QPA_PLATFORM'u ayarlar; önce gelmeli

from server.net.ws_server import WsServer
from shared.protocol import ErrorCode, MsgType, SaveAnswerRequest, SubmitRequest
from student_app.net import client as client_module
from student_app.net.client import ConnectionState, ServerClient
from tests.test_ws_exam_flow import (  # noqa: F401 — fixture'lar
    FakeClock,
    classic_question_ids,
    clock,
    exam_id,
    grading_spy,
    observer,
    server,
)


class Recorder:
    """İstemcinin yaydığı tüm sinyalleri sırayla kaydeder."""

    def __init__(self, client: ServerClient) -> None:
        self.events: list[tuple] = []
        for name in ("logged_in", "login_failed", "exam_started", "exam_updated", "exam_ended",
                     "save_confirmed", "submit_confirmed", "connection_changed",
                     "connection_error", "connection_lost"):
            getattr(client, name).connect(lambda *args, n=name: self.events.append((n, *args)))
        client.error_received.connect(lambda *args: self.events.append(("error_received", *args)))
        client.session_replaced.connect(lambda: self.events.append(("session_replaced",)))

    def names(self) -> list[str]:
        return [e[0] for e in self.events]

    def last(self, name: str) -> tuple:
        return [e for e in self.events if e[0] == name][-1]


@pytest.fixture
def make_client() -> Iterator:
    qapp()
    clients: list[ServerClient] = []

    def factory() -> tuple[ServerClient, Recorder]:
        c = ServerClient()
        clients.append(c)
        return c, Recorder(c)

    yield factory
    for c in clients:
        c.close()


@pytest.fixture(autouse=True)
def fast_reconnect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client_module, "RECONNECT_DELAYS_SEC", [0.1])
    monkeypatch.setattr(client_module.random, "uniform", lambda a, b: 0)


def test_login_exam_start_and_save(server: WsServer, exam_id: int, make_client) -> None:
    client, rec = make_client()
    client.login("127.0.0.1", server.port, "260101001", "260101001")
    qt_wait_until(lambda: "logged_in" in rec.names())
    assert rec.last("logged_in")[1].username == "260101001"
    assert rec.last("connection_changed")[1] == ConnectionState.CONNECTED

    server.start_exam(exam_id)
    qt_wait_until(lambda: "exam_started" in rec.names())
    start = rec.last("exam_started")[1]
    assert start.exam.id == exam_id
    assert client.clock.now() == start.server_now or client.clock.now() > start.server_now

    question_id = classic_question_ids(exam_id)[0]
    client.request(MsgType.SAVE_ANSWER, SaveAnswerRequest(
        exam_id=exam_id, question_id=question_id, text_answer="cevap"))
    qt_wait_until(lambda: "save_confirmed" in rec.names())
    assert rec.last("save_confirmed")[1].question_id == question_id


def test_wrong_password_emits_login_failed(server: WsServer, make_client) -> None:
    client, rec = make_client()
    client.login("127.0.0.1", server.port, "260101001", "yanlis")
    qt_wait_until(lambda: "login_failed" in rec.names())
    assert "hatalı" in rec.last("login_failed")[1]


def test_unreachable_server_emits_connection_error(make_client) -> None:
    client, rec = make_client()
    client.login("127.0.0.1", 1, "260101001", "260101001")  # 1. portta kimse dinlemiyor
    qt_wait_until(lambda: "connection_error" in rec.names(), timeout=8)


def test_error_reply_carries_request_type(server: WsServer, exam_id: int, make_client) -> None:
    client, rec = make_client()
    client.login("127.0.0.1", server.port, "260101001", "260101001")
    server.start_exam(exam_id)
    qt_wait_until(lambda: "exam_started" in rec.names())
    client.request(MsgType.SUBMIT, SubmitRequest(exam_id=exam_id))
    qt_wait_until(lambda: "submit_confirmed" in rec.names())
    client.request(MsgType.SUBMIT, SubmitRequest(exam_id=exam_id))
    qt_wait_until(lambda: "error_received" in rec.names())
    _, code, _message, request_type = rec.last("error_received")
    assert code == ErrorCode.ALREADY_SUBMITTED and request_type == MsgType.SUBMIT


def test_reconnects_and_logs_in_again_after_server_restart(
    seeded_db, clock: FakeClock, exam_id: int, make_client, grading_spy  # noqa: F811
) -> None:
    first = WsServer(host="127.0.0.1", port=0, clock=clock, tick_interval=0.05)
    first.start()
    port = first.port
    client, rec = make_client()
    client.login("127.0.0.1", port, "260101001", "260101001")
    first.start_exam(exam_id)
    qt_wait_until(lambda: "exam_started" in rec.names())

    first.stop()  # eğitmen uygulaması kapandı
    qt_wait_until(lambda: ("connection_changed", ConnectionState.RECONNECTING) in rec.events)

    second = WsServer(host="127.0.0.1", port=port, clock=clock, tick_interval=0.05)
    second.start()  # tekrar açıldı
    try:
        qt_wait_until(lambda: rec.names().count("exam_started") == 2, timeout=10)
        assert rec.names().count("logged_in") == 2
        assert rec.last("connection_changed")[1] == ConnectionState.CONNECTED
    finally:
        second.stop()


def test_second_login_elsewhere_replaces_first_session(server: WsServer, make_client) -> None:
    first, rec1 = make_client()
    first.login("127.0.0.1", server.port, "260101001", "260101001")
    qt_wait_until(lambda: "logged_in" in rec1.names())
    second, rec2 = make_client()
    second.login("127.0.0.1", server.port, "260101001", "260101001")
    # İki ayrı bağlantıya giden mesajların varış sırası garanti değil (Windows'ta eskinin
    # kapanması yeninin login_ok'undan önce gelebiliyor); ikisini de bekle.
    qt_wait_until(lambda: "session_replaced" in rec1.names() and "logged_in" in rec2.names())
    qt_wait_until(lambda: True, timeout=0.5)
    assert ("connection_changed", ConnectionState.RECONNECTING) not in rec1.events  # yarışmaz


# ----------------------------------------------------------------------
# run_code / measure_code (sahte soket: gönderilen mesajları yakalar, cevapları elle besleriz)
# ----------------------------------------------------------------------

import json  # noqa: E402

from shared import config  # noqa: E402
from shared.protocol import ErrorPayload, MeasureResult, RunResult, encode  # noqa: E402


class _CodeHarness:
    def __init__(self) -> None:
        qapp()
        self.client = ServerClient()
        self.client._socket_open = True
        self.sent: list[dict] = []
        self.client._socket.sendTextMessage = lambda text: self.sent.append(json.loads(text))
        self.events: list[tuple] = []
        c = self.client
        c.run_result_received.connect(lambda r: self.events.append(("run_result", r)))
        c.measure_result_received.connect(lambda r: self.events.append(("measure_result", r)))
        c.run_timed_out.connect(lambda q: self.events.append(("run_timed_out", q)))
        c.measure_timed_out.connect(lambda q: self.events.append(("measure_timed_out", q)))
        c.error_received.connect(lambda *a: self.events.append(("error", *a)))
        c.code_error_received.connect(lambda *a: self.events.append(("code_error", *a)))

    def reply(self, msg_type: str, payload, msg_id: str) -> None:
        self.client._on_text_message(encode(msg_type, payload, msg_id))


@pytest.fixture
def harness() -> Iterator[_CodeHarness]:
    h = _CodeHarness()
    yield h
    h.client._socket_open = False
    h.client._clear_pending()


def test_run_code_sends_envelope_and_emits_result(harness: _CodeHarness) -> None:
    assert harness.client.run_code(3, 7, "int main(){}") is True
    msg = harness.sent[0]
    assert msg["type"] == MsgType.RUN_CODE and msg["id"]
    assert msg["payload"] == {"exam_id": 3, "question_id": 7, "code": "int main(){}"}
    harness.reply(MsgType.RUN_RESULT, RunResult(question_id=7, compiled=True, passed=1, total=2), msg["id"])
    assert harness.events[0][0] == "run_result" and harness.events[0][1].passed == 1
    assert harness.client._code_timers == {}  # sayaç temizlendi


def test_measure_code_sends_envelope_and_emits_result(harness: _CodeHarness) -> None:
    assert harness.client.measure_code(3, 7, "x") is True
    msg = harness.sent[0]
    assert msg["type"] == MsgType.MEASURE_CODE
    assert msg["payload"] == {"exam_id": 3, "question_id": 7, "code": "x"}
    harness.reply(MsgType.MEASURE_RESULT, MeasureResult(question_id=7, compiled=True), msg["id"])
    assert harness.events[0][0] == "measure_result"


def test_code_requests_need_connection(harness: _CodeHarness) -> None:
    harness.client._socket_open = False
    assert harness.client.run_code(1, 1, "x") is False
    assert harness.client.measure_code(1, 1, "x") is False
    assert harness.sent == []


def test_code_errors_carry_their_question(harness: _CodeHarness) -> None:
    harness.client.run_code(1, 7, "x")
    harness.client.measure_code(1, 8, "x")
    run_id, measure_id = harness.sent[0]["id"], harness.sent[1]["id"]
    harness.reply(MsgType.ERROR, ErrorPayload(code="RUN_BUSY", message="meşgul"), run_id)
    harness.reply(MsgType.ERROR, ErrorPayload(code="MEASURE_DISABLED", message="kapalı"), measure_id)
    assert harness.events == [
        ("code_error", MsgType.RUN_CODE, 7, "RUN_BUSY", "meşgul"),
        ("code_error", MsgType.MEASURE_CODE, 8, "MEASURE_DISABLED", "kapalı"),
    ]
    assert harness.client._code_timers == {}


def test_late_error_of_finished_exam_is_not_a_code_error(harness: _CodeHarness) -> None:
    harness.client.measure_code(1, 7, "x")
    harness.client.cancel_code_requests()   # sınav bitti
    harness.reply(MsgType.ERROR, ErrorPayload(code="TIME_UP", message="süre"), harness.sent[0]["id"])
    assert harness.events == [("error", "TIME_UP", "süre", "")]   # isteğin tipi yok: ekran kapanmaz
    assert harness.client._code_timers == {}


@pytest.mark.parametrize("kind", ["run", "measure"])
def test_timeout_signal_and_late_reply_ignored(harness: _CodeHarness, monkeypatch, kind: str) -> None:
    monkeypatch.setattr(config, f"{kind.upper()}_CLIENT_TIMEOUT_SEC", 0.05)
    getattr(harness.client, f"{kind}_code")(1, 7, "x")
    msg = harness.sent[0]
    qt_wait_until(lambda: bool(harness.events))
    assert harness.events == [(f"{kind}_timed_out", 7)]
    assert msg["id"] not in harness.client._pending  # bekleyenlerden silindi
    # Geç gelen cevap ekranda eski sonuç belirtmemeli
    if kind == "run":
        harness.reply(MsgType.RUN_RESULT, RunResult(question_id=7, compiled=True), msg["id"])
    else:
        harness.reply(MsgType.MEASURE_RESULT, MeasureResult(question_id=7, compiled=True), msg["id"])
    assert harness.events == [(f"{kind}_timed_out", 7)]


def test_disconnect_cancels_code_timers(harness: _CodeHarness) -> None:
    harness.client.run_code(1, 7, "x")
    harness.client._socket_open = True
    harness.client._on_disconnected()
    assert harness.client._code_timers == {}
    assert harness.events == []  # zaman aşımı sinyali de gelmez
