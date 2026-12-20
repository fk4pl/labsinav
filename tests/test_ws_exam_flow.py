"""Sınav akışının uçtan uca testleri: gerçek WebSocket sunucusu + sahte saat.

Sahte saat (FakeClock) sayesinde "20 dakika geçti" demek için beklemeyiz; saati ileri alırız.
Sunucunun süre kontrolü (ticker) testlerde 0.05 sn'de bir çalışır.
"""

import json
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select
from websockets.sync.client import ClientConnection, connect

from server.db.models import Answer, EventLog, Exam, SchoolClass, Submission, User
from server.db.session import get_session
from server.net.ws_server import ConnectedStudent, WsServer
from server.services import code_eval, grading
from server.services.auth import hash_password
from shared import config
from shared.protocol import MeasureResult
from tests.code_helpers import (
    BROKEN,
    CORRECT,
    HIDDEN_N,
    LEAKY,
    SLOW,
    CodeExam,
    create_code_exam,
    needs_gcc,
    signal_when_program_runs,
)
from tests.test_ws_server import wait_until

T0 = datetime(2026, 11, 5, 10, 0, tzinfo=timezone.utc)
DURATION = timedelta(minutes=20)


class FakeClock:
    """Elle ilerletilen saat. Sunucu thread'i ve test thread'i birlikte kullanır."""

    def __init__(self, start: datetime) -> None:
        self._now = start
        self._lock = threading.Lock()

    def __call__(self) -> datetime:
        with self._lock:
            return self._now

    def advance(self, delta: timedelta) -> None:
        with self._lock:
            self._now += delta


class RecordingObserver:
    def __init__(self) -> None:
        self.events: list[tuple] = []

    def on_student_connected(self, student: ConnectedStudent) -> None:
        self.events.append(("connected", student.username))

    def on_student_disconnected(self, student: ConnectedStudent) -> None:
        self.events.append(("disconnected", student.username))

    def on_answer_saved(self, student: ConnectedStudent, exam_id: int, answered_count: int) -> None:
        self.events.append(("answer_saved", student.username, exam_id, answered_count))

    def on_submitted(self, username: str, exam_id: int, auto_submitted: bool) -> None:
        self.events.append(("submitted", username, exam_id, auto_submitted))

    def on_exam_finished(self, exam_id: int, reason: str) -> None:
        self.events.append(("exam_finished", exam_id, reason))

    def on_evaluator_missing(self) -> None:
        self.events.append(("evaluator_missing",))


class GradingSpy:
    """grading.grade_submission yerine geçer; hangi submission'lar için çağrıldığını kaydeder."""

    def __init__(self, fail: bool = False) -> None:
        self.calls: list[int] = []
        self.fail = fail

    def __call__(self, submission_id: int) -> None:
        self.calls.append(submission_id)
        if self.fail:
            raise RuntimeError("puanlama patladı")


# ---------------------------------------------------------------------------
# Fixture'lar ve yardımcılar
# ---------------------------------------------------------------------------

@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(T0)


@pytest.fixture
def observer() -> RecordingObserver:
    return RecordingObserver()


@pytest.fixture
def grading_spy(monkeypatch: pytest.MonkeyPatch) -> GradingSpy:
    spy = GradingSpy()
    monkeypatch.setattr(grading, "grade_submission", spy)
    return spy


@pytest.fixture
def server(seeded_db, clock: FakeClock, observer: RecordingObserver, grading_spy) -> Iterator[WsServer]:
    srv = WsServer(observer=observer, host="127.0.0.1", port=0, clock=clock, tick_interval=0.05)
    srv.start()
    yield srv
    srv.stop()


@pytest.fixture
def exam_id(seeded_db) -> int:
    with get_session() as session:
        return session.scalar(select(Exam.id))


def open_client(server: WsServer) -> ClientConnection:
    return connect(f"ws://127.0.0.1:{server.port}")


def send(ws: ClientConnection, msg_type: str, payload: dict, msg_id: str = "r1") -> None:
    ws.send(json.dumps({"type": msg_type, "id": msg_id, "payload": payload}))


def recv(ws: ClientConnection, timeout: float = 5) -> dict:
    return json.loads(ws.recv(timeout=timeout))


def recv_type(ws: ClientConnection, msg_type: str, timeout: float = 5) -> dict:
    """msg_type gelene kadar okur (aradaki başka mesajları atlar)."""
    while True:
        message = recv(ws, timeout)
        if message["type"] == msg_type:
            return message


def login(ws: ClientConnection, username: str) -> dict:
    send(ws, "login", {"username": username, "password": username}, "login")
    reply = recv(ws)
    assert reply["type"] == "login_ok", reply
    return reply


def classic_question_ids(exam_id: int) -> list[int]:
    with get_session() as session:
        exam = session.get(Exam, exam_id)
        return [eq.question_id for eq in exam.exam_questions if eq.question.type == "classic"]


def save(ws: ClientConnection, exam_id: int, question_id: int, text: str, msg_id: str = "s1") -> dict:
    send(ws, "save_answer", {"exam_id": exam_id, "question_id": question_id, "text_answer": text}, msg_id)
    return recv(ws)


def submission_ids(exam_id: int) -> list[int]:
    with get_session() as session:
        return sorted(session.scalars(select(Submission.id).where(Submission.exam_id == exam_id)))


def logged_events(event: str) -> list[EventLog]:
    with get_session() as session:
        return list(session.scalars(select(EventLog).where(EventLog.event == event)))


# ---------------------------------------------------------------------------
# Sınavın başlaması ve sınava giriş
# ---------------------------------------------------------------------------

def test_start_exam_sends_exam_start_only_to_its_class(server: WsServer, exam_id: int) -> None:
    with open_client(server) as ws_a, open_client(server) as ws_b:
        login(ws_a, "260101001")   # 1. Öğretim A
        login(ws_b, "260101016")   # 1. Öğretim B
        ends_at = server.start_exam(exam_id)
        assert ends_at == T0 + DURATION

        message = recv(ws_a)
        assert message["type"] == "exam_start"
        assert message["payload"]["exam"]["id"] == exam_id
        assert len(message["payload"]["exam"]["questions"]) == 10
        assert message["payload"]["ends_at"] == "2026-11-05T10:20:00Z"
        assert "is_correct" not in json.dumps(message)

        # B sınıfındaki öğrenciye hiçbir şey gitmemeli: sıradaki mesajı ping'in cevabı olmalı
        send(ws_b, "ping", {}, "p")
        assert recv(ws_b)["type"] == "pong"
    assert len(logged_events("exam_started")) == 1


def test_student_logging_in_after_start_gets_exam(server: WsServer, exam_id: int) -> None:
    server.start_exam(exam_id)
    with open_client(server) as ws:
        login(ws, "260101002")
        message = recv(ws)
        assert message["type"] == "exam_start"
        assert message["payload"]["saved_answers"] == {}


def test_reconnect_resends_saved_answers(server: WsServer, exam_id: int, clock: FakeClock) -> None:
    server.start_exam(exam_id)
    question_id = classic_question_ids(exam_id)[0]
    with open_client(server) as ws:
        login(ws, "260101001")
        recv_type(ws, "exam_start")
        clock.advance(timedelta(minutes=3))
        reply = save(ws, exam_id, question_id, "strlen")
        assert reply["type"] == "save_ok" and reply["id"] == "s1"
        assert reply["payload"] == {"question_id": question_id, "saved_at": "2026-11-05T10:03:00Z"}
    # Bağlantı koptu, öğrenci geri geliyor
    with open_client(server) as ws:
        login(ws, "260101001")
        message = recv_type(ws, "exam_start")
        assert message["payload"]["saved_answers"][str(question_id)]["text_answer"] == "strlen"


def test_answer_saved_observer(server: WsServer, exam_id: int, observer: RecordingObserver) -> None:
    server.start_exam(exam_id)
    q1, q2 = classic_question_ids(exam_id)[:2]
    with open_client(server) as ws:
        login(ws, "260101001")
        recv_type(ws, "exam_start")
        save(ws, exam_id, q1, "a")
        save(ws, exam_id, q1, "b")   # aynı soru: sayı artmaz
        save(ws, exam_id, q2, "c")
    saved = [e for e in observer.events if e[0] == "answer_saved"]
    assert saved == [
        ("answer_saved", "260101001", exam_id, 1),
        ("answer_saved", "260101001", exam_id, 1),
        ("answer_saved", "260101001", exam_id, 2),
    ]


# ---------------------------------------------------------------------------
# Gönderme ve puanlama çağrısı
# ---------------------------------------------------------------------------

def test_submit_then_second_submit_rejected(
    server: WsServer, exam_id: int, grading_spy: GradingSpy, observer: RecordingObserver
) -> None:
    server.start_exam(exam_id)
    with open_client(server) as ws:
        login(ws, "260101001")
        recv_type(ws, "exam_start")
        send(ws, "submit", {"exam_id": exam_id}, "sub1")
        reply = recv(ws)
        assert reply["type"] == "submit_ok" and reply["id"] == "sub1"

        send(ws, "submit", {"exam_id": exam_id}, "sub2")
        reply = recv(ws)
        assert reply["type"] == "error"
        assert reply["payload"]["code"] == "ALREADY_SUBMITTED"

        reply = save(ws, exam_id, classic_question_ids(exam_id)[0], "geç")
        assert reply["payload"]["code"] == "ALREADY_SUBMITTED"

    assert wait_until(lambda: grading_spy.calls == submission_ids(exam_id))
    assert ("submitted", "260101001", exam_id, False) in observer.events
    assert len(logged_events("submitted")) == 1


def test_time_up_auto_submits_grades_and_sends_exam_end(
    server: WsServer, exam_id: int, clock: FakeClock,
    grading_spy: GradingSpy, observer: RecordingObserver,
) -> None:
    server.start_exam(exam_id)
    with open_client(server) as ws1, open_client(server) as ws2:
        login(ws1, "260101001")
        login(ws2, "260101002")
        recv_type(ws1, "exam_start")
        recv_type(ws2, "exam_start")
        assert save(ws1, exam_id, classic_question_ids(exam_id)[0], "strlen")["type"] == "save_ok"

        clock.advance(DURATION)  # süre doldu
        for ws in (ws1, ws2):
            message = recv_type(ws, "exam_end")
            assert message["payload"] == {"exam_id": exam_id, "reason": "time_up"}

        # Süre dolduktan sonra gelen kayıt reddedilir ve loglanır
        reply = save(ws1, exam_id, classic_question_ids(exam_id)[0], "geç")
        assert reply["payload"]["code"] == "TIME_UP"
        assert len(logged_events("rejected_late")) == 1

    # Her otomatik gönderilen submission için puanlama çağrılır
    assert wait_until(lambda: sorted(grading_spy.calls) == submission_ids(exam_id))
    assert len(grading_spy.calls) == 2
    assert ("exam_finished", exam_id, "time_up") in observer.events
    assert ("submitted", "260101001", exam_id, True) in observer.events
    assert len(logged_events("auto_submitted")) == 2
    with get_session() as session:
        assert session.get(Exam, exam_id).status == "finished"
        assert session.scalar(select(func.count()).select_from(Answer)) == 1  # cevap korundu


def test_stop_exam_auto_submits_and_grades(
    server: WsServer, exam_id: int, grading_spy: GradingSpy, observer: RecordingObserver
) -> None:
    server.start_exam(exam_id)
    with open_client(server) as ws:
        login(ws, "260101001")
        recv_type(ws, "exam_start")
        server.stop_exam(exam_id)
        message = recv_type(ws, "exam_end")
        assert message["payload"]["reason"] == "instructor_stopped"
    assert wait_until(lambda: grading_spy.calls == submission_ids(exam_id))
    assert ("exam_finished", exam_id, "instructor_stopped") in observer.events
    assert len(logged_events("exam_stopped")) == 1


def test_grading_error_does_not_break_submit_or_exam_end(
    server: WsServer, exam_id: int, grading_spy: GradingSpy, clock: FakeClock
) -> None:
    grading_spy.fail = True
    server.start_exam(exam_id)
    with open_client(server) as ws1, open_client(server) as ws2:
        login(ws1, "260101001")
        login(ws2, "260101002")
        recv_type(ws1, "exam_start")
        recv_type(ws2, "exam_start")
        send(ws1, "submit", {"exam_id": exam_id})
        assert recv(ws1)["type"] == "submit_ok"
        clock.advance(DURATION)
        assert recv_type(ws2, "exam_end")["payload"]["reason"] == "time_up"
    assert wait_until(lambda: len(grading_spy.calls) == 2)


def test_extend_sends_exam_update(server: WsServer, exam_id: int, clock: FakeClock) -> None:
    server.start_exam(exam_id)
    with open_client(server) as ws:
        login(ws, "260101001")
        recv_type(ws, "exam_start")
        clock.advance(timedelta(minutes=15))
        new_end = server.extend_exam(exam_id, 10)
        assert new_end == T0 + DURATION + timedelta(minutes=10)
        message = recv_type(ws, "exam_update")
        assert message["payload"] == {
            "exam_id": exam_id, "ends_at": "2026-11-05T10:30:00Z", "server_now": "2026-11-05T10:15:00Z",
        }
        # Eski bitiş saati geçti ama sınav devam ediyor
        clock.advance(timedelta(minutes=6))
        assert save(ws, exam_id, classic_question_ids(exam_id)[0], "x")["type"] == "save_ok"
    assert len(logged_events("exam_extended")) == 1


def test_instructor_errors_are_raised(server: WsServer, exam_id: int) -> None:
    from server.services.exam_session import ExamSessionError

    with pytest.raises(ExamSessionError):
        server.stop_exam(exam_id)  # başlamamış sınav durdurulamaz


# ---------------------------------------------------------------------------
# Loglar
# ---------------------------------------------------------------------------

def test_login_logout_duplicate_and_focus_logs(server: WsServer, exam_id: int) -> None:
    with open_client(server) as ws:
        send(ws, "login", {"username": "260101001", "password": "yanlis"})
        assert recv(ws)["payload"]["code"] == "INVALID_CREDENTIALS"
    with open_client(server) as old, open_client(server) as new:
        login(old, "260101001")
        login(new, "260101001")
        send(new, "focus_lost", {"exam_id": exam_id, "at": "2026-11-05T10:05:00Z"}, "f1")
        # focus_lost'a cevap gelmez; sıradaki mesaj ping'in cevabıdır
        send(new, "ping", {}, "p1")
        assert recv(new)["id"] == "p1"
    assert wait_until(lambda: len(logged_events("disconnected")) == 1)
    assert len(logged_events("login_failed")) == 1
    assert len(logged_events("login")) == 2
    assert len(logged_events("duplicate_session")) == 1
    focus = logged_events("focus_lost")
    assert len(focus) == 1 and focus[0].exam_id == exam_id


# ---------------------------------------------------------------------------
# Eş zamanlılık
# ---------------------------------------------------------------------------

def _add_students(count: int) -> list[str]:
    """A sınıfına ek öğrenci ekler (seed'de A sınıfında 15 öğrenci var)."""
    usernames = [f"26019{i:04d}" for i in range(count)]
    with get_session() as session:
        class_a = session.scalar(select(SchoolClass).where(SchoolClass.name == "1. Öğretim A"))
        for name in usernames:
            session.add(User(
                username=name, full_name=f"Öğrenci {name}", password_hash=hash_password(name),
                role="student", class_id=class_a.id,
            ))
    return usernames


def test_forty_students_save_at_the_same_time(server: WsServer, exam_id: int) -> None:
    usernames = _add_students(40)
    question_ids = classic_question_ids(exam_id)
    server.start_exam(exam_id)
    barrier = threading.Barrier(len(usernames))
    errors: list[str] = []

    def student(username: str) -> None:
        try:
            with open_client(server) as ws:
                login(ws, username)
                recv_type(ws, "exam_start")
                barrier.wait(timeout=10)  # herkes aynı anda kaydetmeye başlasın
                for n, qid in enumerate(question_ids):
                    reply = save(ws, exam_id, qid, f"cevap {n}", f"s{n}")
                    if reply["type"] != "save_ok":
                        errors.append(f"{username}: {reply}")
        except Exception as exc:  # thread içindeki hatayı teste taşı
            errors.append(f"{username}: {exc!r}")

    threads = [threading.Thread(target=student, args=(u,)) for u in usernames]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == []
    with get_session() as session:
        assert session.scalar(select(func.count()).select_from(Answer)) == 40 * len(question_ids)


# ---------------------------------------------------------------------------
# Kod çalıştırma ve karmaşıklık ölçümü
# ---------------------------------------------------------------------------

@pytest.fixture
def code_exam(server: WsServer) -> CodeExam:
    exam = create_code_exam(start=False)
    server.start_exam(exam.exam_id)
    return exam


class BlockedMeasure:
    """measure_for_student yerine geçer: kapı açılana kadar bekler (çok yavaş ölçüm taklidi)."""

    def __init__(self) -> None:
        self.gate = threading.Event()
        self.calls = 0

    def __call__(self, spec, code: str) -> MeasureResult:
        self.calls += 1
        self.gate.wait(timeout=20)
        return MeasureResult(question_id=spec.question_id, compiled=True, time_complexity="O(1)")


@pytest.fixture
def blocked_measure(server: WsServer, monkeypatch: pytest.MonkeyPatch) -> Iterator[BlockedMeasure]:
    fake = BlockedMeasure()
    monkeypatch.setattr(code_eval, "measure_for_student", fake)
    yield fake
    fake.gate.set()   # sunucu kapanırken beklemesin


def enter(ws: ClientConnection, username: str = "260101001") -> None:
    login(ws, username)
    recv_type(ws, "exam_start")


def send_code(ws: ClientConnection, msg_type: str, exam: CodeExam, code: str, msg_id: str = "c1") -> None:
    send(ws, msg_type, {"exam_id": exam.exam_id, "question_id": exam.code_id, "code": code}, msg_id)


@needs_gcc
def test_run_code_correct_busy_and_compile_error(
    server: WsServer, code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    with open_client(server) as ws:
        enter(ws)
        send_code(ws, "run_code", code_exam, CORRECT, "c1")
        send_code(ws, "run_code", code_exam, CORRECT, "c2")   # art arda ikinci istek
        replies = {m["id"]: m for m in (recv(ws, 20), recv(ws, 20))}
        assert replies["c2"]["payload"]["code"] == "RUN_BUSY"
        assert replies["c1"]["type"] == "run_result"
        payload = replies["c1"]["payload"]
        assert payload["compiled"] and payload["passed"] == payload["total"] == 4

        monkeypatch.setattr(config, "RUN_COOLDOWN_SEC", 60)
        send_code(ws, "run_code", code_exam, CORRECT)         # iş bitti ama bekleme süresi dolmadı
        assert recv(ws)["payload"]["code"] == "RUN_BUSY"
        monkeypatch.setattr(config, "RUN_COOLDOWN_SEC", 0)
        send_code(ws, "run_code", code_exam, BROKEN)
        broken = recv(ws, 20)
        assert broken["type"] == "run_result" and broken["payload"]["compiled"] is False
        assert "error" in broken["payload"]["compile_output"]
    with get_session() as session:
        assert session.scalar(select(func.count()).select_from(Answer)) == 0   # run_code kaydetmez


@needs_gcc
def test_run_code_never_leaks_hidden_tests(server: WsServer, code_exam: CodeExam) -> None:
    with open_client(server) as ws:
        login(ws, "260101001")
        start_raw = ws.recv(timeout=5)
        send_code(ws, "run_code", code_exam, LEAKY)
        raw = ws.recv(timeout=20)
    assert str(HIDDEN_N) not in start_raw and str(HIDDEN_N) not in raw and str(2 * HIDDEN_N) not in raw
    hidden = [t for t in json.loads(raw)["payload"]["tests"] if t["hidden"]]
    assert len(hidden) == 2
    for test in hidden:
        assert test["message"] == "Çalışma hatası" and test["time_ms"] is None


def test_code_requests_rejected_for_wrong_question_and_after_submit(
    server: WsServer, code_exam: CodeExam
) -> None:
    with open_client(server) as ws:
        enter(ws)
        for msg_type in ("run_code", "measure_code"):
            wrong = {"exam_id": code_exam.exam_id, "question_id": code_exam.mcq_id, "code": CORRECT}
            send(ws, msg_type, wrong)
            assert recv(ws)["payload"]["code"] == "BAD_REQUEST"
        send(ws, "submit", {"exam_id": code_exam.exam_id})
        assert recv(ws)["type"] == "submit_ok"
        for msg_type in ("run_code", "measure_code"):
            send_code(ws, msg_type, code_exam, CORRECT)
            assert recv(ws)["payload"]["code"] == "ALREADY_SUBMITTED"


def test_code_requests_rejected_for_other_class_and_after_time_up(
    server: WsServer, code_exam: CodeExam, clock: FakeClock
) -> None:
    with open_client(server) as ws_a, open_client(server) as ws_b:
        enter(ws_a)
        login(ws_b, "260101016")   # B sınıfı: sınav onun değil
        send_code(ws_b, "run_code", code_exam, CORRECT)
        assert recv(ws_b)["payload"]["code"] == "EXAM_NOT_ACTIVE"
        clock.advance(DURATION)
        recv_type(ws_a, "exam_end")
        send_code(ws_a, "run_code", code_exam, CORRECT)
        assert recv(ws_a)["payload"]["code"] == "TIME_UP"


def test_code_requests_without_gcc(
    server: WsServer, code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("evaluator.compiler.find_gcc", lambda: None)
    with open_client(server) as ws:
        enter(ws)
        for msg_type in ("run_code", "measure_code"):
            send_code(ws, msg_type, code_exam, CORRECT)
            assert recv(ws)["payload"]["code"] == "COMPILER_MISSING"


def test_unexpected_error_is_internal_and_frees_the_slot(
    server: WsServer, code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    def explode(spec, code):
        raise RuntimeError("bozuldu")

    monkeypatch.setattr(code_eval, "run_for_student", explode)
    monkeypatch.setattr(config, "RUN_COOLDOWN_SEC", 0)
    with open_client(server) as ws:
        enter(ws)
        for _ in range(2):
            send_code(ws, "run_code", code_exam, CORRECT)
            reply = recv(ws)
            assert reply["payload"]["code"] == "INTERNAL" and "bozuldu" not in json.dumps(reply)


@needs_gcc
def test_measure_code_result_then_cooldown(server: WsServer, code_exam: CodeExam) -> None:
    with open_client(server) as ws:
        enter(ws)
        send_code(ws, "measure_code", code_exam, CORRECT, "m1")
        reply = recv(ws, 30)
        assert reply["type"] == "measure_result" and reply["id"] == "m1"
        payload = reply["payload"]
        assert payload["compiled"] and payload["expected_time"] == "O(1)" and payload["points"]
        for label in ("time_complexity", "space_complexity"):
            assert payload[label] is not None or payload["note"]
        send_code(ws, "measure_code", code_exam, CORRECT)
        assert recv(ws)["payload"]["code"] == "RUN_BUSY"


def test_measure_code_disabled(
    server: WsServer, code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(config, "STUDENT_MEASURE_ENABLED", False)
    with open_client(server) as ws:
        enter(ws)
        send_code(ws, "measure_code", code_exam, CORRECT)
        assert recv(ws)["payload"]["code"] == "MEASURE_DISABLED"


def test_measure_queue_does_not_block_saving(
    server: WsServer, code_exam: CodeExam, blocked_measure: BlockedMeasure
) -> None:
    """10 öğrencinin ölçümü sırada beklerken cevap kayıtları (ölçümü bekleyenlerinki de) hızlı kalır.

    Sunucunun varsayılan thread havuzu 4'e indirilir: ölçümler (yanlışlıkla) o havuza verilseydi
    havuz dolar ve save_answer cevap alamazdı.
    """
    server._loop.call_soon_threadsafe(server._loop.set_default_executor, ThreadPoolExecutor(4))
    save = {"exam_id": code_exam.exam_id, "question_id": code_exam.code_id, "code": CORRECT}
    with ExitStack() as connections:   # test bitince 10 bağlantıyı da kapatır
        clients = [connections.enter_context(open_client(server)) for _ in range(10)]
        for i, ws in enumerate(clients):
            enter(ws, str(260101001 + i))
            send_code(ws, "measure_code", code_exam, CORRECT, f"m{i}")
        assert wait_until(lambda: blocked_measure.calls == 1)
        for ws in clients:
            started = time.monotonic()
            send(ws, "save_answer", save, "save")
            reply = recv(ws)
            assert reply["type"] == "save_ok" and reply["id"] == "save"
            assert time.monotonic() - started < 1
        assert blocked_measure.calls == 1  # ölçümler tek tek yapılıyor
        blocked_measure.gate.set()
        for i, ws in enumerate(clients):
            reply = recv(ws)
            assert reply["type"] == "measure_result" and reply["id"] == f"m{i}"


def test_queued_measurement_is_skipped_after_submit(
    server: WsServer, code_exam: CodeExam, blocked_measure: BlockedMeasure
) -> None:
    with open_client(server) as ws1, open_client(server) as ws2:
        enter(ws1, "260101001")
        enter(ws2, "260101002")
        send_code(ws1, "measure_code", code_exam, CORRECT)
        assert wait_until(lambda: blocked_measure.calls == 1)
        send_code(ws2, "measure_code", code_exam, CORRECT, "m2")
        send(ws2, "submit", {"exam_id": code_exam.exam_id}, "sub")
        assert recv(ws2)["type"] == "submit_ok"
        blocked_measure.gate.set()
        reply = recv(ws2)
        assert reply["id"] == "m2" and reply["payload"]["code"] == "ALREADY_SUBMITTED"
    assert blocked_measure.calls == 1


@needs_gcc
def test_server_stops_quickly_while_measuring(
    server: WsServer, code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    program_started = signal_when_program_runs(monkeypatch)
    with open_client(server) as ws:
        enter(ws)
        send_code(ws, "measure_code", code_exam, SLOW)   # kesilmezse ~8 sn sürer
        assert program_started.wait(timeout=15)
        started = time.monotonic()
        server.stop()
        assert time.monotonic() - started < 4
        assert not server._thread.is_alive()


@pytest.mark.parametrize("has_gcc", [True, False])
def test_observer_is_told_when_gcc_is_missing(
    seeded_db, monkeypatch: pytest.MonkeyPatch, has_gcc: bool
) -> None:
    monkeypatch.setattr(code_eval, "compiler_available", lambda: has_gcc)
    observer = RecordingObserver()
    srv = WsServer(observer=observer, host="127.0.0.1", port=0)
    srv.start()
    try:
        assert (("evaluator_missing",) in observer.events) is not has_gcc   # start() dönünce belli
    finally:
        srv.stop()


def test_replaced_connection_cannot_act(server: WsServer, exam_id: int) -> None:
    """Öğrenci ikinci yerden girince, kapanmakta olan eski bağlantının istekleri işlenmez."""
    import asyncio

    from server.net.ws_server import ClientState, ConnectedStudent

    class OldSocket:
        sent: list[str] = []

        async def send(self, text: str) -> None:
            self.sent.append(text)

    student = ConnectedStudent(user_id=1, username="260101001", full_name="A", class_id=1,
                               class_name="A", ip="x", connected_at=T0)
    old = ClientState(websocket=OldSocket(), ip="x")
    old.student = student
    server._sessions[student.user_id] = ClientState(websocket=OldSocket(), ip="y")   # yeni oturum
    try:
        raw = json.dumps({"type": "submit", "id": "1", "payload": {"exam_id": exam_id}})
        asyncio.run(server._dispatch(old, raw))
    finally:
        del server._sessions[student.user_id]
    assert OldSocket.sent == []
