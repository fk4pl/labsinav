"""FİNAL ortak sözleşmesi: yeni mesajlar, gizli test sızıntısı, config yardımcıları."""

from datetime import datetime, timezone
from typing import get_args

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from server.db.models import CodeQuestion, Exam, ExamQuestion, Question, TestCase, User
from server.db.session import get_session
from server.services import exam_session
from shared import config
from shared.protocol import (
    ComplexityLabel,
    MeasureCodeRequest,
    MeasurePoint,
    MeasureResult,
    MsgType,
    RunCodeRequest,
    RunResult,
    TestResultForStudent,
    decode,
    encode,
    parse_payload,
)

NOW = datetime(2026, 11, 5, 10, 0, tzinfo=timezone.utc)
HIDDEN_INPUT = "GIZLI_GIRDI_98765"
HIDDEN_OUTPUT = "GIZLI_CIKTI_43210"


def round_trip(msg_type: str, payload):
    return parse_payload(decode(encode(msg_type, payload, "x1")))


# --- protokol ---

@pytest.mark.parametrize("model", [RunCodeRequest, MeasureCodeRequest])
def test_code_requests_round_trip(model) -> None:
    result = round_trip(
        MsgType.RUN_CODE if model is RunCodeRequest else MsgType.MEASURE_CODE,
        model(exam_id=1, question_id=2, code="int main(){}"),
    )
    assert result == model(exam_id=1, question_id=2, code="int main(){}")


def test_code_request_rejects_too_long_code() -> None:
    with pytest.raises(ValidationError):
        RunCodeRequest(exam_id=1, question_id=2, code="x" * 100_001)


def test_run_result_round_trip() -> None:
    result = RunResult(
        question_id=5, compiled=True, passed=1, total=2,
        tests=[
            TestResultForStudent(order=1, hidden=False, status="passed", time_ms=3.1,
                                 input="1\n", expected_output="2\n", actual_output="2\n"),
            TestResultForStudent(order=2, hidden=True, status="wrong_answer", message="Yanlış"),
        ],
    )
    assert round_trip(MsgType.RUN_RESULT, result) == result


def test_measure_result_round_trip_with_float_fits() -> None:
    result = MeasureResult(
        question_id=5, compiled=True, time_complexity="O(n)", space_complexity=None,
        expected_time="O(n)", expected_space="O(1)", time_fit=1, space_fit=0.5,
        points=[MeasurePoint(n=1000, time_ms=14.2, memory_kb=790, status="ok")],
        note="Ölçüm yetersiz, eğitmen kontrol edecek.",
    )
    assert round_trip(MsgType.MEASURE_RESULT, result) == result


def test_hidden_test_cannot_carry_data() -> None:
    for field in ("input", "expected_output", "actual_output"):
        with pytest.raises(ValidationError):
            TestResultForStudent(order=1, hidden=True, status="passed", **{field: "x"})


def test_invalid_complexity_label_rejected() -> None:
    with pytest.raises(ValidationError):
        MeasureResult(question_id=1, compiled=True, time_complexity="O(n²)")
    with pytest.raises(ValidationError):
        MeasureResult(question_id=1, compiled=True, expected_space="O(n!)")


def test_invalid_test_status_rejected() -> None:
    with pytest.raises(ValidationError):
        TestResultForStudent(order=1, hidden=False, status="boom")


def test_visible_actual_output_limited_to_2000_chars() -> None:
    with pytest.raises(ValidationError):
        TestResultForStudent(order=1, hidden=False, status="passed", actual_output="a" * 2001)


# --- config ---

def test_protocol_labels_match_config() -> None:
    assert list(get_args(ComplexityLabel)) == config.COMPLEXITY_CLASSES
    assert set(config.SPACE_COMPLEXITY_CLASSES) <= set(config.COMPLEXITY_CLASSES)


def test_complexity_display() -> None:
    assert config.complexity_display("O(n^2)") == "O(n²)"
    assert config.complexity_display("O(n^3)") == "O(n³)"
    assert config.complexity_display("O(2^n)") == "O(2ⁿ)"
    assert config.complexity_display("O(n log n)") == "O(n log n)"


def test_config_basics() -> None:
    assert 1 <= config.EVAL_WORKERS <= 4
    assert config.TOOLS_DIR.name == "tools"
    assert set(config.INPUT_GENERATORS) == {"int_n", "array_n", "sorted_array_n", "string_n"}


# --- gizli test sızıntısı ---

def test_exam_start_never_contains_hidden_test_data(seeded_db) -> None:
    with get_session() as session:
        exam = session.scalar(select(Exam).where(Exam.status == "draft"))
        student = session.scalar(
            select(User).where(User.role == "student", User.class_id == exam.class_id)
        )
        exam_id, student_id = exam.id, student.id
        order = session.scalar(
            select(func.max(ExamQuestion.order_index)).where(ExamQuestion.exam_id == exam_id)
        )
        question = Question(type="code", text="Toplam", default_points=10)
        question.code_question = CodeQuestion(starter_code="int main(){}")
        question.test_cases = [
            TestCase(input="3 4\n", expected_output="7\n", is_hidden=False, order_index=0),
            TestCase(input=HIDDEN_INPUT, expected_output=HIDDEN_OUTPUT, is_hidden=True, order_index=1),
        ]
        session.add(question)
        session.flush()
        session.add(ExamQuestion(
            exam_id=exam_id, question_id=question.id, points=10, order_index=(order or 0) + 1
        ))
        question_id = question.id

    exam_session.start_exam(exam_id, NOW)
    start = exam_session.build_exam_start(exam_id, student_id, NOW)
    raw = encode("exam_start", start)

    assert HIDDEN_INPUT not in raw
    assert HIDDEN_OUTPUT not in raw
    code_q = next(q for q in start.exam.questions if q.id == question_id)
    assert [(t.input, t.expected_output) for t in code_q.sample_tests] == [("3 4\n", "7\n")]
