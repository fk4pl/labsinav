"""Bitmiş sınavı yeniden açma: exam_session.reopen_exam, sunucu, öğrenci uygulaması ve Sınavlar sekmesi.

Küçük sınav (result_helpers): T0'da başlar, 30 dk. Öğrenciler:
  260101001: cevap verdi, göndermedi  → eğitmen bitirince otomatik gönderilir → yeniden açılır
  260101002: kendisi gönderdi         → gönderilmiş kalır
  260101003: sınava hiç girmedi       → yeniden açılan sınava alınmaz
"""

from datetime import timedelta

import pytest
from sqlalchemy import select

from tests.qt_utils import qapp  # önce gelmeli (offscreen)

from server.db.models import Answer, EventLog, Exam, Submission  # noqa: E402
from server.db.session import get_session  # noqa: E402
from server.net.ws_server import WsServer  # noqa: E402
from server.services import exam_admin, exam_session, grading  # noqa: E402
from server.services.exam_session import ExamSessionError  # noqa: E402
from shared.protocol import ErrorCode, ExamEnd  # noqa: E402
from tests.result_helpers import (  # noqa: E402
    IP,
    T0,
    SmallExam,
    answer_id,
    create_small_exam,
    student_id,
    take_exam,
)
from tests.test_ws_exam_flow import (  # noqa: E402,F401 — fixture'lar
    FakeClock,
    grading_spy,
    observer,
    open_client,
    recv,
    recv_type,
    send,
)

STOP_AT = T0 + timedelta(minutes=10)
REOPEN_AT = T0 + timedelta(minutes=20)
MANUAL_POINTS = 3.0


@pytest.fixture
def stopped(seeded_db) -> dict:
    """Eğitmen sınavı süresi dolmadan "Bitir" ile bitirdi; kâğıtlar puanlandı, biri elle puanlandı."""
    small = create_small_exam()
    auto_id = take_exam(small, "260101001", option_id=small.right_option, text="Yanlış şehir", submit=False)
    own_id = take_exam(small, "260101002", option_id=small.right_option, text="İstanbul")
    finished = exam_session.stop_exam(small.exam_id, STOP_AT)
    assert [item.submission_id for item in finished.auto_submitted] == [auto_id]
    for submission_id in (auto_id, own_id):
        grading.grade_submission(submission_id)
    grading.set_manual_points(answer_id(auto_id, small.classic_id), MANUAL_POINTS)  # eğitmen elle puan verdi
    return {"small": small, "auto": auto_id, "own": own_id}


def submission(submission_id: int) -> Submission:
    with get_session() as session:
        return session.get(Submission, submission_id)


def answers(submission_id: int) -> dict[int, Answer]:
    with get_session() as session:
        return {a.question_id: a for a in session.scalars(
            select(Answer).where(Answer.submission_id == submission_id))}


# --- Servis ---

def test_instructor_stop_marks_unsent_papers_auto_submitted(stopped: dict) -> None:
    """Yeniden açmanın asıl kullanımı: elle "Bitir" de auto_submitted=True yapar; kendi gönderen False."""
    assert submission(stopped["auto"]).auto_submitted is True
    assert submission(stopped["own"]).auto_submitted is False


def test_reopen_opens_only_auto_submitted_papers(stopped: dict) -> None:
    small: SmallExam = stopped["small"]
    reopened = exam_session.reopen_exam(small.exam_id, 15, REOPEN_AT)
    assert reopened.reopened_count == 1 and reopened.ends_at == REOPEN_AT + timedelta(minutes=15)

    auto = submission(stopped["auto"])
    assert (auto.status, auto.submitted_at, auto.auto_submitted, auto.total_score) == (
        "in_progress", None, False, None)
    own = submission(stopped["own"])
    assert own.status == "submitted" and own.total_score is not None

    saved = answers(stopped["auto"])
    assert saved[small.mcq_id].selected_option_id == small.right_option  # cevaplar korunur
    assert saved[small.classic_id].is_manual and saved[small.classic_id].points_awarded == MANUAL_POINTS
    with get_session() as session:
        exam = session.get(Exam, small.exam_id)
        assert exam.status == "running" and exam.reopened_at == REOPEN_AT


def test_reopened_student_can_continue_and_others_cannot(stopped: dict) -> None:
    small: SmallExam = stopped["small"]
    exam_session.reopen_exam(small.exam_id, 15, REOPEN_AT)
    now = REOPEN_AT + timedelta(minutes=1)
    auto_student, own_student, absent = (student_id(n) for n in ("260101001", "260101002", "260101003"))

    assert exam_session.find_active_exam_for_student(auto_student, now) == small.exam_id
    start = exam_session.join_exam(small.exam_id, auto_student, IP, now)
    assert start.ends_at == REOPEN_AT + timedelta(minutes=15)
    assert start.saved_answers[small.mcq_id].selected_option_id == small.right_option

    assert exam_session.find_active_exam_for_student(own_student, now) is None
    with pytest.raises(ExamSessionError) as exc:
        exam_session.join_exam(small.exam_id, own_student, IP, now)
    assert exc.value.code == ErrorCode.ALREADY_SUBMITTED

    assert exam_session.find_active_exam_for_student(absent, now) is None  # hiç girmemiş
    with pytest.raises(ExamSessionError) as exc:
        exam_session.join_exam(small.exam_id, absent, IP, now)
    assert exc.value.code == ErrorCode.EXAM_NOT_ACTIVE
    with pytest.raises(ExamSessionError):
        exam_session.save_answer(absent, _mcq(small), IP, now)  # yeni kâğıt açılmaz
    with get_session() as session:
        assert session.scalar(select(Submission).where(Submission.student_id == absent)) is None


def _mcq(small: SmallExam):
    from shared.protocol import SaveAnswerRequest

    return SaveAnswerRequest(exam_id=small.exam_id, question_id=small.mcq_id, selected_option_id=small.wrong_option)


def test_reopened_exam_finishes_again_and_keeps_manual_points(stopped: dict) -> None:
    small: SmallExam = stopped["small"]
    exam_session.reopen_exam(small.exam_id, 5, REOPEN_AT)
    sid = student_id("260101001")
    exam_session.save_answer(sid, _mcq(small), IP, REOPEN_AT + timedelta(minutes=1))  # cevabını değiştirdi

    finished = exam_session.finish_expired_exams(REOPEN_AT + timedelta(minutes=5))
    assert [(f.reason, [a.submission_id for a in f.auto_submitted]) for f in finished] == [
        ("time_up", [stopped["auto"]])]
    grading.grade_submission(stopped["auto"])
    paper = submission(stopped["auto"])
    assert paper.status == "submitted" and paper.auto_submitted
    assert paper.total_score == MANUAL_POINTS  # mcq artık yanlış (0) + elle verilen klasik puan


def test_reopen_after_time_up(seeded_db) -> None:
    small = create_small_exam()
    auto_id = take_exam(small, "260101001", option_id=small.right_option, submit=False)
    ends_at = T0 + timedelta(minutes=30)
    exam_session.finish_expired_exams(ends_at)
    reopened = exam_session.reopen_exam(small.exam_id, 10, ends_at + timedelta(minutes=59))
    assert reopened.reopened_count == 1 and submission(auto_id).status == "in_progress"


@pytest.mark.parametrize("minutes", [0, 61])
def test_reopen_minutes_limits(stopped: dict, minutes: int) -> None:
    with pytest.raises(ExamSessionError, match="1 ile 60"):
        exam_session.reopen_exam(stopped["small"].exam_id, minutes, REOPEN_AT)


def test_reopen_only_within_60_minutes(stopped: dict) -> None:
    with pytest.raises(ExamSessionError, match="60 dakika"):
        exam_session.reopen_exam(stopped["small"].exam_id, 10, STOP_AT + timedelta(minutes=61))
    exam_session.reopen_exam(stopped["small"].exam_id, 10, STOP_AT + timedelta(minutes=60))


def test_reopen_only_finished_exam(seeded_db) -> None:
    small = create_small_exam()  # running
    with pytest.raises(ExamSessionError, match="bitmiş sınav"):
        exam_session.reopen_exam(small.exam_id, 10, T0 + timedelta(minutes=5))


def test_reopen_blocked_by_other_running_exam(stopped: dict) -> None:
    copy_id = exam_admin.duplicate_exam(stopped["small"].exam_id)
    exam_session.start_exam(copy_id, REOPEN_AT)
    with pytest.raises(ExamSessionError, match="başka bir sınav"):
        exam_session.reopen_exam(stopped["small"].exam_id, 10, REOPEN_AT)


# --- Sunucu ---

@pytest.fixture
def ws_setup(seeded_db, observer, grading_spy):
    clock = FakeClock(T0 + timedelta(minutes=1))
    small = create_small_exam()
    srv = WsServer(observer=observer, host="127.0.0.1", port=0, clock=clock, tick_interval=0.05)
    srv.start()
    yield srv, clock, small
    srv.stop()


def login(ws, username: str) -> None:
    send(ws, "login", {"username": username, "password": username}, "login")
    assert recv(ws)["type"] == "login_ok"


def test_ws_reopen_sends_exam_start_and_auto_submits_again(ws_setup, grading_spy) -> None:
    srv, clock, small = ws_setup
    with open_client(srv) as ws:
        login(ws, "260101001")
        first = recv_type(ws, "exam_start")
        srv.stop_exam(small.exam_id)
        assert recv_type(ws, "exam_end")["payload"]["reason"] == "instructor_stopped"

        clock.advance(timedelta(minutes=5))
        new_end = srv.reopen_exam(small.exam_id, 3)
        start = recv_type(ws, "exam_start")
        assert start["payload"]["ends_at"] != first["payload"]["ends_at"]
        assert start["id"] == first["id"]  # aynı sınav kimliği: öğrencinin yerel yedeği eşleşir

        send(ws, "save_answer", {"exam_id": small.exam_id, "question_id": small.mcq_id,
                                 "selected_option_id": small.right_option}, "s1")
        assert recv_type(ws, "save_ok")["id"] == "s1"

        clock.advance(timedelta(minutes=3))  # yeni süre doldu: ticker tekrar otomatik gönderir
        end = recv_type(ws, "exam_end")
        assert ExamEnd.model_validate(end["payload"]).reason == "time_up"
    with get_session() as session:
        paper = session.scalar(select(Submission).where(Submission.exam_id == small.exam_id))
        events = [e.event for e in session.scalars(select(EventLog))]
    assert paper.status == "submitted" and paper.auto_submitted
    assert grading_spy.calls.count(paper.id) == 2  # ilk bitişte ve yeniden bitişte puanlandı
    assert "exam_reopened" in events
    assert new_end is not None


def test_ws_absent_student_not_admitted_to_reopened_exam(ws_setup) -> None:
    srv, clock, small = ws_setup
    with open_client(srv) as ws:
        login(ws, "260101001")
        recv_type(ws, "exam_start")
    srv.stop_exam(small.exam_id)
    srv.reopen_exam(small.exam_id, 10)
    with open_client(srv) as ws:
        login(ws, "260101003")  # sınava hiç girmemişti
        send(ws, "ping", {}, "p")
        assert recv(ws)["type"] == "pong"  # exam_start gelmedi: bekleme ekranında kalır


# --- Öğrenci uygulaması ---

def test_student_app_returns_to_exam_and_kiosk_after_reopen(tmp_path) -> None:
    from student_app.demo import DemoBackend
    from student_app.main import StudentWindow

    qapp()
    backend = DemoBackend(30)
    window = StudentWindow(backend, kiosk=True, backup_dir=tmp_path)
    backend.start()
    window.show()
    start = backend._exam
    assert start is not None
    backend.exam_ended.emit(ExamEnd(exam_id=start.exam.id, reason="instructor_stopped"))
    assert window.pages.currentWidget() is window.finished_page
    assert not window.isFullScreen()

    reopened = start.model_copy(update={"ends_at": start.ends_at + timedelta(minutes=10)})
    backend.exam_started.emit(reopened)
    assert window.pages.currentWidget() is window.exam_view
    assert window.exam_view.is_active and window.is_exam_locked()
    assert window.isFullScreen()  # ilk başlangıçtaki gibi kiosk tekrar açılır
    backend.close()
    window.exam_view.stop()
    window.hide()


# --- Sınavlar sekmesi ---

def test_exams_tab_reopen_button(stopped: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    from instructor_app.ui import exam_builder
    from instructor_app.ui.exam_builder import ExamBuilderPage

    qapp()
    calls: list[tuple[int, int]] = []

    class FakeServer:
        def reopen_exam(self, exam_id: int, minutes: int) -> None:
            calls.append((exam_id, minutes))

    monkeypatch.setattr(exam_builder.QInputDialog, "getInt", lambda *_args: (7, True))
    page = ExamBuilderPage(FakeServer(), None)  # type: ignore[arg-type]
    started: list[int] = []
    page.exam_started.connect(started.append)
    page._select(stopped["small"].exam_id)
    assert page.reopen_button.isEnabled() and not page.start_button.isEnabled()
    page.reopen_button.click()
    assert calls == [(stopped["small"].exam_id, 7)] and started == [stopped["small"].exam_id]
