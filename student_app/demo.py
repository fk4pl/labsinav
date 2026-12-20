"""Sunucusuz deneme modu: python -m student_app.main --demo  (Sahibi: C)

DemoBackend, gerçek ServerClient ile AYNI sinyallere sahip sahte bir sunucudur.
Pencere (main.py) hangisiyle çalıştığını bilmez; böylece --demo'da gördüğün akış
gerçek sınavdaki akışın aynısıdır. Cevaplar sadece bellekte tutulur.
"""

import json
from datetime import timedelta
from functools import partial
from pathlib import Path

from pydantic import BaseModel
from PySide6.QtCore import QObject, QTimer, Signal

from shared.protocol import (
    ExamEnd,
    ExamStart,
    MeasurePoint,
    MeasureResult,
    MsgType,
    RunResult,
    SaveAnswerRequest,
    SaveOk,
    SubmitOk,
    TestResultForStudent,
    UserInfo,
)
from student_app.net.client import ConnectionState
from student_app.net.server_clock import ServerClock

DEMO_EXAM_PATH = Path(__file__).with_name("demo_exam.json")
DEMO_USER = UserInfo(id=0, username="260101001", full_name="Demo Öğrenci", class_name="1. Öğretim A")
FAKE_SAVE_DELAY_MS = 300  # gerçek ağdaki gecikmeyi taklit eder
FAKE_COMPILE_ERROR_MS = 300
FAKE_RUN_MS = 1500
FAKE_MEASURE_MS = 2000


def load_demo_exam(minutes: float, clock: ServerClock) -> ExamStart:
    """demo_exam.json'u okur; bitiş saatini şimdiden 'minutes' dakika sonrası yapar."""
    data = json.loads(DEMO_EXAM_PATH.read_text(encoding="utf-8"))
    now = clock.now()
    data["server_now"] = now.isoformat()
    data["ends_at"] = (now + timedelta(minutes=minutes)).isoformat()
    return ExamStart.model_validate(data)


def fake_run_result(question_id: int) -> RunResult:
    """4 testin 3'ü geçer: 2 örnek, 2 gizli (biri yanlış)."""
    tests = [
        TestResultForStudent(order=1, hidden=False, status="passed", time_ms=2.1,
                             input="5\n", expected_output="15\n", actual_output="15\n"),
        TestResultForStudent(order=2, hidden=False, status="passed", time_ms=2.4,
                             input="10\n", expected_output="55\n", actual_output="55\n"),
        TestResultForStudent(order=3, hidden=True, status="passed"),
        TestResultForStudent(order=4, hidden=True, status="wrong_answer",
                             message="Yanlış çıktı"),
    ]
    return RunResult(question_id=question_id, compiled=True, tests=tests, passed=3, total=4)


def fake_measure_result(question_id: int, quadratic: bool) -> MeasureResult:
    sizes = (1000, 2000, 4000)
    times = (40.0, 160.0, 640.0) if quadratic else (20.0, 40.0, 80.0)
    points = [MeasurePoint(n=n, time_ms=t, memory_kb=800, status="ok") for n, t in zip(sizes, times)]
    return MeasureResult(
        question_id=question_id, compiled=True,
        time_complexity="O(n^2)" if quadratic else "O(n)", space_complexity="O(1)",
        expected_time="O(n)", expected_space="O(1)",
        time_fit=0 if quadratic else 1, space_fit=1, points=points,
    )


class DemoBackend(QObject):
    # ServerClient ile aynı sinyaller (main.py hepsine bağlanır)
    logged_in = Signal(object)
    login_failed = Signal(str)
    exam_started = Signal(object)
    exam_updated = Signal(object)
    exam_ended = Signal(object)
    save_confirmed = Signal(object)
    submit_confirmed = Signal(object)
    error_received = Signal(str, str, str)
    connection_changed = Signal(str)
    connection_error = Signal(str)
    connection_lost = Signal(str)
    session_replaced = Signal()
    run_result_received = Signal(object)
    measure_result_received = Signal(object)
    run_timed_out = Signal(int)
    measure_timed_out = Signal(int)
    code_error_received = Signal(str, int, str, str)
    password_changed = Signal()
    password_change_failed = Signal(str)
    register_failed = Signal(str)

    def __init__(self, minutes: float, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.clock = ServerClock()
        self.clock.update(self.clock.now())  # demo'da sunucu saati = bilgisayar saati
        self.saved: dict[int, SaveAnswerRequest] = {}
        self._minutes = minutes
        self._exam: ExamStart | None = None
        self._end_timer = QTimer(self)
        self._end_timer.setSingleShot(True)
        self._end_timer.timeout.connect(self._on_time_up)

    @property
    def is_connected(self) -> bool:
        return True

    def start(self) -> None:
        """Girişi ve sınav başlangıcını taklit eder."""
        self._exam = load_demo_exam(self._minutes, self.clock)
        self.connection_changed.emit(ConnectionState.CONNECTED)
        self.logged_in.emit(DEMO_USER)
        self.exam_started.emit(self._exam)
        self._end_timer.start(int(self._minutes * 60_000))

    def login(self, host: str, port: int, username: str, password: str) -> None:
        self.logged_in.emit(DEMO_USER)

    def request(self, msg_type: str, payload: BaseModel | None = None) -> str:
        if isinstance(payload, SaveAnswerRequest):
            self.saved[payload.question_id] = payload
            reply = SaveOk(question_id=payload.question_id, saved_at=self.clock.now())
            # context (self) verilir: nesne silinirse zamanlayıcı da iptal olur
            QTimer.singleShot(FAKE_SAVE_DELAY_MS, self, partial(self.save_confirmed.emit, reply))
        elif msg_type == MsgType.SUBMIT:
            self._end_timer.stop()
            reply = SubmitOk(submitted_at=self.clock.now())
            QTimer.singleShot(FAKE_SAVE_DELAY_MS, self, partial(self.submit_confirmed.emit, reply))
        return "demo"

    def register(self, host: str, port: int, form: BaseModel) -> None:
        """Demo'da kayıt saklanmaz; giriş yapılmış gibi davranılır."""
        self.logged_in.emit(DEMO_USER)

    def change_password(self, old_password: str, new_password: str) -> bool:
        """Demo'da şifre saklanmaz; değişmiş gibi davranılır."""
        QTimer.singleShot(FAKE_SAVE_DELAY_MS, self, self.password_changed.emit)
        return True

    def run_code(self, exam_id: int, question_id: int, code: str) -> bool:
        """Sahte derleme: kodda "HATA" varsa derleme hatası, yoksa 1,5 sn sonra "3/4 geçti"."""
        if "HATA" in code:
            result = RunResult(
                question_id=question_id, compiled=False,
                compile_output="main.c:6:5: error: 'HATA' undeclared (first use in this function)",
            )
            delay = FAKE_COMPILE_ERROR_MS
        else:
            result = fake_run_result(question_id)
            delay = FAKE_RUN_MS
        QTimer.singleShot(delay, self, partial(self.run_result_received.emit, result))
        return True

    def measure_code(self, exam_id: int, question_id: int, code: str) -> bool:
        """Sahte ölçüm: kodda iki "for" varsa O(n²) (beklenen O(n)), yoksa O(n)."""
        result = fake_measure_result(question_id, quadratic=code.count("for") >= 2)
        QTimer.singleShot(FAKE_MEASURE_MS, self, partial(self.measure_result_received.emit, result))
        return True

    def cancel_code_requests(self) -> None:
        pass  # demo'da tek sınav var

    def send_focus_lost(self, exam_id: int) -> None:
        pass  # demo'da loglanacak sunucu yok

    def close(self) -> None:
        self._end_timer.stop()

    def logout(self) -> None:
        self.close()

    def _on_time_up(self) -> None:
        assert self._exam is not None
        self.exam_ended.emit(ExamEnd(exam_id=self._exam.exam.id, reason="time_up"))
