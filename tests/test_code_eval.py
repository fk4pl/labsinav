"""code_eval testleri: gizlilik kuralı, ölçüm önbelleği, puan formülü, kapanış."""

import time
from dataclasses import replace

import pytest

from evaluator.compiler import CompilerMissingError
from evaluator.runner import EvaluationCancelled, TestOutcome
from server.services import code_eval, results
from server.services.question_bank import CodeDraft, TestCaseDraft
from shared import config
from shared.protocol import MsgType, encode
from tests.code_helpers import (
    BROKEN,
    CODE_POINTS,
    CORRECT,
    HALF,
    HIDDEN_N,
    LEAKY,
    SLOW,
    STARTER,
    WRONG,
    CodeExam,
    create_code_exam,
    fake_analysis,
    needs_gcc,
    patch_analyze,
    signal_when_program_runs,
)


@pytest.fixture
def exam(seeded_db) -> CodeExam:
    return create_code_exam()


@pytest.fixture
def spec(exam: CodeExam) -> code_eval.CodeSpec:
    return code_eval.load_spec(exam.code_id)


# --- soru bilgileri ---

def test_load_spec(spec: code_eval.CodeSpec) -> None:
    assert [t.hidden for t in spec.tests] == [False, False, True, True]
    assert spec.generator == "int_n" and spec.sizes == [10, 20, 40, 80, 160]
    assert (spec.expected_time, spec.expected_space) == ("O(1)", "O(1)")
    assert spec.limits.time_limit_ms == config.DEFAULT_TIME_LIMIT_MS


@pytest.mark.parametrize("which", ["mcq", "missing"])
def test_load_spec_rejects_other_questions(exam: CodeExam, which: str) -> None:
    with pytest.raises(code_eval.CodeEvalError):
        code_eval.load_spec(exam.mcq_id if which == "mcq" else 99999)


@pytest.mark.parametrize("code, blank", [
    (None, True), ("", True), ("  \n", True), (STARTER, True), ("\n" + STARTER + "  \n", True), (CORRECT, False),
])
def test_is_blank_code(code: str | None, blank: bool) -> None:
    assert code_eval.is_blank_code(code, STARTER) is blank


# --- öğrenciye giden test sonucu ---

@needs_gcc
def test_run_for_student_correct(spec: code_eval.CodeSpec) -> None:
    result = code_eval.run_for_student(spec, CORRECT)
    assert result.compiled and (result.passed, result.total) == (4, 4)
    visible = result.tests[0]
    assert (visible.input, visible.expected_output, visible.actual_output.strip()) == ("1\n", "2\n", "2")
    assert visible.time_ms is not None


@needs_gcc
def test_run_for_student_hides_hidden_tests(spec: code_eval.CodeSpec) -> None:
    """Program gizli girdiyi hem ekrana hem çıkış koduna yazsa bile öğrenciye bilgi gitmez."""
    result = code_eval.run_for_student(spec, LEAKY)
    raw = encode(MsgType.RUN_RESULT, result)
    assert str(HIDDEN_N) not in raw and str(2 * HIDDEN_N) not in raw
    for test in result.tests[2:]:
        assert test.hidden and test.status == "runtime_error"
        assert test.message == "Çalışma hatası" and test.time_ms is None
        assert test.input is test.expected_output is test.actual_output is None
    assert "hata koduyla" in result.tests[0].message   # görünür testte ayrıntı var


@needs_gcc
def test_run_for_student_compile_error(spec: code_eval.CodeSpec) -> None:
    result = code_eval.run_for_student(spec, BROKEN)
    assert result.compiled is False and "error" in result.compile_output
    assert result.tests == [] and (result.passed, result.total) == (0, 4)


@pytest.mark.parametrize("length, expected", [(2000, "a" * 2000), (2001, "a" * 1999 + "…")])
def test_long_visible_output_is_shortened(spec: code_eval.CodeSpec, length: int, expected: str) -> None:
    outcome = TestOutcome(1, False, "wrong_answer", 1.0, 700, None, "a" * length)
    assert code_eval._test_for_student(spec.tests[0], outcome).actual_output == expected


def test_missing_compiler(spec: code_eval.CodeSpec, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("evaluator.compiler.find_gcc", lambda: None)
    with pytest.raises(CompilerMissingError):
        code_eval.run_for_student(spec, CORRECT)
    with pytest.raises(CompilerMissingError):
        code_eval.measure_for_student(spec, CORRECT)
    with pytest.raises(CompilerMissingError):
        code_eval.evaluate_for_grading(spec, CORRECT, 20, 0.7, 0.3)


# --- karmaşıklık ölçümü ve önbellek ---

def test_code_hash_ignores_outer_whitespace() -> None:
    assert code_eval.code_hash(CORRECT) == code_eval.code_hash(f"\n\n  {CORRECT}\n\t ")
    assert code_eval.code_hash(CORRECT) != code_eval.code_hash(HALF)


@needs_gcc
def test_measure_for_student_fills_cache(spec: code_eval.CodeSpec, monkeypatch: pytest.MonkeyPatch) -> None:
    analyze = patch_analyze(monkeypatch, time=None, time_fit=0.5, cause="insufficient")
    result = code_eval.measure_for_student(spec, CORRECT)
    assert (result.time_complexity, result.space_complexity) == (None, "O(1)")
    assert (result.expected_time, result.time_fit, result.space_fit) == ("O(1)", 0.5, 1)
    assert result.note == "Zaman: Açıklama" and result.points[0].n == 10
    evaluation = code_eval.evaluate_for_grading(spec, CORRECT + "\n\n", CODE_POINTS, 0.7, 0.3)
    assert analyze.calls == 1   # puanlama öğrencinin gördüğü ölçümü kullandı
    assert evaluation.measurements["needs_review"] is True


@needs_gcc
def test_measure_for_student_compile_error(spec: code_eval.CodeSpec) -> None:
    result = code_eval.measure_for_student(spec, BROKEN)
    assert result.compiled is False and result.compile_output and result.time_complexity is None


def test_remembered_measurement_does_not_replace_newer_one() -> None:
    code_eval.remember_measurement(1, "h", {"new": True})
    code_eval.remember_measurement(1, "h", {"new": False})
    assert code_eval._cache[(1, "h")] == {"new": True}


# --- puan formülü (saf) ---

@pytest.mark.parametrize("ratio, fit, total", [
    (1.0, 1.0, 20.0),
    (1.0, 0.75, 18.5),
    (1.0, 0.25, 15.5),
    (0.5, 1.0, 10.0),     # karmaşıklık kısmı da yarıya iner
    (0.7, 0.5, 11.9),
    (0.0, 1.0, 0.0),
])
def test_calculate_score(ratio: float, fit: float, total: float) -> None:
    assert code_eval.calculate_score(20, 0.7, 0.3, ratio, fit)["total"] == total


def test_space_can_be_excluded_from_score(monkeypatch: pytest.MonkeyPatch) -> None:
    """B planı: SPACE_COMPLEXITY_IN_SCORE kapatılınca eski ölçüm de yeni kurala göre puanlanır."""
    analysis = fake_analysis(time_fit=1.0, space_fit=0.0)
    assert code_eval._fit(analysis)["combined"] == 0.5
    monkeypatch.setattr(config, "SPACE_COMPLEXITY_IN_SCORE", False)
    assert code_eval._fit(analysis)["combined"] == 1.0


# --- kapanış (K9) ---

@needs_gcc
def test_shutdown_stops_running_measurement_and_cancels_queue(
    spec: code_eval.CodeSpec, monkeypatch: pytest.MonkeyPatch
) -> None:
    program_started = signal_when_program_runs(monkeypatch)
    running = code_eval.measure_executor.submit(code_eval.measure_for_student, spec, SLOW)
    queued = code_eval.measure_executor.submit(code_eval.measure_for_student, spec, SLOW)
    assert program_started.wait(timeout=15)
    started = time.monotonic()
    code_eval.shutdown()
    assert time.monotonic() - started < 0.5           # shutdown beklemez
    with pytest.raises(EvaluationCancelled):
        running.result(timeout=3)
    assert queued.cancelled()
    with pytest.raises(EvaluationCancelled):          # kapandıktan sonra yeni iş alınmaz
        code_eval.evaluate_for_grading(spec, CORRECT, 20, 0.7, 0.3)
    code_eval.start()
    assert code_eval.run_executor.submit(code_eval.run_for_student, spec, CORRECT).result(timeout=20).passed == 4


# --- referans çözümle dene (F11) ---

def reference_draft(expected_time: str = "O(1)") -> CodeDraft:
    return CodeDraft(
        expected_time=expected_time, expected_space="O(1)", input_generator="int_n", sizes=[10, 20, 40, 80, 160],
        test_cases=[TestCaseDraft("1\n", "2\n", False), TestCaseDraft("5\n", "10\n", True)],
    )


@needs_gcc
def test_evaluate_reference_correct_solution(empty_db) -> None:
    draft = reference_draft()
    evaluation = code_eval.evaluate_reference(draft, CORRECT)
    assert (evaluation.passed, evaluation.total) == (2, 2)
    assert evaluation.measurements["time"]["complexity"] == "O(1)"
    assert code_eval.reference_warnings(draft, evaluation) == []
    report = results.reference_report(draft, evaluation)
    assert report.tests[1].input == "5\n" and report.expected_time == "O(1)"


@needs_gcc
def test_evaluate_reference_warns_when_result_differs(empty_db) -> None:
    """Boyutlar değişince aynı kod yeniden ölçülür; ölçülen beklenenden farklıysa uyarı çıkar."""
    code_eval.evaluate_reference(reference_draft(), CORRECT)
    draft = reference_draft("O(n)")
    draft.sizes = [10, 20, 40]
    evaluation = code_eval.evaluate_reference(draft, CORRECT)
    assert [point["n"] for point in evaluation.measurements["points"]] == [10, 20, 40]
    warnings = code_eval.reference_warnings(draft, evaluation)
    assert len(warnings) == 1 and "beklenen: O(n)" in warnings[0] and "büyütün" in warnings[0]

    # O(n) beklenirken O(n log n) ölçülmesi uyarı değildir (puanlama da bunu tam sayar).
    time_part = {**evaluation.measurements["time"], "complexity": "O(n log n)", "valid_points": 5}
    noisy = replace(evaluation, measurements={**evaluation.measurements, "time": time_part})
    assert code_eval.reference_warnings(draft, noisy) == []


@needs_gcc
def test_evaluate_reference_wrong_and_broken(empty_db) -> None:
    draft = reference_draft()
    assert "2 testin 0 tanesini" in code_eval.reference_warnings(draft, code_eval.evaluate_reference(draft, WRONG))[0]
    assert code_eval.reference_warnings(draft, code_eval.evaluate_reference(draft, BROKEN)) == ["Referans çözüm derlenmedi."]


def test_evaluate_reference_rejects_bad_settings() -> None:
    draft = reference_draft()
    draft.test_cases = []
    with pytest.raises(code_eval.CodeEvalError) as info:
        code_eval.evaluate_reference(draft, "")
    assert "En az bir test ekleyin." in info.value.message and "yapıştırın" in info.value.message
