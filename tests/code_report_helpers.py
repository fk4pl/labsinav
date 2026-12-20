"""Kod raporu testleri için hazır sonuçlar: CodeResult satırları ELLE yazılır (gcc gerekmez).

Sınav: tests/code_helpers.create_code_exam — kod sorusu 20 puan, %70 test + %30 karmaşıklık,
4 test, beklenen O(1)/O(1), boyutlar [10, 20, 40, 80, 160].

Beş öğrenci (hepsi gönderdi ve puanlandı):
  260101001  4/4 test, zaman O(1) ✓, bellek O(1) ✓                       → 20
  260101002  2/4 test, zaman O(log n) ~, bellek O(n) ~                   → 8,5
  260101003  3/4 test, zaman ÖLÇÜLEMEDİ (insufficient → 0,5), bellek O(1) ✓ → ~13,88, elle kontrol
  260101004  0/4 test (derlendi ama hiçbiri geçmedi), karmaşıklık ölçülmedi → 0
  260101005  başlangıç koduyla aynı (boş sayılır)                          → 0
"""

import json
from dataclasses import dataclass

from server.db.models import Answer, CodeResult, Submission
from server.db.session import write_session
from server.services import code_eval
from tests.code_helpers import CODE_POINTS, HALF, STARTER, WRONG, CodeExam, create_code_exam, submit_code
from tests.result_helpers import answer_id

WEIGHT_TESTS, WEIGHT_COMPLEXITY = 0.7, 0.3


def measurement(
    time: str | None, space: str | None, time_fit: float, space_fit: float,
    time_cause: str | None = None, points: list[dict] | None = None,
) -> dict:
    """measurements_json'un baseline/points/time/space/fit kısmı (K3 biçimi)."""
    return {
        "baseline": {"time_ms": 6.0, "memory_kb": 700},
        "points": points if points is not None else [],
        "time": {"complexity": time, "slope": 1.03, "valid_points": 5,
                 "note": "Ölçüm yetersiz, eğitmen kontrol edecek." if time_cause else None,
                 "cause": time_cause},
        "space": {"complexity": space, "slope": 0.02, "valid_points": 0, "note": None, "cause": None},
        "fit": {"time": time_fit, "space": space_fit, "combined": (time_fit + space_fit) / 2},
    }


def point(n: int, time_ms: float, memory_kb: int, status: str = "ok") -> dict:
    return {"n": n, "time_ms": time_ms, "memory_kb": memory_kb, "status": status}


def add_code_result(
    submission_id: int, question_id: int, passed: int, analysis: dict | None = None,
    skipped_reason: str | None = None, compiled: bool = True, compile_output: str | None = None,
    needs_review: bool = False, total: int = 4,
) -> float:
    """Cevaba bir CodeResult satırı yazar, cevabı ve kâğıdı puanlar. Verilen puanı döner."""
    ratio = passed / total
    fit = analysis["fit"] if analysis else {"time": None, "space": None, "combined": None}
    score = code_eval.calculate_score(
        CODE_POINTS, WEIGHT_TESTS, WEIGHT_COMPLEXITY, ratio, fit["combined"] or 0.0)
    measurements = {
        "version": 1, "code_hash": "x" * 64,
        "baseline": analysis["baseline"] if analysis else None,
        "points": analysis["points"] if analysis else [],
        "time": analysis["time"] if analysis else None,
        "space": analysis["space"] if analysis else None,
        "fit": fit, "score": score, "needs_review": needs_review, "skipped_reason": skipped_reason,
    }
    tests = [
        {"order": i + 1, "hidden": i >= 2, "status": "passed" if i < passed else "wrong_answer",
         "time_ms": 3.0, "memory_kb": 800, "message": None,
         "actual_output": "OK\n" if i < passed else "yanlış\n"}
        for i in range(total)
    ] if compiled and skipped_reason != "Boş cevap" else []
    with write_session() as session:
        answer = session.get(Answer, answer_id(submission_id, question_id))
        answer.code_results.append(CodeResult(
            compiled=compiled, compile_output=compile_output, passed=passed, total=total,
            time_complexity=analysis["time"]["complexity"] if analysis else None,
            space_complexity=analysis["space"]["complexity"] if analysis else None,
            measurements_json=json.dumps(measurements, ensure_ascii=False),
            tests_json=json.dumps(tests, ensure_ascii=False),
        ))
        answer.points_awarded = score["total"]
        answer.is_correct = passed == total
        submission = session.get(Submission, submission_id)
        submission.total_score = sum(a.points_awarded or 0.0 for a in submission.answers)
    return score["total"]


@dataclass
class CodeScenario:
    exam: CodeExam
    submissions: dict[str, int]    # öğrenci no → submission id
    points: dict[str, float]       # öğrenci no → verilen puan


def build_scenario() -> CodeScenario:
    """Yukarıdaki beş öğrenciyi hazırlar."""
    exam = create_code_exam()
    q = exam.code_id
    submissions = {
        "260101001": submit_code(exam, "260101001", "int main(void) { /* doğru çözüm */ return 0; }"),
        "260101002": submit_code(exam, "260101002", HALF),
        "260101003": submit_code(exam, "260101003", "int main(void) { /* belirsiz */ return 0; }"),
        "260101004": submit_code(exam, "260101004", WRONG),
        "260101005": submit_code(exam, "260101005", STARTER),
    }
    sid = submissions
    points = {
        "260101001": add_code_result(sid["260101001"], q, 4, measurement(
            "O(1)", "O(1)", 1.0, 1.0, points=[point(10, 7.0, 710), point(20, 7.5, 712), point(160, 8.0, 715)])),
        "260101002": add_code_result(sid["260101002"], q, 2, measurement(
            "O(log n)", "O(n)", 0.5, 0.5, points=[point(10, 9.0, 800), point(20, 12.5, 900)])),
        "260101003": add_code_result(sid["260101003"], q, 3, measurement(
            None, "O(1)", 0.5, 1.0, time_cause="insufficient", points=[point(10, 8.0, 705)]), needs_review=True),
        "260101004": add_code_result(sid["260101004"], q, 0, skipped_reason="Hiçbir test geçmedi"),
        "260101005": add_code_result(sid["260101005"], q, 0, skipped_reason="Boş cevap", compiled=False),
    }
    return CodeScenario(exam, submissions, points)
