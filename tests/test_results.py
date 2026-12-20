"""results servis testleri: özet istatistikler, öğrenci listesi, detay, soru analizi."""

import pytest

from server.services import grading, results
from server.services.results import ResultsError
from tests.result_helpers import (
    CLASSIC_POINTS,
    MCQ_POINTS,
    SmallExam,
    create_small_exam,
    take_exam,
)

CLASS_SIZE = 15  # seed: 1. Öğretim A


@pytest.fixture
def exam(seeded_db) -> SmallExam:
    """3 gönderen (15, 10, 0 puan), 1 devam eden, 11 girmeyen öğrenci."""
    small = create_small_exam()
    for username, option, text in [
        ("260101001", small.right_option, "İstanbul"),   # 15
        ("260101002", small.right_option, "Ankara"),     # 10
        ("260101003", small.wrong_option, None),         # 0 (klasik boş)
    ]:
        grading.grade_submission(take_exam(small, username, option_id=option, text=text))
    take_exam(small, "260101004", option_id=small.right_option, submit=False)
    return small


def test_list_exams_skips_drafts(exam: SmallExam) -> None:
    exams = results.list_exams()
    assert [e.id for e in exams] == [exam.exam_id]  # seed'deki taslak sınav listede yok
    assert exams[0].class_name == "1. Öğretim A"


def test_exam_summary(exam: SmallExam) -> None:
    summary = results.exam_summary(exam.exam_id)
    assert summary.max_score == MCQ_POINTS + CLASSIC_POINTS
    assert summary.expected_count == CLASS_SIZE
    assert summary.participant_count == 3
    assert summary.graded_count == 3
    assert summary.average == pytest.approx(25 / 3)
    assert summary.median == 10
    assert summary.highest == 15
    assert summary.lowest == 0
    assert summary.std_dev == pytest.approx(6.2361, abs=1e-3)  # pstdev(15, 10, 0)


def test_summary_without_participants(seeded_db) -> None:
    small = create_small_exam()
    summary = results.exam_summary(small.exam_id)
    assert summary.participant_count == 0
    assert summary.average is None and summary.std_dev is None


def test_summary_unknown_exam(seeded_db) -> None:
    with pytest.raises(ResultsError):
        results.exam_summary(12345)


def test_student_results(exam: SmallExam) -> None:
    rows = {r.student_no: r for r in results.student_results(exam.exam_id)}
    assert len(rows) == CLASS_SIZE  # girmeyenler de listede

    first = rows["260101001"]
    assert (first.status, first.score, first.correct, first.wrong, first.blank) == ("submitted", 15, 2, 0, 0)
    assert first.submitted_at is not None and first.auto_submitted is False

    third = rows["260101003"]
    assert (third.score, third.correct, third.wrong, third.blank) == (0, 0, 1, 1)

    assert rows["260101004"].status == "in_progress"
    assert rows["260101004"].score is None
    assert rows["260101005"].status == "absent"
    assert rows["260101005"].submission_id is None


def test_student_detail(exam: SmallExam) -> None:
    sid = next(r.submission_id for r in results.student_results(exam.exam_id) if r.student_no == "260101002")
    detail = results.student_detail(sid)
    assert detail.score == MCQ_POINTS and detail.max_score == MCQ_POINTS + CLASSIC_POINTS

    mcq, classic = detail.answers
    assert mcq.given == "B) 4" and mcq.expected == "B) 4"
    assert mcq.can_edit is False  # test sorusu elle değiştirilemez
    assert classic.given == "Ankara"
    assert classic.expected == "İstanbul / Konstantinopolis"
    assert classic.points == 0 and classic.can_edit is True


def test_student_detail_unknown(seeded_db) -> None:
    with pytest.raises(ResultsError):
        results.student_detail(999)


def test_question_stats(exam: SmallExam) -> None:
    mcq, classic = results.question_stats(exam.exam_id)

    assert (mcq.correct, mcq.wrong, mcq.blank) == (2, 1, 0)
    assert mcq.correct_rate == pytest.approx(2 / 3)
    assert [(o.letter, o.count, o.is_correct) for o in mcq.options] == [
        ("A", 1, False), ("B", 2, True), ("C", 0, False),
    ]

    assert (classic.correct, classic.wrong, classic.blank) == (1, 1, 1)
    assert classic.correct_rate == pytest.approx(1 / 3)
    assert classic.options == []


def test_question_stats_include_partial_points(exam: SmallExam) -> None:
    sid = next(r.submission_id for r in results.student_results(exam.exam_id) if r.student_no == "260101002")
    detail = results.student_detail(sid)
    grading.set_manual_points(detail.answers[1].answer_id, 2.5)

    classic = results.question_stats(exam.exam_id)[1]
    assert classic.correct == 1  # kısmi puan doğru sayılmaz…
    assert classic.average_rate == pytest.approx((5 + 2.5) / (5 * 3))  # …ama ortalamaya girer


# ---------------------------------------------------------------------------
# Kod soruları (FİNAL): CodeResult satırları elle yazılır, gcc gerekmez
# ---------------------------------------------------------------------------

from tests.code_helpers import HALF, HIDDEN_N, submit_code  # noqa: E402
from tests.code_report_helpers import CodeScenario, build_scenario  # noqa: E402
from tests.result_helpers import answer_id  # noqa: E402


@pytest.fixture
def code(seeded_db) -> CodeScenario:
    return build_scenario()


def _report(code: CodeScenario, username: str) -> results.CodeReport | None:
    return results.code_report(answer_id(code.submissions[username], code.exam.code_id))


def test_code_report_fields(code: CodeScenario) -> None:
    report = _report(code, "260101002")
    assert report is not None
    assert report.compiled and (report.passed, report.total) == (2, 4)
    assert [t.hidden for t in report.tests] == [False, False, True, True]
    assert [t.status for t in report.tests] == ["passed", "passed", "wrong_answer", "wrong_answer"]
    assert (report.expected_time, report.expected_space) == ("O(1)", "O(1)")
    assert (report.time_complexity, report.space_complexity) == ("O(log n)", "O(n)")
    assert (report.time_fit, report.space_fit, report.combined_fit) == (0.5, 0.5, 0.5)
    assert report.time_slope == pytest.approx(1.03)
    assert [(p.n, p.time_ms, p.memory_kb) for p in report.points] == [(10, 9.0, 800), (20, 12.5, 900)]
    assert (report.max_points, report.weight_tests, report.weight_complexity) == (20.0, 0.7, 0.3)
    assert report.test_ratio == 0.5
    assert report.test_part == pytest.approx(7.0)
    assert report.complexity_part == pytest.approx(1.5)
    assert report.total_points == pytest.approx(8.5)
    assert not report.needs_review and report.skipped_reason is None


def test_code_report_shows_hidden_tests_to_instructor(code: CodeScenario) -> None:
    """Eğitmen gizli testin girdisini, beklenen çıktısını ve öğrencinin çıktısını görür."""
    hidden = _report(code, "260101002").tests[2]
    assert hidden.hidden
    assert hidden.input == f"{HIDDEN_N}\n"
    assert hidden.expected_output == f"{2 * HIDDEN_N}\n"
    assert hidden.actual_output == "yanlış\n"


def test_code_report_unmeasurable_complexity_needs_review(code: CodeScenario) -> None:
    report = _report(code, "260101003")
    assert report.time_complexity is None and report.time_cause == "insufficient"
    assert report.space_complexity == "O(1)"
    assert report.combined_fit == pytest.approx(0.75)
    assert report.needs_review


def test_code_report_when_complexity_not_measured(code: CodeScenario) -> None:
    report = _report(code, "260101004")
    assert report.compiled and report.passed == 0
    assert report.skipped_reason == "Hiçbir test geçmedi"
    assert report.time_fit is None and report.combined_fit is None and report.points == []
    assert report.total_points == 0


def test_code_report_is_none_before_evaluation(code: CodeScenario) -> None:
    sid = submit_code(code.exam, "260101006", HALF)
    assert results.code_report(answer_id(sid, code.exam.code_id)) is None
    detail = results.student_detail(sid)
    assert detail.answers[0].code_report is None


def test_code_report_rejects_unknown_answer(code: CodeScenario) -> None:
    with pytest.raises(ResultsError):
        results.code_report(999_999)


def test_code_report_uses_latest_result(code: CodeScenario) -> None:
    """Yeniden puanlama yeni satır ekler; rapor en sonuncuyu gösterir."""
    from tests.code_report_helpers import add_code_result, measurement

    sid = code.submissions["260101002"]
    add_code_result(sid, code.exam.code_id, 4, measurement("O(1)", "O(1)", 1.0, 1.0))
    report = _report(code, "260101002")
    assert report.passed == 4 and report.time_complexity == "O(1)"


def test_student_detail_carries_code_report(code: CodeScenario) -> None:
    detail = results.student_detail(code.submissions["260101001"])
    answer = detail.answers[0]
    assert answer.question_type == "code"
    assert answer.code_report is not None and answer.code_report.passed == 4
    assert answer.points == 20 and answer.is_correct and answer.can_edit
    assert detail.answers[1].code_report is None   # test sorusunda rapor yok


def test_code_equal_to_starter_is_blank(code: CodeScenario) -> None:
    detail = results.student_detail(code.submissions["260101005"])
    assert detail.answers[0].is_blank
    rows = {r.student_no: r for r in results.student_results(code.exam.exam_id)}
    assert rows["260101005"].blank == 2      # başlangıç kodu + boş test sorusu
    assert rows["260101004"].blank == 1      # sadece test sorusu boş; kod yazılmış (yanlış)
    assert rows["260101001"].correct == 1


def test_student_rows_have_code_test_counts(code: CodeScenario) -> None:
    rows = {r.student_no: r for r in results.student_results(code.exam.exam_id)}
    assert (rows["260101001"].code_passed, rows["260101001"].code_total) == (4, 4)
    assert (rows["260101002"].code_passed, rows["260101002"].code_total) == (2, 4)
    assert (rows["260101003"].code_passed, rows["260101003"].code_total) == (3, 4)
    assert rows["260101010"].code_total is None                 # girmeyen öğrenci


def test_student_rows_without_code_question(exam: SmallExam) -> None:
    assert all(r.code_total is None for r in results.student_results(exam.exam_id))


def test_code_question_stats(code: CodeScenario) -> None:
    [stat] = results.code_question_stats(code.exam.exam_id)
    assert (stat.order, stat.max_points, stat.sizes) == (1, 20.0, [10, 20, 40, 80, 160])
    assert (stat.expected_time, stat.expected_space) == ("O(1)", "O(1)")
    assert stat.answered == 4 and stat.evaluated == 4          # başlangıç koduyla aynı olan sayılmaz
    assert stat.compiled_rate == 1.0
    assert stat.test_rate == pytest.approx((1 + 0.5 + 0.75 + 0) / 4)
    assert stat.correct == 1
    expected_average = (20 + 8.5 + code.points["260101003"] + 0) / 4
    assert stat.average_points == pytest.approx(expected_average)
    assert list(stat.time_distribution.items()) == [("O(1)", 1), ("O(log n)", 1), (results.UNDETERMINED, 1)]
    assert stat.space_distribution == {"O(1)": 2, "O(n)": 1}
    assert stat.time_fit_rate == pytest.approx(1 / 3)           # 1, 0.5, 0.5 (ölçülmeyen sayılmaz)
    assert stat.space_fit_rate == pytest.approx(2 / 3)
    assert stat.review_count == 1


def test_code_question_stats_ignore_ungraded_papers(code: CodeScenario) -> None:
    submit_code(code.exam, "260101006", HALF)                    # gönderdi ama henüz puanlanmadı
    [stat] = results.code_question_stats(code.exam.exam_id)
    assert stat.answered == 4


def test_code_question_stats_empty_without_code_question(exam: SmallExam) -> None:
    assert results.code_question_stats(exam.exam_id) == []


def test_code_student_rows_at_size(code: CodeScenario) -> None:
    submit_code(code.exam, "260101006", HALF)                    # değerlendirilmemiş kâğıt da listelenir
    rows = {r.student_no: r for r in results.code_student_rows(code.exam.exam_id, code.exam.code_id, 10)}
    assert list(rows) == [f"26010100{i}" for i in range(1, 7)]
    assert (rows["260101001"].time_ms_at_n, rows["260101001"].memory_kb_at_n) == (7.0, 710)
    assert (rows["260101002"].time_ms_at_n, rows["260101002"].memory_kb_at_n) == (9.0, 800)
    assert rows["260101004"].time_ms_at_n is None               # ölçülmedi
    first = rows["260101002"]
    assert (first.passed, first.total, first.compiled) == (2, 4, True)
    assert (first.time_complexity, first.expected_time, first.time_fit) == ("O(log n)", "O(1)", 0.5)
    assert (first.test_points, first.complexity_points, first.points) == (
        pytest.approx(7.0), pytest.approx(1.5), pytest.approx(8.5))
    assert rows["260101003"].needs_review and rows["260101003"].time_complexity is None
    assert rows["260101005"].is_blank and rows["260101005"].skipped_reason == "Boş cevap"
    assert rows["260101006"].compiled is None and rows["260101006"].points is None


def test_code_student_rows_size_not_reached(code: CodeScenario) -> None:
    rows = {r.student_no: r for r in results.code_student_rows(code.exam.exam_id, code.exam.code_id, 160)}
    assert rows["260101001"].time_ms_at_n == 8.0
    assert rows["260101002"].time_ms_at_n is None               # bu boyuta ulaşılmadı
    no_size = results.code_student_rows(code.exam.exam_id, code.exam.code_id)
    assert all(r.time_ms_at_n is None for r in no_size)


def test_code_student_rows_keep_manual_points(code: CodeScenario) -> None:
    grading.set_manual_points(answer_id(code.submissions["260101002"], code.exam.code_id), 12.0)
    rows = {r.student_no: r for r in results.code_student_rows(code.exam.exam_id, code.exam.code_id)}
    assert rows["260101002"].is_manual and rows["260101002"].points == 12.0
    assert rows["260101002"].test_points == pytest.approx(7.0)   # otomatik döküm değişmez


def test_code_student_rows_reject_non_code_question(code: CodeScenario) -> None:
    with pytest.raises(ResultsError):
        results.code_student_rows(code.exam.exam_id, code.exam.mcq_id)
