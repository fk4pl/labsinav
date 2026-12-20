"""grading servis testleri: normalize, otomatik puanlama, elle puan, yeniden puanlama."""

import json

import pytest
from sqlalchemy import select

from evaluator.runner import EvaluationCancelled
from server.db import session as db_session
from server.db.models import Answer, ClassicAcceptedAnswer, CodeResult, Submission
from server.db.session import get_session, write_session
from server.services import code_eval, exam_session, grading
from server.services.grading import GradingError, normalize_answer
from shared.protocol import SaveAnswerRequest
from tests.code_helpers import (
    BROKEN,
    CODE_POINTS,
    CORRECT,
    HALF,
    STARTER,
    WRONG,
    CodeExam,
    create_code_exam,
    needs_gcc,
    patch_analyze,
    submit_code,
)
from tests.result_helpers import (
    CLASSIC_POINTS,
    IP,
    MCQ_POINTS,
    T0,
    SmallExam,
    answer_id,
    create_small_exam,
    student_id,
    take_exam,
)

STUDENT = "260101001"
STUDENT_2 = "260101002"


@pytest.fixture
def exam(seeded_db) -> SmallExam:
    return create_small_exam()


def total(submission_id: int) -> float | None:
    with get_session() as session:
        return session.get(Submission, submission_id).total_score


def get_answer(submission_id: int, question_id: int) -> Answer:
    with get_session() as session:
        return session.scalar(select(Answer).where(
            Answer.submission_id == submission_id, Answer.question_id == question_id
        ))


# ---------------------------------------------------------------------------
# normalize_answer
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("given, expected", [
    ("İSTANBUL", "istanbul"),
    ("ISPARTA", "ısparta"),           # I → ı (Türkçe)
    ("IŞIK", "ışık"),
    ("  Bağlı    Liste  ", "bağlı liste"),
    ("satır\tsonu\nvar", "satır sonu var"),
    ("İstanbul.", "istanbul"),
    ("evet!?", "evet"),
    ("İstanbul", "istanbul"),   # 'İ' iki karakterle yazılmış (I + üst nokta)
    ("", ""),
    (None, ""),
])
def test_normalize_answer(given: str | None, expected: str) -> None:
    assert normalize_answer(given) == expected


def test_normalize_turkish_upper_equals_lower() -> None:
    assert normalize_answer("İSTANBUL") == normalize_answer("istanbul")
    # Python'un kendi lower()'ı bunu yanlış yapar: 'İ'.lower() == 'i̇' (iki karakter)
    assert "İSTANBUL".lower() != "istanbul"


# ---------------------------------------------------------------------------
# grade_submission
# ---------------------------------------------------------------------------

def test_all_correct_gets_full_score(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, option_id=exam.right_option, text="  İSTANBUL. ")
    grading.grade_submission(sid)
    assert total(sid) == MCQ_POINTS + CLASSIC_POINTS
    mcq = get_answer(sid, exam.mcq_id)
    assert mcq.is_correct is True and mcq.points_awarded == MCQ_POINTS
    classic = get_answer(sid, exam.classic_id)
    assert classic.is_correct is True and classic.points_awarded == CLASSIC_POINTS


def test_second_accepted_answer_also_correct(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, text="konstantinopolis")
    grading.grade_submission(sid)
    assert total(sid) == CLASSIC_POINTS


def test_wrong_answers_get_zero(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, option_id=exam.wrong_option, text="Ankara")
    grading.grade_submission(sid)
    assert total(sid) == 0
    assert get_answer(sid, exam.mcq_id).is_correct is False
    assert get_answer(sid, exam.classic_id).is_correct is False


def test_blank_exam_scores_zero(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT)  # hiçbir şey yazmadan gönderdi
    grading.grade_submission(sid)
    assert total(sid) == 0


def test_blank_text_is_not_correct(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, text="   ")
    grading.grade_submission(sid)
    answer = get_answer(sid, exam.classic_id)
    assert answer.is_correct is False and answer.points_awarded == 0


def test_grading_twice_gives_same_result(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, option_id=exam.right_option, text="yanlış")
    grading.grade_submission(sid)
    grading.grade_submission(sid)
    assert total(sid) == MCQ_POINTS


def test_cannot_grade_unsubmitted(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, option_id=exam.right_option, submit=False)
    with pytest.raises(GradingError):
        grading.grade_submission(sid)


def test_grade_unknown_submission(exam: SmallExam) -> None:
    with pytest.raises(GradingError):
        grading.grade_submission(99999)


# ---------------------------------------------------------------------------
# Elle puan
# ---------------------------------------------------------------------------

def test_manual_points_update_total(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, option_id=exam.right_option, text="İstanbul şehri")
    grading.grade_submission(sid)
    assert total(sid) == MCQ_POINTS

    new_total = grading.set_manual_points(answer_id(sid, exam.classic_id), 2.5)
    assert new_total == MCQ_POINTS + 2.5
    assert total(sid) == MCQ_POINTS + 2.5
    answer = get_answer(sid, exam.classic_id)
    assert answer.is_manual is True
    assert answer.is_correct is False  # kısmi puan "doğru" sayılmaz


def test_manual_full_points_counts_as_correct(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, text="İstanbul şehri")
    grading.grade_submission(sid)
    grading.set_manual_points(answer_id(sid, exam.classic_id), CLASSIC_POINTS)
    assert get_answer(sid, exam.classic_id).is_correct is True


@pytest.mark.parametrize("points", [-1, CLASSIC_POINTS + 0.5, float("nan")])
def test_manual_points_out_of_range(exam: SmallExam, points: float) -> None:
    sid = take_exam(exam, STUDENT, text="x")
    grading.grade_submission(sid)
    with pytest.raises(GradingError, match="arasında"):
        grading.set_manual_points(answer_id(sid, exam.classic_id), points)


def test_manual_points_rejected_for_mcq(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, option_id=exam.wrong_option)
    grading.grade_submission(sid)
    with pytest.raises(GradingError, match="Test"):
        grading.set_manual_points(answer_id(sid, exam.mcq_id), MCQ_POINTS)


def test_manual_points_rejected_before_submit(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, text="x", submit=False)
    with pytest.raises(GradingError, match="göndermedi"):
        grading.set_manual_points(answer_id(sid, exam.classic_id), 1)


def test_manual_points_survive_regrade(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, text="İstanbul şehri")
    grading.grade_submission(sid)
    grading.set_manual_points(answer_id(sid, exam.classic_id), 3)
    grading.grade_submission(sid)  # ör. arka plandaki puanlama geç çalıştı
    grading.regrade_exam(exam.exam_id)
    assert get_answer(sid, exam.classic_id).points_awarded == 3
    assert total(sid) == 3


def test_clear_manual_points(exam: SmallExam) -> None:
    sid = take_exam(exam, STUDENT, text="İstanbul şehri")
    grading.grade_submission(sid)
    aid = answer_id(sid, exam.classic_id)
    grading.set_manual_points(aid, 3)
    assert grading.clear_manual_points(aid) == 0
    answer = get_answer(sid, exam.classic_id)
    assert answer.is_manual is False and answer.points_awarded == 0


# ---------------------------------------------------------------------------
# regrade_exam
# ---------------------------------------------------------------------------

def test_regrade_after_answer_key_change(exam: SmallExam) -> None:
    sid1 = take_exam(exam, STUDENT, text="Ankara")
    sid2 = take_exam(exam, STUDENT_2, text="İstanbul")
    unsubmitted = take_exam(exam, "260101003", text="Ankara", submit=False)
    for sid in (sid1, sid2):
        grading.grade_submission(sid)
    assert total(sid1) == 0

    # Eğitmen cevap anahtarına "Ankara"yı da ekledi
    with write_session() as session:
        session.add(ClassicAcceptedAnswer(question_id=exam.classic_id, answer="Ankara"))

    assert grading.regrade_exam(exam.exam_id) == 2  # gönderilmemiş kâğıt atlanır
    assert total(sid1) == CLASSIC_POINTS
    assert total(sid2) == CLASSIC_POINTS
    assert total(unsubmitted) is None


def test_regrade_exam_without_submissions(exam: SmallExam) -> None:
    assert grading.regrade_exam(exam.exam_id) == 0


def test_ungraded_submission_ids(exam: SmallExam) -> None:
    graded = take_exam(exam, STUDENT, option_id=exam.right_option)
    waiting = take_exam(exam, STUDENT_2, option_id=exam.right_option)
    grading.grade_submission(graded)
    assert grading.ungraded_submission_ids() == [waiting]
    grading.grade_submission(waiting)
    assert grading.ungraded_submission_ids() == []


# ---------------------------------------------------------------------------
# Kod soruları (karmaşıklık ölçümü sahte: hızlı olsun ve kaç kez ölçüldüğü sayılsın)
# ---------------------------------------------------------------------------

@pytest.fixture
def code_exam(seeded_db) -> CodeExam:
    return create_code_exam()


def code_results(submission_id: int, exam: CodeExam) -> list[CodeResult]:
    with get_session() as session:
        return list(session.scalars(
            select(CodeResult).where(CodeResult.answer_id == answer_id(submission_id, exam.code_id))
            .order_by(CodeResult.id)
        ))


def grade_code(exam: CodeExam, code: str) -> tuple[Answer, dict]:
    """Kodu gönderir ve puanlar; (cevap, measurements_json) döner."""
    sid = submit_code(exam, STUDENT, code)
    grading.grade_submission(sid)
    result = code_results(sid, exam)[-1]
    return get_answer(sid, exam.code_id), json.loads(result.measurements_json)


@needs_gcc
def test_code_full_points(code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch) -> None:
    patch_analyze(monkeypatch)
    sid = submit_code(code_exam, STUDENT, CORRECT)
    grading.grade_submission(sid)
    answer = get_answer(sid, code_exam.code_id)
    assert answer.points_awarded == CODE_POINTS and answer.is_correct is True
    assert total(sid) == CODE_POINTS
    result = code_results(sid, code_exam)[0]
    assert result.compiled and (result.passed, result.total) == (4, 4)
    assert (result.time_complexity, result.space_complexity) == ("O(1)", "O(1)")
    tests = json.loads(result.tests_json)
    assert [t["hidden"] for t in tests] == [False, False, True, True]
    assert set(tests[0]) == {"order", "hidden", "status", "time_ms", "memory_kb", "message", "actual_output"}
    saved = json.loads(result.measurements_json)
    assert saved["code_hash"] == code_eval.code_hash(CORRECT) and saved["skipped_reason"] is None
    assert saved["score"] == {"test_ratio": 1.0, "test_part": 14.0, "complexity_part": 6.0, "total": 20.0}


@needs_gcc
def test_code_half_tests_halve_complexity_part(code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch) -> None:
    patch_analyze(monkeypatch)
    answer, saved = grade_code(code_exam, HALF)
    assert saved["score"] == {"test_ratio": 0.5, "test_part": 7.0, "complexity_part": 3.0, "total": 10.0}
    assert answer.points_awarded == 10 and answer.is_correct is False


@needs_gcc
@pytest.mark.parametrize("code, reason, compiled", [
    (WRONG, "Hiçbir test geçmedi", True),
    (BROKEN, "Derlenmedi", False),
])
def test_code_zero_points_without_measurement(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch, code: str, reason: str, compiled: bool
) -> None:
    analyze = patch_analyze(monkeypatch)
    answer, saved = grade_code(code_exam, code)
    assert answer.points_awarded == 0 and answer.is_correct is False
    assert analyze.calls == 0
    assert saved["skipped_reason"] == reason and saved["time"] is None and saved["space"] is None
    assert code_results(answer.submission_id, code_exam)[0].compiled is compiled


@pytest.mark.parametrize("code", ["", STARTER])
def test_blank_code_gets_zero_without_evaluation(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    monkeypatch.setattr(code_eval, "compile_c", lambda code: pytest.fail("derlenmemeliydi"))
    answer, saved = grade_code(code_exam, code)
    assert answer.points_awarded == 0 and answer.is_correct is False
    assert saved["skipped_reason"] == "Boş cevap"


@needs_gcc
@pytest.mark.parametrize("cause, time_fit, points, review", [
    ("program_error", 0.0, 17.0, False),   # u = (0 + 1) / 2   → 14 + 6 × 0,5
    ("insufficient", 0.5, 18.5, True),     # u = (0,5 + 1) / 2 → 14 + 6 × 0,75
])
def test_code_unmeasurable_complexity(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch,
    cause: str, time_fit: float, points: float, review: bool,
) -> None:
    patch_analyze(monkeypatch, time=None, time_fit=time_fit, cause=cause)
    answer, saved = grade_code(code_exam, CORRECT)
    assert answer.points_awarded == points
    assert saved["needs_review"] is review and saved["time"]["cause"] == cause


@needs_gcc
def test_code_manual_points_survive_and_can_be_cleared(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_analyze(monkeypatch)
    sid = submit_code(code_exam, STUDENT, HALF)
    grading.grade_submission(sid)
    aid = answer_id(sid, code_exam.code_id)
    grading.set_manual_points(aid, 15)
    grading.regrade_exam(code_exam.exam_id)
    assert get_answer(sid, code_exam.code_id).points_awarded == 15 and total(sid) == 15
    assert len(code_results(sid, code_exam)) == 1      # elle puanlı cevap yeniden değerlendirilmez
    assert grading.clear_manual_points(aid) == 10      # son otomatik puana döner
    assert get_answer(sid, code_exam.code_id).is_manual is False


@needs_gcc
def test_manual_points_given_during_evaluation_are_kept(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_analyze(monkeypatch)
    sid = submit_code(code_exam, STUDENT, CORRECT)
    evaluate = code_eval.evaluate_for_grading

    def evaluate_while_instructor_grades(*args):
        assert not db_session._write_lock.locked()     # uzun iş sırasında yazma kilidi tutulmaz
        grading.set_manual_points(answer_id(sid, code_exam.code_id), 3)
        return evaluate(*args)

    monkeypatch.setattr(code_eval, "evaluate_for_grading", evaluate_while_instructor_grades)
    grading.grade_submission(sid)
    assert get_answer(sid, code_exam.code_id).points_awarded == 3 and total(sid) == 3


@needs_gcc
def test_manual_points_cleared_during_evaluation_restore_old_score(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Yeniden puanlama sürerken eğitmen elle puanı geri alırsa otomatik puan silinmemeli."""
    patch_analyze(monkeypatch)
    sid = submit_code(code_exam, STUDENT, CORRECT)
    grading.grade_submission(sid)
    aid = answer_id(sid, code_exam.code_id)
    grading.set_manual_points(aid, 3)
    read_jobs = grading._code_jobs

    def clear_after_reading(session, submission):
        jobs = read_jobs(session, submission)   # cevap elle puanlı: değerlendirilecekler arasında yok
        grading.clear_manual_points(aid)
        return jobs

    monkeypatch.setattr(grading, "_code_jobs", clear_after_reading)
    grading.grade_submission(sid)
    assert get_answer(sid, code_exam.code_id).points_awarded == CODE_POINTS

@needs_gcc
def test_measurement_is_reused_after_restart(code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch) -> None:
    analyze = patch_analyze(monkeypatch)
    code_eval.measure_for_student(code_eval.load_spec(code_exam.code_id), CORRECT)  # öğrenci sınavda ölçtü
    sid = submit_code(code_exam, STUDENT, CORRECT)
    grading.grade_submission(sid)
    assert analyze.calls == 1
    code_eval.shutdown()
    code_eval.start()                                   # önbellek boşaldı; ölçüm veri tabanından gelir
    grading.regrade_exam(code_exam.exam_id)
    assert analyze.calls == 1 and total(sid) == CODE_POINTS
    assert len(code_results(sid, code_exam)) == 2


def test_missing_gcc_leaves_code_ungraded_but_grades_others(
    code_exam: CodeExam, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("evaluator.compiler.find_gcc", lambda: None)
    request = SaveAnswerRequest(
        exam_id=code_exam.exam_id, question_id=code_exam.mcq_id, selected_option_id=code_exam.right_option)
    exam_session.save_answer(student_id(STUDENT), request, IP, T0)
    sid = submit_code(code_exam, STUDENT, CORRECT)
    grading.grade_submission(sid)
    assert get_answer(sid, code_exam.code_id).points_awarded is None
    assert total(sid) == 10
    assert grading.ungraded_submission_ids() == [sid]   # gcc kurulunca sonraki açılışta tamamlanır


def test_cancelled_grading_is_recovered_even_if_total_is_filled(code_exam: CodeExam) -> None:
    """Codex R4-17: puanlama yarım kaldı; elle puan total_score'u doldursa da kâğıt unutulmaz."""
    sid = submit_code(code_exam, STUDENT, CORRECT)
    code_eval.shutdown()
    with pytest.raises(EvaluationCancelled):
        grading.grade_submission(sid)
    assert total(sid) is None
    with write_session() as session:
        session.get(Submission, sid).total_score = 5
    assert grading.ungraded_submission_ids() == [sid]
    grading.set_manual_points(answer_id(sid, code_exam.code_id), 4)
    assert grading.ungraded_submission_ids() == []
