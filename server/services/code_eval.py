"""Kod sorularının değerlendirilmesi: veri tabanı ile evaluator/ arasındaki köprü. (Sahibi: D — FİNAL)

Dört işi vardır (docs/PROMPTLAR_FINAL.md K7 adım 8, K8, K9):
- run_for_student: "Derle ve Test Et" → tüm testler; gizli testin bilgisi sonuca KONMAZ.
- measure_for_student: "Karmaşıklığı Ölç" → zaman/bellek karmaşıklığı.
- evaluate_for_grading: gönderilen kodun puanı (testler + karmaşıklık).
- evaluate_reference: eğitmen soruyu yazarken kendi çözümünü dener ("Referans çözümle dene").

HANGİ İŞ NEREDE ÇALIŞIR (K9)
- run_executor (birkaç thread): derleme ve testler.
- measure_executor (TEK thread): karmaşıklık ölçümü. Aynı anda iki ölçüm yapılmaz; yoksa programlar
  birbirini yavaşlatır ve süreler yanlış çıkar.
- asyncio'nun varsayılan thread havuzu KULLANILMAZ; orada veri tabanı işleri (cevap kaydetme) çalışır.
run_for_student ve measure_for_student'ı çağıran (ws_server) bu executor'lara kendisi verir.
evaluate_for_grading ise ağır adımları bu executor'lara verip sonucunu BEKLER; bu yüzden
executor'ların kendi thread'inden çağrılmamalıdır (ws_server'da puanlama için ayrı bir thread vardır).

ÖNBELLEK: Ölçüm sonucu (soru, kodun özeti) anahtarıyla saklanır. Öğrencinin sınavda gördüğü karmaşıklık
ile puanlanan karmaşıklık böylece aynı olur ve aynı kod iki kez ölçülmez.

Bu dosya veri tabanına YAZMAZ ve yazma kilidi almaz; sonucu kaydetmek grading.py'nin işidir.
"""

import hashlib
import json
import threading
from collections.abc import Callable
from concurrent.futures import CancelledError, Executor, ThreadPoolExecutor
from dataclasses import asdict, dataclass
from typing import TypeVar

from evaluator import complexity
from evaluator.compiler import compile_c, find_gcc
from evaluator.runner import EvaluationCancelled, RunLimits, TestCaseSpec, TestOutcome, run_tests
from server.db.models import Question
from server.db.session import get_session
from server.services.question_bank import CodeDraft, validate_code
from shared import config
from shared.protocol import (
    MAX_VISIBLE_OUTPUT_CHARS,
    MeasurePoint,
    MeasureResult,
    RunResult,
    TestResultForStudent,
)

T = TypeVar("T")

MEASUREMENTS_VERSION = 1   # measurements_json biçimi (K3)

# Gizli testte öğrenciye giden açıklama SABİTTİR: programın çıkış kodu veya süresi yazılsaydı öğrenci
# gizli girdiyi bunlara kodlayıp öğrenebilirdi (ör. `return n;`).
HIDDEN_MESSAGES = {
    "passed": None,
    "wrong_answer": "Yanlış çıktı",
    "time_limit": "Süre sınırı aşıldı",
    "memory_limit": "Bellek sınırı aşıldı",
    "runtime_error": "Çalışma hatası",
}

# Referans çözüm henüz kaydedilmemiş bir soru içindir; veri tabanında 0 numaralı soru olmaz.
REFERENCE_QUESTION_ID = 0
MIN_VALID_POINTS = complexity.MIN_VALID_POINTS

SKIPPED_BLANK = "Boş cevap"
SKIPPED_NOT_COMPILED = "Derlenmedi"
SKIPPED_NO_TEST_PASSED = "Hiçbir test geçmedi"


class CodeEvalError(Exception):
    """Kod sorusu değerlendirilemiyor. message: kullanıcıya gösterilebilir Türkçe açıklama."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


# ---------------------------------------------------------------------------
# Executor'lar: başlatma ve kapatma
# ---------------------------------------------------------------------------

def _new_executors() -> tuple[ThreadPoolExecutor, ThreadPoolExecutor]:
    return (
        ThreadPoolExecutor(max_workers=config.EVAL_WORKERS, thread_name_prefix="KodTest"),
        ThreadPoolExecutor(max_workers=1, thread_name_prefix="KodOlcum"),
    )


run_executor, measure_executor = _new_executors()
_stop = threading.Event()               # "dur" bayrağı: çalışan C programı hemen öldürülür
_cache: dict[tuple[int, str], dict] = {}  # (question_id, code_hash) -> karmaşıklık ölçümü
_cache_lock = threading.Lock()


def start() -> None:
    """Sunucu açılırken çağrılır: önbelleği boşaltır, kapatılmış executor'ları yeniden kurar."""
    global run_executor, measure_executor, _stop
    with _cache_lock:
        _cache.clear()
    if _stop.is_set():
        run_executor, measure_executor = _new_executors()
        _stop = threading.Event()


def shutdown() -> None:
    """Sunucu kapanırken çağrılır; BEKLEMEZ. Çalışan C programı öldürülür, kuyruktaki işler iptal edilir.

    Yarım kalan puanlamalar bir sonraki açılışta tamamlanır (grading.ungraded_submission_ids).
    """
    _stop.set()
    for executor in (run_executor, measure_executor):
        executor.shutdown(wait=False, cancel_futures=True)


def is_stopped() -> bool:
    """shutdown() çağrıldı mı? (Artık yeni iş verilemez.)"""
    return _stop.is_set()


def _run_in(executor: Executor, func: Callable[..., T], *args: object) -> T:
    """İşi executor'a verir ve sonucunu bekler. Sunucu kapanıyorsa EvaluationCancelled fırlatır."""
    try:
        future = executor.submit(func, *args)
    except RuntimeError:          # executor kapatılmış
        raise EvaluationCancelled() from None
    try:
        return future.result()
    except CancelledError:        # kuyrukta beklerken iptal edildi
        raise EvaluationCancelled() from None


def compiler_available() -> bool:
    """Bu bilgisayarda gcc var mı? (Arayüz ve sunucu açılışındaki uyarı için.)"""
    return find_gcc() is not None


# ---------------------------------------------------------------------------
# Sorunun değerlendirme bilgileri
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CodeSpec:
    """Bir kod sorusunu değerlendirmek için gereken her şey. GİZLİ TESTLERİ İÇERİR, istemciye gönderilmez."""

    question_id: int
    starter_code: str
    tests: list[TestCaseSpec]
    limits: RunLimits
    generator: str
    sizes: list[int]
    expected_time: str
    expected_space: str


def load_spec(question_id: int) -> CodeSpec:
    """Soruyu veri tabanından okur. Kod sorusu değilse veya ayarları eksikse CodeEvalError."""
    with get_session() as session:
        question = session.get(Question, question_id)
        info = question.code_question if question is not None and question.type == "code" else None
        if info is None:
            raise CodeEvalError("Kod sorusu bulunamadı.")
        settings = (info.input_generator, info.sizes_json,
                    info.expected_time_complexity, info.expected_space_complexity)
        if not all(settings) or not question.test_cases:
            raise CodeEvalError("Kod sorusunun testleri veya karmaşıklık ayarları eksik.")
        return CodeSpec(
            question_id=question.id,
            starter_code=info.starter_code or "",
            tests=[TestCaseSpec(t.input, t.expected_output, t.is_hidden) for t in question.test_cases],
            limits=RunLimits(time_limit_ms=info.time_limit_ms, memory_limit_mb=info.memory_limit_mb),
            generator=info.input_generator,
            sizes=json.loads(info.sizes_json),
            expected_time=info.expected_time_complexity,
            expected_space=info.expected_space_complexity,
        )


def code_hash(code: str) -> str:
    """Kodun sha256 özeti. Baştaki/sondaki boşluklar önemsizdir."""
    return hashlib.sha256(code.strip().encode("utf-8", errors="replace")).hexdigest()


def is_blank_code(code: str | None, starter_code: str) -> bool:
    """Öğrenci bir şey yazmamış mı? (Boş veya başlangıç koduyla aynı)"""
    return (code or "").strip() in ("", starter_code.strip())


# ---------------------------------------------------------------------------
# Karmaşıklık ölçümü ve önbelleği
# ---------------------------------------------------------------------------

def remember_measurement(question_id: int, hash_: str, analysis: dict) -> None:
    """Daha önce veri tabanına yazılmış bir ölçümü önbelleğe koyar (bellekteki daha yeniyse ona dokunmaz)."""
    with _cache_lock:
        _cache.setdefault((question_id, hash_), analysis)


def _cached_measurement(spec: CodeSpec, code: str) -> dict | None:
    with _cache_lock:
        return _cache.get((spec.question_id, code_hash(code)))


def _measure(spec: CodeSpec, code: str, exe, budget_sec: float, cancel: threading.Event) -> dict:
    """Derlenmiş programın karmaşıklığını ölçer ve sonucu önbelleğe yazar."""
    analysis = complexity.analyze(
        exe, spec.generator, spec.sizes, spec.expected_time, spec.expected_space,
        budget_sec=budget_sec, memory_limit_mb=spec.limits.memory_limit_mb, cancel=cancel,
    )
    with _cache_lock:
        _cache[(spec.question_id, code_hash(code))] = analysis
    return analysis


def _measure_unless_cached(
    spec: CodeSpec, code: str, exe, budget_sec: float, cancel: threading.Event
) -> dict:
    """Sırada beklerken aynı kod ölçülmüş olabilir; varsa onu kullanır."""
    return _cached_measurement(spec, code) or _measure(spec, code, exe, budget_sec, cancel)


# ---------------------------------------------------------------------------
# Öğrenciye giden sonuçlar (sınav sırasında)
# ---------------------------------------------------------------------------

# ÖZELLİK: Test çalıştırma — Derle ve Test Et: öğrenciye test sonuçlarını gizli testleri saklayarak döner.
def run_for_student(spec: CodeSpec, code: str) -> RunResult:
    """Derler ve tüm testleri çalıştırır. gcc yoksa CompilerMissingError fırlar."""
    cancel = _stop
    total = len(spec.tests)
    with compile_c(code) as compiled:
        if not compiled.ok:
            return RunResult(question_id=spec.question_id, compiled=False,
                             compile_output=compiled.output, total=total)
        outcomes = run_tests(compiled.exe_path, spec.tests, spec.limits, cancel)
    return RunResult(
        question_id=spec.question_id, compiled=True, compile_output=compiled.output or None,
        tests=[_test_for_student(test, outcome) for test, outcome in zip(spec.tests, outcomes)],
        passed=_count_passed(outcomes), total=total,
    )


def _test_for_student(test: TestCaseSpec, outcome: TestOutcome) -> TestResultForStudent:
    """K2 gizlilik kuralı: gizli testte sadece durum ve sabit bir açıklama gider."""
    if test.hidden:
        return TestResultForStudent(order=outcome.order, hidden=True, status=outcome.status,
                                    message=HIDDEN_MESSAGES[outcome.status])
    return TestResultForStudent(
        order=outcome.order, hidden=False, status=outcome.status, time_ms=outcome.time_ms,
        message=outcome.message, input=test.input, expected_output=test.expected_output,
        actual_output=_shorten(outcome.actual_output),
    )


def _shorten(text: str) -> str:
    """Programın çıktısını en fazla MAX_VISIBLE_OUTPUT_CHARS karaktere indirir ('…' dahil)."""
    if len(text) <= MAX_VISIBLE_OUTPUT_CHARS:
        return text
    return text[:MAX_VISIBLE_OUTPUT_CHARS - 1] + "…"


def _count_passed(outcomes: list[TestOutcome]) -> int:
    return sum(1 for outcome in outcomes if outcome.status == "passed")


def measure_for_student(spec: CodeSpec, code: str) -> MeasureResult:
    """Derler ve karmaşıklığı ölçer (test çalıştırmaz). gcc yoksa CompilerMissingError fırlar."""
    cancel = _stop
    expected = {"expected_time": spec.expected_time, "expected_space": spec.expected_space}
    with compile_c(code) as compiled:
        if not compiled.ok:
            return MeasureResult(question_id=spec.question_id, compiled=False,
                                 compile_output=compiled.output, **expected)
        analysis = _measure_unless_cached(spec, code, compiled.exe_path, config.STUDENT_MEASURE_BUDGET_SEC, cancel)
    return MeasureResult(
        question_id=spec.question_id, compiled=True, compile_output=compiled.output or None,
        time_complexity=analysis["time"]["complexity"], space_complexity=analysis["space"]["complexity"],
        time_fit=analysis["fit"]["time"], space_fit=analysis["fit"]["space"],
        points=[MeasurePoint(**point) for point in analysis["points"]],
        note=_note_for_student(analysis), **expected,
    )


def _note_for_student(analysis: dict) -> str | None:
    """Zaman ve bellek açıklamalarını tek metinde birleştirir (aynıysa bir kez yazar)."""
    time_note, space_note = analysis["time"]["note"], analysis["space"]["note"]
    if time_note == space_note:
        return time_note
    parts = [f"Zaman: {time_note}" if time_note else "", f"Bellek: {space_note}" if space_note else ""]
    return " ".join(part for part in parts if part)


# ---------------------------------------------------------------------------
# Puanlama (sınav gönderildikten sonra)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class CodeEvaluation:
    """Bir kod cevabının değerlendirmesi. tests ve measurements: K3'teki JSON biçimleri."""

    compiled: bool
    compile_output: str | None
    passed: int
    total: int
    tests: list[dict]
    measurements: dict
    points: float
    is_correct: bool


def evaluate_for_grading(
    spec: CodeSpec, code: str | None, full_points: float, weight_tests: float, weight_complexity: float
) -> CodeEvaluation:
    """Kodu derler, test eder, karmaşıklığını ölçer ve puanını hesaplar (K8).

    Uzun sürer ve executor'ları bekler; yazma kilidi tutulurken ÇAĞRILMAZ.
    Sunucu kapanırsa EvaluationCancelled, gcc yoksa CompilerMissingError fırlar.
    """
    weights = (full_points, weight_tests, weight_complexity)
    code = code or ""
    if is_blank_code(code, spec.starter_code):
        return _evaluation(spec, code, weights, skipped_reason=SKIPPED_BLANK)
    cancel = _stop
    with _run_in(run_executor, compile_c, code) as compiled:
        output = compiled.output or None
        if not compiled.ok:
            return _evaluation(spec, code, weights, output, skipped_reason=SKIPPED_NOT_COMPILED)
        exe = compiled.exe_path
        outcomes = _run_in(run_executor, run_tests, exe, spec.tests, spec.limits, cancel)
        if _count_passed(outcomes) == 0:   # puan zaten 0; boşuna ölçme
            return _evaluation(spec, code, weights, output, outcomes, skipped_reason=SKIPPED_NO_TEST_PASSED)
        analysis = _cached_measurement(spec, code) or _run_in(
            measure_executor, _measure_unless_cached, spec, code, exe, config.COMPLEXITY_BUDGET_SEC, cancel)
    return _evaluation(spec, code, weights, output, outcomes, analysis)


def evaluate_reference(draft: CodeDraft, code: str) -> CodeEvaluation:
    """Eğitmenin referans çözümünü sorunun testleri ve ölçüm ayarlarıyla dener. Hiçbir şey kaydedilmez.

    Soru kaydedilmiş olmak zorunda değildir; ayarlar diyalogdaki taslaktan gelir. Puanlama gibi executor'ları
    bekler (devam eden sınavın ölçümleriyle çakışmaz), bu yüzden arayüz bunu arka plan thread'inde çağırır.
    Ayarlar eksikse veya kod boşsa CodeEvalError, gcc yoksa CompilerMissingError fırlar.
    """
    errors = validate_code(draft)
    if not code.strip():
        errors.append("Referans çözümü yapıştırın.")
    if errors:
        raise CodeEvalError("\n".join(errors))
    spec = CodeSpec(
        question_id=REFERENCE_QUESTION_ID, starter_code="",
        tests=[TestCaseSpec(t.input, t.expected_output, t.is_hidden) for t in draft.test_cases],
        limits=RunLimits(time_limit_ms=draft.time_limit_ms, memory_limit_mb=draft.memory_limit_mb),
        generator=draft.input_generator, sizes=list(draft.sizes),
        expected_time=draft.expected_time, expected_space=draft.expected_space,
    )
    # Aynı kod farklı boyutlarla tekrar denenebilir: eski ölçüm kullanılmasın.
    with _cache_lock:
        _cache.pop((REFERENCE_QUESTION_ID, code_hash(code)), None)
    return evaluate_for_grading(spec, code, full_points=100, weight_tests=0.7, weight_complexity=0.3)


def reference_warnings(draft: CodeDraft, evaluation: CodeEvaluation) -> list[str]:
    """Referans çözümün sonucu beklenenle uyuşmuyorsa eğitmene ne yapacağını söyler. Boş liste: sorun yok."""
    if not evaluation.compiled:
        return ["Referans çözüm derlenmedi."]
    warnings = []
    if evaluation.passed < evaluation.total:
        warnings.append(f"Referans çözüm {evaluation.total} testin {evaluation.passed} tanesini geçti. "
                        "Testlerin beklenen çıktılarını veya süre/bellek sınırını kontrol edin.")
    points = evaluation.measurements["points"]
    too_slow = any(point["status"] != "ok" for point in points)
    advice = "Boyutları küçültün." if too_slow else "Boyutları büyütün veya beklenen karmaşıklığı düzeltin."
    for kind, name, expected in (("time", "zaman", draft.expected_time), ("space", "bellek", draft.expected_space)):
        part = evaluation.measurements[kind]
        if part is None:      # hiçbir test geçmedi, ölçüm yapılmadı
            continue
        measured = part["complexity"]
        # O(n) yerine O(n log n) ölçülmesi uyarı değildir: ölçüm ikisini ayıramaz, puan da kırılmaz (K8).
        if measured != expected and (measured, expected) != ("O(n log n)", "O(n)"):
            shown = config.complexity_display(measured) if measured else "belirlenemedi"
            warnings.append(f"Ölçülen {name} karmaşıklığı: {shown}, beklenen: "
                            f"{config.complexity_display(expected)}. {advice}")
        elif measured != "O(1)" and part["valid_points"] < MIN_VALID_POINTS:
            warnings.append(f"{name.capitalize()} ölçümünde geçerli nokta az ({part['valid_points']}). {advice}")
    return warnings


# ÖZELLİK: Karmaşıklık puanı — Kod puanı = puan × (test ağırlığı × p + karmaşıklık ağırlığı × u × p).
def calculate_score(
    full_points: float, weight_tests: float, weight_complexity: float, test_ratio: float, fit: float
) -> dict:
    """K8 formülü: puan = soru_puanı × (w_test × p + w_karm × u × p). K3'teki "score" sözlüğünü döner.

    Karmaşıklık kısmı da p ile çarpılır: yanlış sonuç veren kodun hızlı olmasının değeri yoktur.
    """
    test_part = full_points * weight_tests * test_ratio
    complexity_part = full_points * weight_complexity * fit * test_ratio
    return {
        "test_ratio": round(test_ratio, 4),
        "test_part": round(test_part, 2),
        "complexity_part": round(complexity_part, 2),
        "total": round(test_part + complexity_part, 2),
    }


def _evaluation(
    spec: CodeSpec, code: str, weights: tuple[float, float, float], compile_output: str | None = None,
    outcomes: list[TestOutcome] | None = None, analysis: dict | None = None,
    skipped_reason: str | None = None,
) -> CodeEvaluation:
    """Toplanan bilgilerden sonucu kurar. outcomes None ise program hiç çalıştırılmamıştır
    (boş veya derlenmedi); analysis None ise karmaşıklık ölçülmemiştir (skipped_reason dolu)."""
    passed, total = _count_passed(outcomes or []), len(spec.tests)
    fit = _fit(analysis)
    score = calculate_score(*weights, test_ratio=passed / total, fit=fit["combined"] or 0.0)
    measurements = {
        "version": MEASUREMENTS_VERSION,
        "code_hash": code_hash(code),
        "baseline": analysis["baseline"] if analysis else None,
        "points": analysis["points"] if analysis else [],
        "time": analysis["time"] if analysis else None,
        "space": analysis["space"] if analysis else None,
        "fit": fit,
        "score": score,
        "needs_review": _needs_review(analysis),
        "skipped_reason": skipped_reason,
    }
    return CodeEvaluation(
        compiled=outcomes is not None, compile_output=compile_output, passed=passed, total=total,
        tests=[_test_for_report(outcome) for outcome in outcomes or []],
        measurements=measurements, points=score["total"], is_correct=passed == total,
    )


def _fit(analysis: dict | None) -> dict:
    """Uygunluklar. "combined" yeniden hesaplanır: eski ölçüm kullanılırken
    config.SPACE_COMPLEXITY_IN_SCORE değişmiş olabilir."""
    if analysis is None:
        return {"time": None, "space": None, "combined": None}
    time_fit, space_fit = analysis["fit"]["time"], analysis["fit"]["space"]
    return {"time": time_fit, "space": space_fit, "combined": complexity.combine_fit(time_fit, space_fit)}


def _needs_review(analysis: dict | None) -> bool:
    """Puana giren bir karmaşıklık sistem tarafından ölçülemediyse eğitmen elle bakmalı."""
    if analysis is None:
        return False
    kinds = ("time", "space") if config.SPACE_COMPLEXITY_IN_SCORE else ("time",)
    return any(analysis[kind]["cause"] == "insufficient" for kind in kinds)


def _test_for_report(outcome: TestOutcome) -> dict:
    """tests_json'daki bir test (gizliler dahil tam bilgi; sadece eğitmen görür). Çok uzun çıktı kısaltılır."""
    return {**asdict(outcome), "actual_output": _shorten(outcome.actual_output)}
