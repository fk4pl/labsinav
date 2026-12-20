"""Kod sorusu testlerinin ortak parçaları: küçük bir kod sınavı, örnek C kodları, sahte ölçüm.

Soru: "n'yi oku, 2n'yi yaz." 4 test: 1 ve 2 görünür, HIDDEN_N ve 5 gizli.
"""

import threading
from dataclasses import dataclass

import pytest
from sqlalchemy import select

from evaluator.compiler import find_gcc
from scripts.seed import CLASS_A
from server.db.models import CodeQuestion, Exam, ExamQuestion, Question, QuestionOption, SchoolClass, TestCase
from server.db.session import get_session
from server.services import code_eval, exam_session
from shared.protocol import SaveAnswerRequest
from tests.result_helpers import IP, T0, student_id

needs_gcc = pytest.mark.skipif(find_gcc() is None, reason="gcc bulunamadı")

CODE_POINTS = 20.0
HIDDEN_N = 777123
STARTER = "#include <stdio.h>\nint main(void) {\n    return 0;\n}\n"


def program(body: str) -> str:
    return f'#include <stdio.h>\nint main(void) {{ int n; scanf("%d", &n); {body} }}\n'


CORRECT = program('printf("%d\\n", 2 * n); return 0;')
HALF = program('printf("%d\\n", n <= 2 ? 2 * n : 0); return 0;')      # 4 testin 2'si (görünürler)
WRONG = program('printf("0\\n"); return 0;')
BROKEN = "int main(void) { return 0 }"
LEAKY = program('printf("%d\\n", n); return n % 251;')                # girdiyi çıktıya ve çıkış koduna yazar
# Her çalıştırması ~0,4 sn süren program: ölçümü bütçe dolana kadar (saniyelerce) sürer.
SLOW = ('#include <stdio.h>\n#include <time.h>\nint main(void) { clock_t end = clock() + 4 * CLOCKS_PER_SEC / 10; '
        'while (clock() < end) {} printf("0\\n"); return 0; }\n')


@dataclass
class CodeExam:
    exam_id: int
    code_id: int
    mcq_id: int
    right_option: int


def create_code_exam(start: bool = True) -> CodeExam:
    """Bir kod sorusu (20 puan, %70 test + %30 karmaşıklık) ve bir test sorusu (10 puan)."""
    with get_session() as session:
        class_a = session.scalar(select(SchoolClass).where(SchoolClass.name == CLASS_A))
        code = Question(type="code", text="n'yi oku, 2n'yi yaz.", default_points=1)
        code.code_question = CodeQuestion(
            starter_code=STARTER, expected_time_complexity="O(1)", expected_space_complexity="O(1)",
            input_generator="int_n", sizes_json="[10, 20, 40, 80, 160]",
        )
        code.test_cases = [
            TestCase(input=f"{n}\n", expected_output=f"{2 * n}\n", is_hidden=i >= 2, order_index=i)
            for i, n in enumerate((1, 2, HIDDEN_N, 5))
        ]
        mcq = Question(type="mcq", text="2 + 2 = ?", default_points=1, options=[
            QuestionOption(text="4", is_correct=True, order_index=0),
            QuestionOption(text="5", is_correct=False, order_index=1),
        ])
        exam = Exam(title="Kod Testi", class_id=class_a.id, duration_minutes=20,
                    weight_tests=0.7, weight_complexity=0.3)
        exam.exam_questions = [
            ExamQuestion(question=code, points=CODE_POINTS, order_index=0),
            ExamQuestion(question=mcq, points=10, order_index=1),
        ]
        session.add(exam)
        session.flush()
        created = CodeExam(exam.id, code.id, mcq.id, mcq.options[0].id)
    if start:
        exam_session.start_exam(created.exam_id, T0)
    return created


def submit_code(exam: CodeExam, username: str, code: str) -> int:
    """Öğrenci kodunu kaydeder ve sınavı gönderir. submission id'sini döner."""
    student = student_id(username)
    request = SaveAnswerRequest(exam_id=exam.exam_id, question_id=exam.code_id, code=code)
    exam_session.save_answer(student, request, IP, T0)
    return exam_session.submit(student, exam.exam_id, IP, T0).submission_id


def fake_analysis(
    time: str | None = "O(1)", space: str | None = "O(1)", time_fit: float = 1.0, space_fit: float = 1.0,
    cause: str | None = None,
) -> dict:
    """complexity.analyze sonucu biçiminde hazır bir ölçüm. cause: zaman ölçülemediyse sebebi."""
    return {
        "baseline": {"time_ms": 6.0, "memory_kb": 700},
        "points": [{"n": 10, "time_ms": 7.0, "memory_kb": 710, "status": "ok"}],
        "time": {"complexity": time, "slope": 0.0, "valid_points": 0,
                 "note": "Açıklama" if cause else None, "cause": cause},
        "space": {"complexity": space, "slope": 0.0, "valid_points": 0, "note": None, "cause": None},
        "fit": {"time": time_fit, "space": space_fit, "combined": (time_fit + space_fit) / 2},
    }


class FakeAnalyze:
    """complexity.analyze yerine geçer: hızlıdır ve kaç kez ölçüldüğünü sayar."""

    def __init__(self, result: dict) -> None:
        self.result = result
        self.calls = 0

    def __call__(self, *args, **kwargs) -> dict:
        self.calls += 1
        return self.result


def patch_analyze(monkeypatch: pytest.MonkeyPatch, **analysis) -> FakeAnalyze:
    fake = FakeAnalyze(fake_analysis(**analysis))
    monkeypatch.setattr(code_eval.complexity, "analyze", fake)
    return fake


def signal_when_program_runs(monkeypatch: pytest.MonkeyPatch) -> threading.Event:
    """Gerçek ölçüm sürerken öğrencinin programı ilk kez başlatılırken işaretlenen Event."""
    code_eval.complexity.measure_baseline()   # önbelleğe alınsın; işaret öğrencinin programına ait olsun
    started = threading.Event()
    real_run = code_eval.complexity.run_program

    def run_program(*args, **kwargs):
        started.set()
        return real_run(*args, **kwargs)

    monkeypatch.setattr(code_eval.complexity, "run_program", run_program)
    return started
