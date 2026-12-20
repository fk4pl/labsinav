"""Ölçümlerden zaman/bellek karmaşıklığı tahmini. (Sahibi: D — FİNAL)

Fikir: Programa gittikçe büyüyen girdiler (n = 1000, 2000, 4000, ...) verip süresini ve belleğini
ölçeriz. "n iki katına çıkınca süre de 2 katına çıkıyorsa O(n), 4 katına çıkıyorsa O(n²)" dir.
Bunu şu adımlarla yaparız (docs/PROMPTLAR_FINAL.md K7):

1. TABAN ÖLÇÜM (measure_baseline). Hiçbir şey yapmayan küçük bir C programı 5 kez çalıştırılır.
   Bulunan süre `t0` ve bellek `m0`, programın "başlama masrafıdır" (işletim sistemi, C kütüphanesi).
   Öğrencinin ölçümünden bu masraf çıkarılır. Sunucu başına bir kez hesaplanır.
2. ÖLÇÜM (measure). İlk boyutta sayılmayan bir ısınma çalıştırması yapılır. Sonra boyutlar küçükten
   büyüğe, her biri 3 kez çalıştırılır: süre = üç çalıştırmanın EN KÜÇÜĞÜ (bilgisayar o an meşgulse
   uzayan çalıştırmaları eler), bellek = EN BÜYÜĞÜ. Üç tekrarın en küçük süresi 0,5 sn'yi aşarsa,
   program hata verirse veya süre sınırına takılırsa daha büyük boyutlara geçilmez. Her çalıştırmadan
   önce bütçeye bakılır; bütçe dolarsa durulur ve ölçüm "yarım" sayılır (O(1) denemez, "insufficient").
   Hatalı noktada gösterilen süre/bellek, hatalı çalıştırmanın değeridir.
3. GEÇERLİ NOKTALAR. Taban çıkarıldıktan sonra süresi en az 20 ms, belleği en az 32 KB olan noktalar
   güvenilir sayılır (daha küçük değerler ölçüm gürültüsüne karışır).
4. AZ NOKTA. Süre için (ve ayrıca bellek için) 3'ten az geçerli nokta varsa sınıflandırma yapılmaz:
   - program hiçbir boyutta eşiği geçmedi → O(1) (sabit),
   - program çöktü veya bellek sınırını aştı → ölçülemedi, sebep "program_error",
   - (sadece zaman) program çok yavaş, 3 nokta toplanamadan 0,5 sn'yi aştı → "program_error",
   - diğer durumlar → ölçülemedi, sebep "insufficient" (eğitmen elle bakar).
5. SINIFLANDIRMA (classify). Her aday sınıf f(n) için "ölçülen / f(n)" oranına bakılır. Doğru sınıfta bu
   oran n büyürken hemen hemen SABİT kalır (ör. O(n) bir programda süre/n sabittir). Oranların
   logaritmasının standart sapması aday sınıfın "kötülük puanı"dır; en küçük puanlı aday seçilir.
   Küçük farkları gürültü saymak için: daha basit bir adayın puanı en iyinin 1,1 katından küçükse
   basit olan seçilir.
6. EĞİM. Raporda göstermek için log(süre) - log(n) doğrusunun eğimi de hesaplanır: O(n) için ≈ 1,
   O(n²) için ≈ 2.
7. UYGUNLUK (fit_score). Ölçülen sınıf beklenenden iyi veya aynıysa 1, bir sınıf kötüyse 0,5, daha
   kötüyse 0. Ölçülemediyse sebebe göre: program_error → 0, insufficient → 0,5.

Bilinen sınırlama: O(n log n) ile O(n) birbirine çok yakındır; gürültülü ölçümde karışabilir.
"""

import functools
import math
import statistics
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from evaluator.compiler import compile_c
from evaluator.generators import generate
from evaluator.runner import RunLimits, run_program
from shared import config

Kind = Literal["time", "space"]
MIN_VALID_POINTS = 3          # sınıflandırma için en az geçerli nokta
SIMPLER_TOLERANCE = 1.1       # basit aday, en iyinin bu katından küçük skorluysa basit olan seçilir
BASELINE_RUNS = 5
BASELINE_SOURCE = """#include <stdio.h>
int main(void) { int x = 0; scanf("%d", &x); printf("%d\\n", x); return 0; }
"""
NOTE_PROGRAM_ERROR = "Program büyük girdide hata verdi."
NOTE_TOO_SLOW = "Program bu girdi boyutları için çok yavaş."
NOTE_INSUFFICIENT = "Ölçüm yetersiz, eğitmen kontrol edecek."
NOTE_FEW_POINTS = "Sınıflandırma için yeterli geçerli ölçüm noktası yok."


# --- Sınıflandırma (saf fonksiyonlar) ---

@dataclass(frozen=True)
class Classification:
    """label: seçilen sınıf (belirlenemediyse None); slope: log-log eğimi (hesaplanamadıysa None)."""
    label: str | None
    slope: float | None
    valid_points: int
    note: str | None


def _log_f(label: str, n: int) -> float:
    """log f(n). O(2^n) için n·log 2 (log uzayında hesaplandığı için taşma olmaz). n ≥ 2 olmalı."""
    log_n = math.log(n)
    formulas: dict[str, Callable[[], float]] = {
        "O(1)": lambda: 0.0,
        "O(log n)": lambda: math.log(math.log2(n)),
        "O(n)": lambda: log_n,
        "O(n log n)": lambda: log_n + math.log(math.log2(n)),
        "O(n^2)": lambda: 2 * log_n,
        "O(n^3)": lambda: 3 * log_n,
        "O(2^n)": lambda: n * math.log(2),
    }
    if label not in formulas:
        raise ValueError(f"Bilinmeyen karmaşıklık sınıfı: '{label}'.")
    return formulas[label]()


def log_log_slope(points: list[tuple[int, float]]) -> float | None:
    """En küçük kareler doğrusu log(değer) ~ log(n) eğimi. n ≥ 1 ve değer > 0 olan noktalar kullanılır."""
    usable = [(math.log(n), math.log(value)) for n, value in points if n >= 1 and value > 0]
    if len(usable) < 2:
        return None
    mean_x = statistics.fmean(x for x, _ in usable)
    mean_y = statistics.fmean(y for _, y in usable)
    spread = sum((x - mean_x) ** 2 for x, _ in usable)
    if spread == 0:
        return None
    return sum((x - mean_x) * (y - mean_y) for x, y in usable) / spread


# ÖZELLİK: Zaman karmaşıklığı — Ölçüm noktalarına en uygun O(...) sınıfını seçer (zaman ve bellek için ortak).
def classify(points: list[tuple[int, float]], candidates: list[str]) -> Classification:
    """Geçerli (n, değer) noktalarından en uygun karmaşıklık sınıfını seçer.

    `points` zaten geçerli noktalardır (taban çıkarılmış, eşiği geçmiş). `candidates` basitten
    karmaşığa sıralı olmalıdır. Saf fonksiyondur: ölçüme veya dosyaya bağlı değildir.
    """
    usable = [(n, value) for n, value in points if n >= 2 and value > 0]   # log için gerekli
    slope = log_log_slope(usable)
    if len(usable) < MIN_VALID_POINTS:
        return Classification(None, slope, len(usable), NOTE_FEW_POINTS)
    scores = {}
    for label in candidates:
        ratios = [math.log(value) - _log_f(label, n) for n, value in usable]
        scores[label] = statistics.pstdev(ratios)
    best = min(scores.values())
    chosen = next(label for label in candidates if scores[label] <= SIMPLER_TOLERANCE * best)
    return Classification(chosen, slope, len(usable), None)


# ÖZELLİK: Karmaşıklık puanı — Ölçülen ile beklenen karmaşıklığı karşılaştırır: 1, 0,5 veya 0.
def fit_score(measured: str | None, expected: str, cause: str | None, kind: Kind) -> float:
    """Uygunluk puanı (K8): ölçülen ≤ beklenen → 1, bir sınıf kötü → 0,5, daha kötü → 0.

    Ölçülemediyse (measured None): cause "program_error" → 0, "insufficient" → 0,5.
    İstisna: O(n) beklenirken O(n log n) ölçülürse → 1. Süre ölçümü bu ikisini güvenilir ayıramaz
    (bilgisayar meşgulken doğru O(n) çözümler de O(n log n) görünebiliyor; docs/OLCUM_NOTLARI.md).
    """
    if kind not in ("time", "space"):
        raise ValueError("kind 'time' veya 'space' olmalı.")
    classes = config.COMPLEXITY_CLASSES if kind == "time" else config.SPACE_COMPLEXITY_CLASSES
    if measured is None:
        if cause == "program_error":
            return 0.0
        if cause == "insufficient":
            return 0.5
        raise ValueError("Ölçülemeyen karmaşıklık için sebep ('program_error' veya 'insufficient') verilmeli.")
    for label in (measured, expected):
        if label not in classes:
            raise ValueError(f"'{label}' bu tür karmaşıklık için geçerli bir sınıf değil.")
    if (measured, expected) == ("O(n log n)", "O(n)"):
        return 1.0
    gap = classes.index(measured) - classes.index(expected)
    return 1.0 if gap <= 0 else 0.5 if gap == 1 else 0.0


# --- Ölçüm ---

@dataclass(frozen=True)
class Baseline:
    time_ms: float
    memory_kb: int


@dataclass
class Measurements:
    """Ölçüm sonucu. points: K3'teki measurements_json "points" biçiminde sözlükler
    ({"n", "time_ms", "memory_kb", "status"}; status: ok | time_limit | runtime_error | memory_limit).
    complete: False ise ölçüm toplam bütçe dolduğu için yarıda kaldı (tüm boyutlar denenmedi)."""
    baseline: Baseline
    points: list[dict]
    complete: bool = True


@functools.lru_cache(maxsize=1)
def measure_baseline() -> Baseline:
    """Boş bir programın en küçük süre ve belleği (5 çalıştırma). İlk çağrıda hesaplanır, sonra önbellekten gelir.

    gcc yoksa CompilerMissingError fırlar (önbelleğe alınmaz).
    """
    with compile_c(BASELINE_SOURCE) as compiled:
        if not compiled.ok or compiled.exe_path is None:
            raise RuntimeError(f"Taban ölçüm programı derlenemedi: {compiled.output}")
        runs = [run_program(compiled.exe_path, "1\n") for _ in range(BASELINE_RUNS)]
    if any(run.status != "ok" for run in runs):
        raise RuntimeError("Taban ölçüm programı çalışırken hata verdi.")
    return Baseline(time_ms=min(run.wall_ms for run in runs), memory_kb=min(run.peak_memory_kb for run in runs))


def _measure_size(exe, input_text: str, n: int, limits: RunLimits, deadline: float,
                  cancel: threading.Event | None) -> dict | None:
    """Bir boyutu COMPLEXITY_REPEATS kez çalıştırır: süre = en küçük, bellek = en büyük.

    Hata/zaman aşımı olursa hemen durulur ve noktanın süresi/belleği BAŞARISIZ çalıştırmadan alınır.
    Her çalıştırmadan önce bütçeye bakılır; bütçe tekrarlar bitmeden dolarsa None döner
    (eksik tekrarla ölçülmüş nokta güvenilmez, eklenmez).
    """
    runs = []
    for _ in range(config.COMPLEXITY_REPEATS):
        if time.perf_counter() >= deadline:
            return None
        run = run_program(exe, input_text, limits, cancel)
        runs.append(run)
        if run.status != "ok":
            break
    failed = [run for run in runs if run.status != "ok"]
    shown = failed or runs          # başarısız nokta için başarısız çalıştırmaların değerleri gösterilir
    return {
        "n": n,
        "time_ms": round(min(run.wall_ms for run in shown), 1),
        "memory_kb": max(run.peak_memory_kb for run in shown),
        "status": failed[0].status if failed else "ok",
    }


# ÖZELLİK: Zaman karmaşıklığı — Programı büyüyen n değerleriyle çalıştırıp süre ve bellek ölçer.
def measure(exe, generator: str, sizes: list[int], budget_sec: float,
            memory_limit_mb: int = config.DEFAULT_MEMORY_LIMIT_MB,
            cancel: threading.Event | None = None) -> Measurements:
    """Derlenmiş programı artan boyutlarla ölçer (K7 adım 1–2).

    Durma kuralları: bir boyutta hata/zaman aşımı olursa (o nokta eklenir) ya da süre (3 tekrarın en küçüğü)
    0,5 sn'yi aşarsa (o nokta geçerlidir) sonraki boyutlara geçilmez. Toplam bütçe dolarsa o ana kadarki
    noktalarla dönülür ve `complete=False` işaretlenir (K7 adım 4: bu durumda O(1) denemez).
    """
    baseline = measure_baseline()
    limits = RunLimits(time_limit_ms=config.COMPLEXITY_RUN_TIMEOUT_SEC * 1000, memory_limit_mb=memory_limit_mb)
    deadline = time.perf_counter() + budget_sec
    stop_ms = config.COMPLEXITY_STOP_SEC * 1000
    points: list[dict] = []
    complete = True
    for index, n in enumerate(sorted(sizes)):
        if time.perf_counter() >= deadline:
            complete = False
            break
        input_text = generate(generator, n)
        if index == 0:
            run_program(exe, input_text, limits, cancel)   # ısınma: sayılmaz
        point = _measure_size(exe, input_text, n, limits, deadline, cancel)
        if point is None:
            complete = False
            break
        points.append(point)
        if point["status"] != "ok" or point["time_ms"] > stop_ms:
            break
    return Measurements(baseline=baseline, points=points, complete=complete)


# --- Ölçümü yorumlama ---

def _valid_points(m: Measurements, kind: Kind) -> list[tuple[int, float]]:
    """Taban çıkarılmış, eşiği geçen (n, değer) noktaları (K7 adım 3).

    Süre için sadece status="ok" noktalar. Bellek için "ok" ve "time_limit" (zaman aşımına uğrayan program
    girdiyi okuyup belleğini ayırdıktan sonra yavaş hesaplarken durdurulmuştur; belleği güvenilirdir).

    Hızlı bilgisayar: süre büyüyor ama 20 ms'yi geçen nokta 3'ten azsa 5 ms'yi geçenler de alınır; yoksa
    doğru çözüm sırf bilgisayar hızlı diye "ölçülemedi" sayılırdı. Hiç nokta geçmediyse O(1) kuralı bozulmaz.
    """
    if kind == "space":
        return _points_above(m, kind, ("ok", "time_limit"), config.COMPLEXITY_MEMORY_FLOOR_KB)
    points = _points_above(m, kind, ("ok",), config.COMPLEXITY_TIME_FLOOR_MS)
    if 0 < len(points) < MIN_VALID_POINTS:
        return _points_above(m, kind, ("ok",), config.COMPLEXITY_TIME_FLOOR_LOW_MS)
    return points


def _points_above(m: Measurements, kind: Kind, statuses: tuple[str, ...], floor: float) -> list[tuple[int, float]]:
    result = []
    for point in m.points:
        if point["status"] in statuses:
            value = _adjusted(point, m.baseline, kind)
            if value >= floor:
                result.append((point["n"], value))
    return result


def _adjusted(point: dict, baseline: Baseline, kind: Kind) -> float:
    if kind == "time":
        return point["time_ms"] - baseline.time_ms
    return point["memory_kb"] - baseline.memory_kb


def _explain_few_points(m: Measurements, kind: Kind, classification: Classification) -> dict:
    """3'ten az geçerli nokta varsa sebebi bulur (K7 adım 4)."""
    floor = config.COMPLEXITY_TIME_FLOOR_MS if kind == "time" else config.COMPLEXITY_MEMORY_FLOOR_KB
    stop_ms = config.COMPLEXITY_STOP_SEC * 1000
    statuses = [point["status"] for point in m.points]
    result = {"complexity": None, "slope": classification.slope, "valid_points": classification.valid_points,
              "note": NOTE_INSUFFICIENT, "cause": "insufficient"}
    if any(status in ("runtime_error", "memory_limit") for status in statuses):
        result.update(note=NOTE_PROGRAM_ERROR, cause="program_error")
    elif kind == "time" and ("time_limit" in statuses or any(p["time_ms"] > stop_ms for p in m.points)):
        result.update(note=NOTE_TOO_SLOW, cause="program_error")
    elif m.complete and len(m.points) >= MIN_VALID_POINTS and all(_adjusted(p, m.baseline, kind) < floor for p in m.points):
        # Hiçbir boyutta eşik aşılmadı → girdiden bağımsız, sabit.
        raw = [(p["n"], p["time_ms"] if kind == "time" else p["memory_kb"]) for p in m.points]
        result.update(complexity="O(1)", slope=log_log_slope(raw), note=None, cause=None)
    return result


# ÖZELLİK: Yer karmaşıklığı — Zaman veya bellek ölçümlerini ayrı ayrı sınıflandırır (kind = time/space).
def _analyze_kind(m: Measurements, kind: Kind) -> dict:
    candidates = config.COMPLEXITY_CLASSES if kind == "time" else config.SPACE_COMPLEXITY_CLASSES
    classification = classify(_valid_points(m, kind), candidates)
    if classification.label is not None:
        return {"complexity": classification.label, "slope": classification.slope,
                "valid_points": classification.valid_points, "note": None, "cause": None}
    return _explain_few_points(m, kind, classification)


# ÖZELLİK: Karmaşıklık puanı — Zaman ve bellek uygunluğunu tek sayıya çevirir.
def combine_fit(time_fit: float | None, space_fit: float | None) -> float | None:
    """Puandaki tek uygunluk (K8): ikisinin ortalaması; bellek puana katılmıyorsa sadece zaman."""
    if not config.SPACE_COMPLEXITY_IN_SCORE:
        return time_fit
    if time_fit is None or space_fit is None:
        return None
    return (time_fit + space_fit) / 2


def _fit(time_part: dict, space_part: dict, expected_time: str | None, expected_space: str | None) -> dict:
    time_fit = None if expected_time is None else fit_score(
        time_part["complexity"], expected_time, time_part["cause"], "time")
    space_fit = None if expected_space is None else fit_score(
        space_part["complexity"], expected_space, space_part["cause"], "space")
    return {"time": time_fit, "space": space_fit, "combined": combine_fit(time_fit, space_fit)}


# ÖZELLİK: Yer karmaşıklığı — Zaman ve yer karmaşıklığını birlikte yorumlar, uygunluğu hesaplar.
def analyze_measurements(m: Measurements, expected_time: str | None, expected_space: str | None) -> dict:
    """Ölçümleri yorumlar; measurements_json'un baseline/points/time/space/fit kısımlarını döner (K3).

    Saf fonksiyondur (derleyici/çalıştırıcı gerekmez), bu yüzden yapay ölçümlerle test edilir.
    """
    time_part = _analyze_kind(m, "time")
    space_part = _analyze_kind(m, "space")
    return {
        "baseline": {"time_ms": round(m.baseline.time_ms, 1), "memory_kb": m.baseline.memory_kb},
        "points": m.points,
        "time": time_part,
        "space": space_part,
        "fit": _fit(time_part, space_part, expected_time, expected_space),
    }


def analyze(exe, generator: str, sizes: list[int], expected_time: str | None, expected_space: str | None,
            budget_sec: float = config.COMPLEXITY_BUDGET_SEC,
            memory_limit_mb: int = config.DEFAULT_MEMORY_LIMIT_MB,
            cancel: threading.Event | None = None) -> dict:
    """Programı ölçer ve yorumlar (measure + analyze_measurements)."""
    measurements = measure(exe, generator, sizes, budget_sec, memory_limit_mb, cancel)
    return analyze_measurements(measurements, expected_time, expected_space)
