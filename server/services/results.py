"""Sonuçlar: sınav özeti, öğrenci listesi, öğrenci detayı ve soru analizi. (Sahibi: D)

Bu dosyadaki fonksiyonlar sadece OKUR (get_session). Puan değiştirmek için grading.py'ye bakın.
Arayüz ORM nesnesi değil, buradaki basit veri sınıflarını (dataclass) alır.

Tanımlar:
- Katılımcı: sınavı göndermiş (status = 'submitted') öğrenci.
- İstatistikler (ortalama, medyan, soru başarı oranı...) sadece PUANLANMIŞ kâğıtlardan
  hesaplanır. Puanlama gönderimden hemen sonra arka planda yapılır; birkaç saniye sürebilir.
- Boş: cevap satırı yok ya da şık seçilmemiş / metin yazılmamış. Kod sorusunda kod boşsa veya
  başlangıç koduyla aynıysa da boştur (puanlamadaki kuralla aynı).
- Kod raporu (FİNAL): bir kod cevabının en son CodeResult satırından (tests_json + measurements_json,
  biçim: docs/PROMPTLAR_FINAL.md K3) kurulur. Eğitmen gizli testleri de görür; bu bilgi öğrenciye gitmez.
- Doğru: is_correct = True (elle verilmiş kısmi puan 'yanlış' sayılır ama puanı korunur).
- Zamanlar UTC döner; arayüz yerel saate çevirir.
"""

import json
import statistics
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from server.db.models import Answer, CodeResult, Exam, ExamQuestion, Question, Submission, TestCase, User
from server.db.session import get_session
from server.services import code_eval
from server.services.code_eval import CodeEvaluation
from server.services.grading import MANUAL_TYPES
from server.services.question_bank import CodeDraft, TestCaseDraft
from shared import config

StudentStatus = Literal["submitted", "in_progress", "absent"]
STATUS_LABELS = {"submitted": "Gönderdi", "in_progress": "Devam ediyor", "absent": "Girmedi"}


class ResultsError(Exception):
    """message: kullanıcıya gösterilebilir Türkçe açıklama."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------------------
# Veri sınıfları
# ---------------------------------------------------------------------------

@dataclass
class ExamChoice:
    """Sınav seçici kutusundaki bir satır."""

    id: int
    title: str
    class_name: str
    status: str
    started_at: datetime | None


@dataclass
class ExamSummary:
    exam_id: int
    title: str
    class_name: str
    max_score: float            # sınavın tam puanı
    expected_count: int         # rapordaki öğrenci sayısı (güncel sınıf + sınav kâğıtları)
    participant_count: int      # gönderen öğrenci sayısı
    graded_count: int           # puanlanmış kâğıt sayısı
    current_class_count: int     # sınıfın bugün kayıtlı öğrenci sayısı
    average: float | None = None
    median: float | None = None
    highest: float | None = None
    lowest: float | None = None
    std_dev: float | None = None


@dataclass
class StudentResultRow:
    submission_id: int | None   # sınava girmeyenlerde None
    student_no: str
    full_name: str
    status: StudentStatus
    score: float | None         # puanlanmamışsa None
    correct: int
    wrong: int
    blank: int
    submitted_at: datetime | None
    auto_submitted: bool
    code_passed: int | None = None   # kod sorularında geçen test sayısı (kod sorusu yoksa / puanlanmadıysa None)
    code_total: int | None = None


@dataclass
class CodeTestReport:
    """Raporda bir test (gizliler dahil tam bilgi)."""

    order: int
    hidden: bool
    status: str                 # passed | wrong_answer | time_limit | memory_limit | runtime_error
    time_ms: float | None
    memory_kb: int | None
    message: str | None
    input: str | None           # test sonradan silinmişse None
    expected_output: str | None
    actual_output: str


@dataclass
class CodeMeasurePoint:
    n: int
    time_ms: float | None
    memory_kb: int | None
    status: str                 # ok | time_limit | runtime_error | memory_limit


@dataclass
class CodeReport:
    """Bir kod cevabının tek raporu: derleme, testler, karmaşıklık ve puan dökümü."""

    answer_id: int
    compiled: bool
    compile_output: str | None
    skipped_reason: str | None  # "Boş cevap", "Derlenmedi", "Hiçbir test geçmedi" ...
    passed: int
    total: int
    tests: list[CodeTestReport]
    expected_time: str | None
    expected_space: str | None
    time_complexity: str | None  # ölçülen (ASCII etiket); None = ölçülmedi / belirlenemedi
    space_complexity: str | None
    time_cause: str | None       # ölçülemediyse: program_error | insufficient
    space_cause: str | None
    time_note: str | None
    space_note: str | None
    time_slope: float | None     # log-log eğimi
    space_slope: float | None
    time_fit: float | None       # 1 / 0.5 / 0
    space_fit: float | None
    combined_fit: float | None   # puana giren uygunluk u
    points: list[CodeMeasurePoint]
    max_points: float            # sorunun sınavdaki puanı
    weight_tests: float
    weight_complexity: float
    test_ratio: float            # p = geçen / toplam
    test_part: float | None      # puan dökümü (ölçüm kaydı yoksa None)
    complexity_part: float | None
    total_points: float | None   # otomatik puanlamanın toplamı (elle verilen puan burada değil)
    needs_review: bool


@dataclass
class CodeQuestionStat:
    """Sınavdaki bir kod sorusunun sınıf geneli özeti (puanlanmış kâğıtlar, boş cevaplar hariç)."""

    order: int
    question_id: int
    text: str
    max_points: float
    sizes: list[int]             # ölçüm boyutları (boyut seçici için)
    expected_time: str | None
    expected_space: str | None
    answered: int                # cevaplayan (boş olmayan)
    evaluated: int               # kod değerlendirmesi bitmiş olanlar
    compiled_rate: float | None  # derlenenlerin oranı
    test_rate: float | None      # ortalama test geçme oranı
    correct: int                 # tüm testleri geçen
    average_points: float | None
    time_distribution: dict[str, int] = field(default_factory=dict)    # ASCII etiket → sayı
    space_distribution: dict[str, int] = field(default_factory=dict)
    time_fit_rate: float | None = None    # ölçülen ≤ beklenen olanların oranı
    space_fit_rate: float | None = None
    review_count: int = 0                 # "elle kontrol edin" işaretli


UNDETERMINED = "Belirlenemedi"   # ölçüldü ama karmaşıklık sınıflandırılamadı (dağılımda ayrı kova)


@dataclass
class CodeStudentRow:
    """Bir öğrencinin bir kod sorusundaki sonucu (Kod Analizi tablosu ve Excel için)."""

    submission_id: int
    answer_id: int | None
    student_no: str
    full_name: str
    is_blank: bool
    compiled: bool | None        # None = henüz değerlendirilmedi
    passed: int | None
    total: int | None
    time_complexity: str | None
    space_complexity: str | None
    expected_time: str | None
    expected_space: str | None
    time_fit: float | None
    space_fit: float | None
    time_ms_at_n: float | None   # seçilen boyuttaki süre (o boyuta ulaşılmadıysa None)
    memory_kb_at_n: int | None
    status_at_n: str | None
    test_points: float | None
    complexity_points: float | None
    points: float | None         # cevabın gerçek puanı (elle verildiyse o)
    is_manual: bool
    needs_review: bool
    skipped_reason: str | None


@dataclass
class AnswerDetail:
    """Öğrenci detayındaki bir soru."""

    order: int                  # 1'den başlar
    question_id: int
    question_type: str
    question_text: str
    given: str                  # öğrencinin cevabı ("" = boş)
    expected: str               # doğru cevap(lar)
    max_points: float
    points: float | None
    is_correct: bool | None
    is_blank: bool
    is_manual: bool
    answer_id: int | None       # cevap satırı yoksa None
    can_edit: bool              # puanı elle değiştirilebilir mi
    code_report: CodeReport | None = None   # sadece değerlendirilmiş kod cevaplarında


@dataclass
class StudentDetail:
    submission_id: int
    student_no: str
    full_name: str
    exam_title: str
    status: StudentStatus
    score: float | None
    max_score: float
    submitted_at: datetime | None
    auto_submitted: bool
    answers: list[AnswerDetail]


@dataclass
class OptionStat:
    letter: str
    text: str
    is_correct: bool
    count: int


@dataclass
class QuestionStat:
    order: int
    question_id: int
    question_type: str
    text: str
    max_points: float
    correct: int
    wrong: int
    blank: int
    correct_rate: float | None   # 0..1, doğru yapanların oranı
    average_rate: float | None   # 0..1, ortalama puan / tam puan (kısmi puanlar dahil)
    options: list[OptionStat] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Sınav listesi ve özet
# ---------------------------------------------------------------------------

def list_exams() -> list[ExamChoice]:
    """Başlamış veya bitmiş sınavlar, en yenisi başta."""
    with get_session() as session:
        exams = session.scalars(
            select(Exam).where(Exam.status != "draft").order_by(Exam.started_at.desc(), Exam.id.desc())
        )
        return [
            ExamChoice(e.id, e.title, _class_name(e), e.status, e.started_at) for e in exams
        ]


# ÖZELLİK: Sınıf bazlı rapor — Sınavın sınıf özetini (ortalama, en yüksek, katılım) hesaplar.
def exam_summary(exam_id: int) -> ExamSummary:
    with get_session() as session:
        exam = _get_exam(session, exam_id)
        all_submissions = _load_submissions(session, exam_id)
        submissions = _submitted(all_submissions)
        class_students = _class_students(session, exam)
        # Öğrenci listesi de aynı birleşimi gösterir: mevcut üyeler ve bu sınava katılanlar.
        report_ids = {student.id for student in class_students} | {s.student_id for s in all_submissions}
        scores = [s.total_score for s in submissions if _is_graded(s)]
        summary = ExamSummary(
            exam_id=exam.id,
            title=exam.title,
            class_name=_class_name(exam),
            max_score=_max_score(exam),
            expected_count=len(report_ids),
            current_class_count=len(class_students),
            participant_count=len(submissions),
            graded_count=len(scores),
        )
        if scores:
            summary.average = statistics.fmean(scores)
            summary.median = statistics.median(scores)
            summary.highest = max(scores)
            summary.lowest = min(scores)
            # Sınıfın tamamına bakıyoruz (örneklem değil) → popülasyon standart sapması
            summary.std_dev = statistics.pstdev(scores)
        return summary


# ---------------------------------------------------------------------------
# Öğrenci listesi ve detay
# ---------------------------------------------------------------------------

# ÖZELLİK: Sınıf bazlı rapor — Sınıftaki her öğrencinin sonuç satırını (girmeyenler dahil) döner.
def student_results(exam_id: int) -> list[StudentResultRow]:
    """Güncel sınıf ve sınav kâğıtlarının birleşimi, öğrenci no sırasıyla."""
    with get_session() as session:
        exam = _get_exam(session, exam_id)
        question_ids = [eq.question_id for eq in exam.exam_questions]
        code_ids = {eq.question_id for eq in exam.exam_questions if eq.question.type == "code"}
        submissions = _load_submissions(session, exam_id, with_code=bool(code_ids))
        by_student = {s.student_id: s for s in submissions}
        rows = [_row_for_submission(s, question_ids, code_ids) for s in by_student.values()]
        rows += [
            _absent_row(student) for student in _class_students(session, exam)
            if student.id not in by_student
        ]
        return sorted(rows, key=lambda r: r.student_no)


def _row_for_submission(
    submission: Submission, question_ids: list[int], code_ids: set[int]
) -> StudentResultRow:
    answers = {a.question_id: a for a in submission.answers}
    correct = wrong = blank = 0
    for question_id in question_ids:
        answer = answers.get(question_id)
        if answer is None or is_blank(answer):
            blank += 1
        elif answer.points_awarded is None:
            continue  # değerlendirilmemiş cevap yanlış sayılmaz
        elif answer.is_correct:
            correct += 1
        else:
            wrong += 1
    code_passed, code_total = _code_test_counts([answers[q] for q in code_ids if q in answers])
    return StudentResultRow(
        submission_id=submission.id,
        student_no=submission.student.username,
        full_name=submission.student.full_name,
        status=submission.status,  # type: ignore[arg-type]
        score=submission.total_score if _is_graded(submission) else None,
        correct=correct, wrong=wrong, blank=blank,
        submitted_at=submission.submitted_at,
        auto_submitted=submission.auto_submitted,
        code_passed=code_passed, code_total=code_total,
    )


def _code_test_counts(code_answers: list[Answer]) -> tuple[int | None, int | None]:
    """Kod sorularında toplam geçen / toplam test. Hiçbir kod cevabı değerlendirilmediyse (None, None)."""
    latest = [r for r in (_latest_result(a) for a in code_answers) if r is not None]
    if not latest:
        return None, None
    return sum(r.passed for r in latest), sum(r.total for r in latest)


def _absent_row(student: User) -> StudentResultRow:
    return StudentResultRow(
        submission_id=None, student_no=student.username, full_name=student.full_name,
        status="absent", score=None, correct=0, wrong=0, blank=0,
        submitted_at=None, auto_submitted=False,
    )


def student_detail(submission_id: int) -> StudentDetail:
    """Bir öğrencinin kâğıdı: her soru, verdiği cevap, doğru cevap, aldığı puan."""
    with get_session() as session:
        submission = session.get(Submission, submission_id)
        if submission is None:
            raise ResultsError("Gönderim bulunamadı.")
        exam = submission.exam
        answers = {a.question_id: a for a in submission.answers}
        details = [
            _answer_detail(i + 1, eq, answers.get(eq.question_id), submission.status, exam)
            for i, eq in enumerate(exam.exam_questions)
        ]
        return StudentDetail(
            submission_id=submission.id,
            student_no=submission.student.username,
            full_name=submission.student.full_name,
            exam_title=exam.title,
            status=submission.status,  # type: ignore[arg-type]
            score=submission.total_score if _is_graded(submission) else None,
            max_score=_max_score(exam),
            submitted_at=submission.submitted_at,
            auto_submitted=submission.auto_submitted,
            answers=details,
        )


def _answer_detail(
    order: int, exam_question: ExamQuestion, answer: Answer | None, status: str, exam: Exam
) -> AnswerDetail:
    question = exam_question.question
    report = _build_report(answer, exam, exam_question.points) if answer is not None else None
    return AnswerDetail(
        order=order,
        question_id=question.id,
        question_type=question.type,
        question_text=question.text,
        given=_given_text(question, answer),
        expected=_expected_text(question),
        max_points=exam_question.points,
        points=answer.points_awarded if answer else None,
        is_correct=answer.is_correct if answer else None,
        is_blank=answer is None or is_blank(answer),
        is_manual=bool(answer and answer.is_manual),
        answer_id=answer.id if answer else None,
        can_edit=answer is not None and status == "submitted" and question.type in MANUAL_TYPES,
        code_report=report,
    )


def _given_text(question: Question, answer: Answer | None) -> str:
    if answer is None:
        return ""
    if question.type == "mcq":
        for index, option in enumerate(question.options):
            if option.id == answer.selected_option_id:
                return f"{option_letter(index)}) {option.text}"
        return ""
    if question.type == "classic":
        return (answer.text_answer or "").strip()
    return answer.code or ""


def _expected_text(question: Question) -> str:
    if question.type == "mcq":
        return " / ".join(
            f"{option_letter(i)}) {o.text}" for i, o in enumerate(question.options) if o.is_correct
        )
    if question.type == "classic":
        return " / ".join(a.answer for a in question.accepted_answers)
    return "Testler ve karmaşıklık ölçümüyle değerlendirilir"


# ---------------------------------------------------------------------------
# Soru analizi
# ---------------------------------------------------------------------------

def question_stats(exam_id: int) -> list[QuestionStat]:
    """Her sorunun doğru yapılma oranı; test sorularında şıkların kaç kez seçildiği.

    Sadece puanlanmış kâğıtlar hesaba katılır.
    """
    with get_session() as session:
        exam = _get_exam(session, exam_id)
        graded = [s for s in _submitted(_load_submissions(session, exam_id)) if _is_graded(s)]
        answer_maps = [{a.question_id: a for a in s.answers} for s in graded]
        return [
            _question_stat(i + 1, eq, [m.get(eq.question_id) for m in answer_maps])
            for i, eq in enumerate(exam.exam_questions)
        ]


def _question_stat(order: int, exam_question: ExamQuestion, answers: list[Answer | None]) -> QuestionStat:
    question = exam_question.question
    filled = [a for a in answers if a is not None and not is_blank(a)]
    correct = sum(1 for a in filled if a.is_correct)
    count = len(answers)
    total_points = sum(a.points_awarded or 0.0 for a in filled)
    full = exam_question.points
    return QuestionStat(
        order=order,
        question_id=question.id,
        question_type=question.type,
        text=question.text,
        max_points=full,
        correct=correct,
        wrong=len(filled) - correct,
        blank=count - len(filled),
        correct_rate=correct / count if count else None,
        average_rate=total_points / (full * count) if count and full > 0 else None,
        options=_option_stats(question, filled) if question.type == "mcq" else [],
    )


def _option_stats(question: Question, answers: list[Answer]) -> list[OptionStat]:
    return [
        OptionStat(
            letter=option_letter(i),
            text=option.text,
            is_correct=option.is_correct,
            count=sum(1 for a in answers if a.selected_option_id == option.id),
        )
        for i, option in enumerate(question.options)
    ]


# ---------------------------------------------------------------------------
# Kod soruları (FİNAL): tek rapor, sınıf özeti, öğrenci karşılaştırma tablosu
# ---------------------------------------------------------------------------

# ÖZELLİK: Kod raporu — Bir kod cevabı için test, ölçüm ve puan raporunu hazırlar.
def code_report(answer_id: int) -> CodeReport | None:
    """Kod cevabının raporu. Cevap henüz değerlendirilmediyse (veya kod sorusu değilse) None."""
    with get_session() as session:
        answer = session.get(Answer, answer_id)
        if answer is None:
            raise ResultsError("Cevap bulunamadı.")
        exam = answer.submission.exam
        exam_question = _exam_question(exam, answer.question_id)
        return _build_report(answer, exam, exam_question.points if exam_question else 0.0)


# ÖZELLİK: Sınıf bazlı rapor — Kod sorularının sınıf genelindeki karmaşıklık dağılımı.
def code_question_stats(exam_id: int) -> list[CodeQuestionStat]:
    """Sınavdaki her kod sorusu için sınıf özeti. Kod sorusu yoksa boş liste.

    Sadece puanlanmış kâğıtlar ve boş olmayan cevaplar sayılır.
    """
    with get_session() as session:
        exam = _get_exam(session, exam_id)
        return [
            _code_stat(i + 1, eq, _graded_code_answers(session, exam_id, eq.question_id))
            for i, eq in enumerate(exam.exam_questions) if eq.question.type == "code"
        ]


def code_student_rows(exam_id: int, question_id: int, n: int | None = None) -> list[CodeStudentRow]:
    """Bir kod sorusunda gönderen her öğrencinin sonucu, öğrenci no sırasıyla.

    n verilirse o boyuttaki süre ve bellek de doldurulur (o boyuta ulaşılmadıysa None).
    """
    with get_session() as session:
        exam = _get_exam(session, exam_id)
        exam_question = _exam_question(exam, question_id)
        if exam_question is None or exam_question.question.type != "code":
            raise ResultsError("Bu sınavda böyle bir kod sorusu yok.")
        rows = []
        for submission in _submitted(_load_submissions(session, exam_id, with_code=True)):
            answer = next((a for a in submission.answers if a.question_id == question_id), None)
            rows.append(_code_student_row(submission, answer, exam_question.question, n))
        return sorted(rows, key=lambda r: r.student_no)


def _graded_code_answers(session: Session, exam_id: int, question_id: int) -> list[Answer]:
    return list(session.scalars(
        select(Answer).join(Submission)
        .where(Submission.exam_id == exam_id, Submission.status == "submitted",
               Submission.total_score.is_not(None), Answer.question_id == question_id,
               ~Submission.answers.any(Answer.points_awarded.is_(None) & Answer.is_manual.is_(False)))
        .options(selectinload(Answer.code_results))
    ))


def _code_stat(order: int, exam_question: ExamQuestion, answers: list[Answer]) -> CodeQuestionStat:
    question = exam_question.question
    info = question.code_question
    answered = [a for a in answers if not is_blank(a)]
    evaluated = [(r, _measurements(r)) for r in (_latest_result(a) for a in answered) if r is not None]
    count = len(evaluated)
    return CodeQuestionStat(
        order=order,
        question_id=question.id,
        text=question.text,
        max_points=exam_question.points,
        sizes=json.loads(info.sizes_json) if info and info.sizes_json else [],
        expected_time=info.expected_time_complexity if info else None,
        expected_space=info.expected_space_complexity if info else None,
        answered=len(answered),
        evaluated=count,
        compiled_rate=sum(1 for r, _ in evaluated if r.compiled) / count if count else None,
        test_rate=sum(r.passed / r.total if r.total else 0.0 for r, _ in evaluated) / count if count else None,
        correct=sum(1 for result, _ in evaluated if result.total > 0 and result.passed == result.total),
        average_points=statistics.fmean(a.points_awarded or 0.0 for a in answered) if answered else None,
        time_distribution=_distribution([m.get("time") for _, m in evaluated], config.COMPLEXITY_CLASSES),
        space_distribution=_distribution([m.get("space") for _, m in evaluated], config.SPACE_COMPLEXITY_CLASSES),
        time_fit_rate=_fit_rate([(m.get("fit") or {}).get("time") for _, m in evaluated]),
        space_fit_rate=_fit_rate([(m.get("fit") or {}).get("space") for _, m in evaluated]),
        review_count=sum(1 for _, m in evaluated if m.get("needs_review")),
    )


def _distribution(parts: list[dict | None], order: list[str]) -> dict[str, int]:
    """{karmaşıklık etiketi: kişi sayısı}; küçükten büyüğe sıralı, 'Belirlenemedi' en sonda.
    Ölçülmemiş (part None: derlenmedi / hiçbir test geçmedi) cevaplar dağılıma girmez."""
    labels = [(part.get("complexity") or UNDETERMINED) for part in parts if part is not None]
    counts = {label: labels.count(label) for label in order if label in labels}
    if UNDETERMINED in labels:
        counts[UNDETERMINED] = labels.count(UNDETERMINED)
    return counts


def _fit_rate(fits: list[float | None]) -> float | None:
    """Uygunluğu hesaplanmış cevaplardan, ölçülen ≤ beklenen (uygunluk = 1) olanların oranı."""
    known = [f for f in fits if f is not None]
    return sum(1 for f in known if f == 1) / len(known) if known else None


def _code_student_row(
    submission: Submission, answer: Answer | None, question: Question, n: int | None
) -> CodeStudentRow:
    info = question.code_question
    result = _latest_result(answer) if answer is not None else None
    measurements = _measurements(result)
    time_part, space_part = measurements.get("time") or {}, measurements.get("space") or {}
    fit, score = measurements.get("fit") or {}, measurements.get("score") or {}
    point = next((p for p in measurements.get("points", []) if p["n"] == n), None) if n is not None else None
    return CodeStudentRow(
        submission_id=submission.id,
        answer_id=answer.id if answer else None,
        student_no=submission.student.username,
        full_name=submission.student.full_name,
        is_blank=answer is None or is_blank(answer),
        compiled=result.compiled if result else None,
        passed=result.passed if result else None,
        total=result.total if result else None,
        time_complexity=time_part.get("complexity"),
        space_complexity=space_part.get("complexity"),
        expected_time=info.expected_time_complexity if info else None,
        expected_space=info.expected_space_complexity if info else None,
        time_fit=fit.get("time"),
        space_fit=fit.get("space"),
        time_ms_at_n=point.get("time_ms") if point else None,
        memory_kb_at_n=point.get("memory_kb") if point else None,
        status_at_n=point.get("status") if point else None,
        test_points=score.get("test_part"),
        complexity_points=score.get("complexity_part"),
        points=answer.points_awarded if answer else None,
        is_manual=bool(answer and answer.is_manual),
        needs_review=bool(measurements.get("needs_review")),
        skipped_reason=measurements.get("skipped_reason"),
    )


def _build_report(answer: Answer, exam: Exam, max_points: float) -> CodeReport | None:
    """Cevabın en son CodeResult satırından rapor kurar; yoksa None."""
    question = answer.question
    result = _latest_result(answer) if question.type == "code" else None
    if result is None:
        return None
    info = question.code_question
    return _make_report(
        answer_id=answer.id, result=result, measurements=_measurements(result),
        tests=_report_tests(json.loads(result.tests_json) if result.tests_json else [], question.test_cases),
        expected=(info.expected_time_complexity, info.expected_space_complexity) if info else (None, None),
        max_points=max_points, weights=(exam.weight_tests, exam.weight_complexity),
    )


def reference_report(draft: CodeDraft, evaluation: CodeEvaluation) -> CodeReport:
    """Referans çözüm denemesinin raporu (code_eval.evaluate_reference). Kaydedilmiş bir cevap yoktur."""
    return _make_report(
        answer_id=0, result=evaluation, measurements=evaluation.measurements,
        tests=_report_tests(evaluation.tests, draft.test_cases),
        expected=(draft.expected_time, draft.expected_space), max_points=100, weights=(0.7, 0.3),
    )


def _make_report(
    answer_id: int, result: CodeResult | CodeEvaluation, measurements: dict, tests: list[CodeTestReport],
    expected: tuple[str | None, str | None], max_points: float, weights: tuple[float, float],
) -> CodeReport:
    time_part, space_part = measurements.get("time") or {}, measurements.get("space") or {}
    fit, score = measurements.get("fit") or {}, measurements.get("score") or {}
    return CodeReport(
        answer_id=answer_id,
        compiled=result.compiled,
        compile_output=result.compile_output,
        skipped_reason=measurements.get("skipped_reason"),
        passed=result.passed, total=result.total,
        tests=tests,
        expected_time=expected[0], expected_space=expected[1],
        time_complexity=time_part.get("complexity"), space_complexity=space_part.get("complexity"),
        time_cause=time_part.get("cause"), space_cause=space_part.get("cause"),
        time_note=time_part.get("note"), space_note=space_part.get("note"),
        time_slope=time_part.get("slope"), space_slope=space_part.get("slope"),
        time_fit=fit.get("time"), space_fit=fit.get("space"), combined_fit=fit.get("combined"),
        points=[
            CodeMeasurePoint(p["n"], p.get("time_ms"), p.get("memory_kb"), p.get("status", "ok"))
            for p in measurements.get("points", [])
        ],
        max_points=max_points,
        weight_tests=weights[0], weight_complexity=weights[1],
        test_ratio=score.get("test_ratio", result.passed / result.total if result.total else 0.0),
        test_part=score.get("test_part"), complexity_part=score.get("complexity_part"),
        total_points=score.get("total"),
        needs_review=bool(measurements.get("needs_review")),
    )


def _report_tests(saved: list[dict], cases: list[TestCase] | list[TestCaseDraft]) -> list[CodeTestReport]:
    """tests_json'daki sonuçlar + sorunun test case'leri (girdi/beklenen çıktı; test sırası 1'den başlar)."""
    reports = []
    for test in saved:
        case = cases[test["order"] - 1] if 0 < test["order"] <= len(cases) else None
        reports.append(CodeTestReport(
            order=test["order"], hidden=test.get("hidden", False), status=test["status"],
            time_ms=test.get("time_ms"), memory_kb=test.get("memory_kb"), message=test.get("message"),
            input=case.input if case else None,
            expected_output=case.expected_output if case else None,
            actual_output=test.get("actual_output") or "",
        ))
    return reports


def _latest_result(answer: Answer) -> CodeResult | None:
    """Cevabın güncel sonucu = en son (created_at) CodeResult satırı (K3)."""
    return max(answer.code_results, key=lambda r: (r.created_at, r.id), default=None)


def _measurements(result: CodeResult | None) -> dict:
    return json.loads(result.measurements_json) if result is not None and result.measurements_json else {}


def _starter_code(question: Question) -> str:
    info = question.code_question
    return (info.starter_code if info else None) or ""


def _exam_question(exam: Exam, question_id: int) -> ExamQuestion | None:
    return next((eq for eq in exam.exam_questions if eq.question_id == question_id), None)


# ---------------------------------------------------------------------------
# Küçük yardımcılar
# ---------------------------------------------------------------------------

def is_blank(answer: Answer) -> bool:
    """Öğrenci bu soruya hiçbir şey yazmamış / seçmemiş mi? (Kodda: boş veya başlangıç koduyla aynı)"""
    if answer.question.type == "code":
        return code_eval.is_blank_code(answer.code, _starter_code(answer.question))
    return (
        answer.selected_option_id is None
        and not (answer.text_answer or "").strip()
        and not (answer.code or "").strip()
    )


def option_letter(index: int) -> str:
    """0 → 'A', 1 → 'B', ..."""
    return chr(ord("A") + index)


def _get_exam(session: Session, exam_id: int) -> Exam:
    exam = session.get(Exam, exam_id)
    if exam is None:
        raise ResultsError("Sınav bulunamadı.")
    return exam


def _class_name(exam: Exam) -> str:
    return exam.school_class.name if exam.school_class else "—"


def _max_score(exam: Exam) -> float:
    return sum(eq.points for eq in exam.exam_questions)


def _class_students(session: Session, exam: Exam) -> list[User]:
    if exam.class_id is None:
        return []
    return list(session.scalars(
        select(User).where(User.class_id == exam.class_id, User.role == "student")
    ))


def _load_submissions(session: Session, exam_id: int, with_code: bool = False) -> list[Submission]:
    """Sınavın tüm kâğıtları; cevaplar ve öğrenci tek seferde yüklenir (az sorgu).
    with_code: kod sonuçları (CodeResult satırları) da yüklenir."""
    answers = selectinload(Submission.answers)
    if with_code:
        answers = answers.selectinload(Answer.code_results)
    return list(session.scalars(
        select(Submission)
        .where(Submission.exam_id == exam_id)
        .options(answers, selectinload(Submission.student))
    ))


def _is_graded(submission: Submission) -> bool:
    return submission.total_score is not None and all(
        answer.points_awarded is not None or answer.is_manual for answer in submission.answers
    )


def _submitted(submissions: list[Submission]) -> list[Submission]:
    return [s for s in submissions if s.status == "submitted"]
