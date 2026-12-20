"""Puanlama: mcq, classic ve code soruların puanlanması, elle puan verme. (Sahibi: D)

Sunucu, bir sınav gönderildiğinde (öğrenci "Gönder"e bastığında, süre dolduğunda veya
eğitmen sınavı durdurduğunda) her submission için grade_submission() fonksiyonunu ayrı
bir thread'de çağırır. Hata fırlatırsak gönderim bozulmaz, sadece sunucu loguna yazılır.

Puanlama kuralları:
- mcq: seçilen şık doğruysa sorunun puanı, değilse 0.
- classic: cevap normalize edilir, kabul edilen cevaplardan biriyle eşleşirse tam puan.
- code: testler + karmaşıklık, server/services/code_eval.py hesaplar (K8 formülü). Değerlendirilemezse
  (ör. sunucuda gcc yok) puan boş kalır (points_awarded = None); sunucu sonraki açılışta tekrar dener.
- Sorunun puanı exam_questions.points'ten gelir (sorunun varsayılan puanından değil).
- Eğitmenin elle verdiği puan (answers.is_manual = True) otomatik puanlamada KORUNUR.

Kod değerlendirmesi saniyeler sürer, bu yüzden grade_submission üç adımda çalışır:
  (a) kod cevaplarını oku → (b) KİLİTSİZ değerlendir → (c) yazma kilidiyle bütün puanları yaz.

Boş bırakılan soru için answers satırı hiç olmayabilir; bu durumda puan 0 sayılır.
"""

import json
import logging
import unicodedata
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from evaluator.compiler import CompilerMissingError
from evaluator.runner import EvaluationCancelled
from server.db.models import Answer, CodeResult, ExamQuestion, Question, Submission
from server.db.session import get_session, write_session
from server.services import code_eval
from server.services.code_eval import CodeEvaluation
from server.services.question_bank import turkish_lower

logger = logging.getLogger(__name__)

# Cevabın sonundaki bu işaretler yok sayılır ("İstanbul." == "istanbul")
TRAILING_PUNCTUATION = ".,;:!?…"

# Puanı elle değiştirilebilen soru tipleri (mcq her zaman otomatik puanlanır)
MANUAL_TYPES = {"classic", "code"}


class GradingError(Exception):
    """Puanlama kuralı ihlal edildi. message: kullanıcıya gösterilebilir Türkçe açıklama."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------------------
# Cevap karşılaştırma
# ---------------------------------------------------------------------------

# ÖZELLİK: Cevap normalleştirme — Klasik cevabı karşılaştırmadan önce sadeleştirir (boşluk, harf, Türkçe İ/ı, noktalama).
def normalize_answer(text: str | None) -> str:
    """Klasik cevabı karşılaştırmaya hazırlar.

    '  İSTANBUL.  ' → 'istanbul',  'Bağlı   Liste' → 'bağlı liste'
    """
    if not text:
        return ""
    # Aynı harf iki farklı şekilde kodlanabilir (ör. 'İ' tek karakter ya da 'I' + nokta);
    # NFC hepsini tek biçime getirir.
    text = unicodedata.normalize("NFC", text)
    text = turkish_lower(text)
    text = " ".join(text.split())  # baş/son boşluklar + çoklu boşluk, sekme, satır sonu
    return text.rstrip(TRAILING_PUNCTUATION).rstrip()


# ÖZELLİK: Puanlama — Çoktan seçmeli ve klasik cevabın doğru olup olmadığına karar verir.
def is_answer_correct(question: Question, answer: Answer) -> bool | None:
    """Test veya klasik cevap doğru mu? (Kod cevabını code_eval değerlendirir; burada None döner.)"""
    if question.type == "mcq":
        return any(o.id == answer.selected_option_id and o.is_correct for o in question.options)
    if question.type == "classic":
        given = normalize_answer(answer.text_answer)
        accepted = {normalize_answer(a.answer) for a in question.accepted_answers}
        return given != "" and given in accepted
    return None


# ---------------------------------------------------------------------------
# Puanlama
# ---------------------------------------------------------------------------

# ÖZELLİK: Puanlama — Gönderilen kâğıdın tüm cevaplarını puanlar ve toplam puanı yazar.
def grade_submission(submission_id: int) -> bool:
    """Gönderilmiş bir sınavın cevaplarını puanlar ve total_score'u yazar.

    Aynı submission için birden çok kez çağrılabilir. Elle puanlanmış cevaplara dokunulmaz.
    Kod sorusu varsa saniyeler sürebilir. Sunucu kapanırsa EvaluationCancelled fırlar ve hiçbir
    şey yazılmaz; kâğıt sonraki açılışta puanlanır.
    """
    with get_session() as session:
        submission = _get_submitted(session, submission_id)
        jobs = _code_jobs(session, submission)
    evaluations = {job.answer_id: _evaluate(job) for job in jobs}   # uzun iş: kilit YOK
    with write_session() as session:
        submission = _get_submitted(session, submission_id)
        points = _question_points(session, submission.exam_id)
        for answer in submission.answers:
            evaluation = evaluations.get(answer.id)
            if evaluation is not None:
                answer.code_results.append(_to_code_result(evaluation))
            if answer.is_manual:   # değerlendirme sürerken de elle puan verilmiş olabilir
                continue
            if answer.question.type == "code":
                if answer.id not in evaluations:   # bu sırada elle puanı geri alındı; puanına dokunma
                    continue
                # Geçici değerlendirme hatası önceki geçerli puanı silmemeli.
                if evaluation is not None:
                    answer.points_awarded = evaluation.points
                    answer.is_correct = evaluation.is_correct
            else:
                _grade_answer(answer, points.get(answer.question_id, 0.0))
        submission.total_score = _total_score(submission)
    return all(evaluation is not None for evaluation in evaluations.values())


def _get_submitted(session: Session, submission_id: int) -> Submission:
    submission = session.get(Submission, submission_id)
    if submission is None:
        raise GradingError("Gönderim bulunamadı.")
    if submission.status != "submitted":
        raise GradingError("Öğrenci sınavı henüz göndermedi; puanlanamaz.")
    return submission


def _grade_answer(answer: Answer, full_points: float) -> None:
    """Test veya klasik cevabı otomatik puanlar (is_correct ve points_awarded alanlarını yazar)."""
    answer.is_correct = is_answer_correct(answer.question, answer)
    answer.points_awarded = full_points if answer.is_correct else 0.0


# ---------------------------------------------------------------------------
# Kod cevapları
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class _CodeJob:
    """Değerlendirilecek bir kod cevabı (veri tabanı oturumu kapandıktan sonra kullanılır)."""

    answer_id: int
    question_id: int
    code: str | None
    full_points: float
    weight_tests: float
    weight_complexity: float


def _code_jobs(session: Session, submission: Submission) -> list[_CodeJob]:
    """Kâğıttaki, elle puanlanmamış kod cevapları."""
    exam = submission.exam
    points = _question_points(session, exam.id)
    jobs = []
    for answer in submission.answers:
        if answer.question.type != "code" or answer.is_manual:
            continue
        _reuse_old_measurement(session, answer)
        jobs.append(_CodeJob(
            answer_id=answer.id, question_id=answer.question_id, code=answer.code,
            full_points=points.get(answer.question_id, 0.0),
            weight_tests=exam.weight_tests, weight_complexity=exam.weight_complexity,
        ))
    return jobs


def _reuse_old_measurement(session: Session, answer: Answer) -> None:
    """Aynı kod daha önce ölçülüp kaydedildiyse ölçümü önbelleğe koyar; yeniden puanlama hızlı olur."""
    last = _last_code_result(session, answer.id)
    if last is None or not last.measurements_json:
        return
    saved = json.loads(last.measurements_json)
    if saved["time"] is not None and saved["code_hash"] == code_eval.code_hash(answer.code or ""):
        analysis = {key: saved[key] for key in ("baseline", "points", "time", "space", "fit")}
        code_eval.remember_measurement(answer.question_id, saved["code_hash"], analysis)


def _last_code_result(session: Session, answer_id: int) -> CodeResult | None:
    """Cevabın güncel sonucu = en son eklenen satır (K3)."""
    return session.scalar(
        select(CodeResult).where(CodeResult.answer_id == answer_id)
        .order_by(CodeResult.created_at.desc(), CodeResult.id.desc()).limit(1)
    )


def _evaluate(job: _CodeJob) -> CodeEvaluation | None:
    """Kod cevabını değerlendirir. Değerlendirilemezse loglar ve None döner: diğer sorular yine puanlansın."""
    try:
        spec = code_eval.load_spec(job.question_id)
        return code_eval.evaluate_for_grading(
            spec, job.code, job.full_points, job.weight_tests, job.weight_complexity
        )
    except EvaluationCancelled:
        raise
    except CompilerMissingError:
        logger.warning("gcc bulunamadı; kod cevabı %s puanlanamadı", job.answer_id)
    except Exception:
        logger.exception("Kod cevabı %s değerlendirilemedi", job.answer_id)
    return None


def _to_code_result(evaluation: CodeEvaluation) -> CodeResult:
    measurements = evaluation.measurements
    return CodeResult(
        compiled=evaluation.compiled, compile_output=evaluation.compile_output,
        passed=evaluation.passed, total=evaluation.total,
        time_complexity=measurements["time"]["complexity"] if measurements["time"] else None,
        space_complexity=measurements["space"]["complexity"] if measurements["space"] else None,
        measurements_json=json.dumps(measurements, ensure_ascii=False),
        tests_json=json.dumps(evaluation.tests, ensure_ascii=False),
    )


# ---------------------------------------------------------------------------
# Yeniden puanlama ve yarım kalan kâğıtlar
# ---------------------------------------------------------------------------


# ÖZELLİK: Puanlama — Sınavın tüm kâğıtlarını yeniden puanlar (elle verilen puanlara dokunmaz).
def regrade_exam(exam_id: int) -> int:
    """Sınavın gönderilmiş tüm kâğıtlarını yeniden puanlar. Kaç kâğıt puanlandığını döner.

    Her kâğıt ayrı bir yazma işleminde puanlanır; böylece kilit uzun süre tutulmaz.
    Elle verilmiş puanlar korunur.
    """
    with get_session() as session:
        submission_ids = list(session.scalars(
            select(Submission.id).where(
                Submission.exam_id == exam_id, Submission.status == "submitted"
            )
        ))
    failed = sum(not grade_submission(submission_id) for submission_id in submission_ids)
    if failed:
        raise GradingError(f"{failed} kâğıt tam değerlendirilemedi. Önceki puanlar korundu; "
                           "değerlendirici çalıştığında tekrar deneyin.")
    return len(submission_ids)


def ungraded_submission_ids() -> list[int]:
    """Gönderilmiş ama puanlaması tamamlanmamış kâğıtlar: total_score boş VEYA elle puanlanmamış
    bir cevabın otomatik puanı boş.

    Sunucu açılışta bunları puanlar: uygulama, gönderimden hemen sonra (puanlama bitmeden) kapanmış
    veya gcc bulunamamış olabilir. İkinci şart gereklidir: kod puanlaması yarım kalmışken eğitmen başka
    bir cevaba elle puan verirse total_score dolar.
    """
    has_ungraded_answer = Submission.answers.any(
        Answer.points_awarded.is_(None) & Answer.is_manual.is_(False)
    )
    with get_session() as session:
        return list(session.scalars(
            select(Submission.id)
            .where(Submission.status == "submitted",
                   or_(Submission.total_score.is_(None), has_ungraded_answer))
            .order_by(Submission.id)
        ))


# ---------------------------------------------------------------------------
# Elle puan
# ---------------------------------------------------------------------------

# ÖZELLİK: Elle puan — Eğitmenin bir cevaba elle verdiği puanı kaydeder.
def set_manual_points(answer_id: int, points: float) -> float:
    """Eğitmen bir cevaba elle puan verir. Kâğıdın yeni toplam puanını döner.

    Puan 0 ile sorunun sınavdaki puanı arasında olmalı. Tam puan verilirse cevap
    'doğru' sayılır; kısmi puan 'yanlış' sayılır ama puanı korunur.
    """
    with write_session() as session:
        answer, full_points = _get_editable_answer(session, answer_id)
        if not 0 <= points <= full_points:  # NaN da bu kontrolden geçemez
            raise GradingError(f"Puan 0 ile {full_points:g} arasında olmalı.")
        answer.points_awarded = points
        answer.is_correct = points >= full_points
        answer.is_manual = True
        submission = answer.submission
        submission.total_score = _total_score(submission)
        return submission.total_score


# ÖZELLİK: Elle puan — Elle verilen puanı kaldırıp otomatik puana döner.
def clear_manual_points(answer_id: int) -> float:
    """Elle verilen puanı geri alır, otomatik puana döner. Yeni toplamı döner.

    Kod cevabı yeniden çalıştırılmaz, son değerlendirmedeki puan kullanılır. Hiç değerlendirilmediyse
    puan boş kalır ("Yeniden puanla" veya sonraki açılış tamamlar).
    """
    with write_session() as session:
        answer, full_points = _get_editable_answer(session, answer_id)
        answer.is_manual = False
        if answer.question.type == "code":
            _restore_code_points(session, answer)
        else:
            _grade_answer(answer, full_points)
        submission = answer.submission
        submission.total_score = _total_score(submission)
        return submission.total_score


def _restore_code_points(session: Session, answer: Answer) -> None:
    """Kod cevabına son değerlendirmesindeki otomatik puanı geri yazar."""
    last = _last_code_result(session, answer.id)
    if last is None or not last.measurements_json:
        answer.points_awarded = answer.is_correct = None
        return
    answer.points_awarded = json.loads(last.measurements_json)["score"]["total"]
    answer.is_correct = last.passed == last.total


def _get_editable_answer(session: Session, answer_id: int) -> tuple[Answer, float]:
    """Elle puanlanabilecek cevabı ve sorunun tam puanını getirir; uygun değilse hata fırlatır."""
    answer = session.get(Answer, answer_id)
    if answer is None:
        raise GradingError("Cevap bulunamadı.")
    if answer.submission.status != "submitted":
        raise GradingError("Öğrenci sınavı henüz göndermedi; puan daha sonra verilebilir.")
    if answer.question.type not in MANUAL_TYPES:
        raise GradingError("Test sorularının puanı elle değiştirilemez.")
    points = _question_points(session, answer.submission.exam_id)
    return answer, points.get(answer.question_id, 0.0)


# ---------------------------------------------------------------------------
# Küçük yardımcılar
# ---------------------------------------------------------------------------

def _question_points(session: Session, exam_id: int) -> dict[int, float]:
    """{soru id: sınavdaki puanı}"""
    rows = session.execute(
        select(ExamQuestion.question_id, ExamQuestion.points).where(ExamQuestion.exam_id == exam_id)
    )
    return {question_id: points for question_id, points in rows}


def _total_score(submission: Submission) -> float:
    return sum(a.points_awarded or 0.0 for a in submission.answers)
