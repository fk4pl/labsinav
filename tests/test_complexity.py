"""evaluator: girdi üreteçleri ve karmaşıklık sınıflandırma testleri (F2).

Yapay veri testleri gcc gerektirmez. Gerçek ölçüm testleri @pytest.mark.slow ile işaretlidir, gcc yoksa atlanır.
"""

import math
import random
from types import SimpleNamespace

import pytest

from evaluator import compiler
from evaluator.complexity import (
    Baseline, Measurements, analyze, analyze_measurements, classify, fit_score,
)
from evaluator.compiler import compile_c
from evaluator.generators import generate
from shared import config

TIME = config.COMPLEXITY_CLASSES
SPACE = config.SPACE_COMPLEXITY_CLASSES
needs_gcc = pytest.mark.skipif(compiler.find_gcc() is None, reason="gcc bulunamadı")

DOUBLING = [1000 * 2 ** i for i in range(8)]       # 1000 ... 128000
EXPONENTIAL_SIZES = list(range(20, 42, 2))          # 2^n için küçük n'ler

SHAPES = {
    "O(1)": lambda n: 50.0,
    "O(n)": lambda n: 0.01 * n,
    "O(n log n)": lambda n: 0.001 * n * math.log2(n),
    "O(n^2)": lambda n: 1e-5 * n * n,
    "O(n^3)": lambda n: 1e-9 * n ** 3,
    "O(2^n)": lambda n: 1e-5 * 2.0 ** n,
}


def make_points(label: str, noise: float = 0.0, seed: int = 0) -> list[tuple[int, float]]:
    sizes = EXPONENTIAL_SIZES if label == "O(2^n)" else DOUBLING
    rng = random.Random(seed)
    return [(n, SHAPES[label](n) * (1 + rng.uniform(-noise, noise))) for n in sizes]


# --- classify: yapay veri ---

@pytest.mark.parametrize("label", list(SHAPES))
def test_classify_noise_free(label: str) -> None:
    result = classify(make_points(label), TIME)
    assert result.label == label
    assert result.note is None


@pytest.mark.parametrize("label", ["O(1)", "O(n)", "O(n^2)", "O(n^3)", "O(2^n)"])
def test_classify_with_ten_percent_noise(label: str) -> None:
    # n log n bilerek yok: gürültüyle n'den ayrılamayabilir (bilinen sınırlama).
    for seed in range(20):
        assert classify(make_points(label, noise=0.10, seed=seed), TIME).label == label, f"tohum {seed}"


def test_classify_slope_matches_class() -> None:
    assert classify(make_points("O(n)"), TIME).slope == pytest.approx(1.0, abs=0.01)
    assert classify(make_points("O(n^2)"), TIME).slope == pytest.approx(2.0, abs=0.01)


def test_classify_space_candidates() -> None:
    linear = [(n, 4.0 * n) for n in DOUBLING]
    quadratic = [(n, 0.001 * n * n) for n in DOUBLING]
    assert classify(linear, SPACE).label == "O(n)"
    assert classify(quadratic, SPACE).label == "O(n^2)"


def test_classify_too_few_points() -> None:
    result = classify([(1000, 30.0), (2000, 60.0)], TIME)
    assert result.label is None
    assert result.valid_points == 2
    assert result.note


def test_classify_unknown_candidate() -> None:
    with pytest.raises(ValueError):
        classify(make_points("O(n)"), ["O(n!)"])


# --- analyze_measurements: az nokta durumları (cause ayrımı) ---

BASE = Baseline(time_ms=6.0, memory_kb=660)


def point(n: int, time_ms: float, memory_kb: int, status: str = "ok") -> dict:
    return {"n": n, "time_ms": time_ms, "memory_kb": memory_kb, "status": status}


def run(points: list[dict], expected_time: str | None = None, expected_space: str | None = None) -> dict:
    return analyze_measurements(Measurements(BASE, points), expected_time, expected_space)


def test_all_points_below_floor_is_constant() -> None:
    result = run([point(n, 7.0, 700) for n in (1000, 2000, 4000, 8000)], "O(n)", "O(1)")
    assert result["time"]["complexity"] == "O(1)" and result["time"]["cause"] is None
    assert result["space"]["complexity"] == "O(1)"
    assert result["fit"] == {"time": 1.0, "space": 1.0, "combined": 1.0}


def test_crash_is_program_error() -> None:
    points = [point(1000, 7.0, 700), point(2000, 8.0, 700), point(4000, 9.0, 700, "runtime_error")]
    result = run(points, "O(n)", "O(1)")
    for part in ("time", "space"):
        assert result[part]["complexity"] is None
        assert result[part]["cause"] == "program_error"
        assert result[part]["note"] == "Program büyük girdide hata verdi."
    assert result["fit"]["time"] == 0.0 and result["fit"]["space"] == 0.0


def test_too_slow_is_program_error_for_time() -> None:
    # İlk nokta eşiğin altında, 2 geçerli nokta var ve ikincisi 0,5 sn'yi aştı: 3 nokta toplanamadan durdu.
    points = [point(1000, 7.0, 700), point(2000, 40.0, 700), point(4000, 800.0, 700)]
    result = run(points, "O(n)", "O(1)")
    assert result["time"]["cause"] == "program_error"
    assert result["time"]["note"] == "Program bu girdi boyutları için çok yavaş."


def test_time_limit_is_program_error_but_memory_still_measured() -> None:
    # Süre aşımına uğrayan noktanın belleği kullanılır: 3 noktada bellek O(n) gibi büyüyor.
    points = [point(1000, 7.0, 660 + 100), point(2000, 8.0, 660 + 200),
              point(4000, 9.0, 660 + 400), point(8000, 2000.0, 660 + 800, "time_limit")]
    result = run(points, "O(n)", "O(n)")
    assert result["time"]["cause"] == "program_error"
    assert result["space"]["complexity"] == "O(n)"
    assert result["space"]["valid_points"] == 4


def test_slow_program_with_tiny_memory_is_constant_space() -> None:
    # Özyinelemeli Fibonacci gibi: yavaş ama bellek sabit.
    points = [point(30, 30.0, 700), point(32, 80.0, 700), point(34, 210.0, 700), point(36, 600.0, 700)]
    result = run(points, "O(2^n)", "O(1)")
    assert result["space"]["complexity"] == "O(1)"
    assert result["time"]["complexity"] == "O(2^n)"


def test_insufficient_when_not_enough_data() -> None:
    # Eşiği geçen sadece 1 nokta var, program da yavaş değil ve çökmedi: karar verilemez.
    points = [point(1000, 7.0, 700), point(2000, 8.0, 700), point(4000, 40.0, 700)]
    result = run(points, "O(n)", "O(1)")
    assert result["time"]["cause"] == "insufficient"
    assert result["time"]["note"] == "Ölçüm yetersiz, eğitmen kontrol edecek."
    assert result["fit"]["time"] == 0.5


def test_insufficient_when_too_few_sizes_measured() -> None:
    # Bütçe erken bitti: sadece 2 nokta, ikisi de eşiğin altında → "sabit" demek için erken.
    result = run([point(1000, 7.0, 700), point(2000, 7.0, 700)])
    assert result["time"]["cause"] == "insufficient"


def test_memory_limit_status_is_not_used_for_classification() -> None:
    points = [point(1000, 7.0, 660 + 100), point(2000, 8.0, 660 + 200), point(4000, 9.0, 660 + 400),
              point(8000, 10.0, 64 * 1024, "memory_limit")]
    # memory_limit noktasının belleği sınır kadardır (anlamsız); 3 sağlam nokta varsa onlarla sınıflanır.
    result = run(points)
    assert result["space"]["complexity"] == "O(n)"
    assert result["space"]["valid_points"] == 3


def test_measured_classes_and_fit_in_result() -> None:
    points = [point(n, 6.0 + 0.01 * n, 660 + 4 * n) for n in DOUBLING]
    result = run(points, "O(n)", "O(1)")
    assert result["time"]["complexity"] == "O(n)"
    assert result["space"]["complexity"] == "O(n)"
    assert result["fit"] == {"time": 1.0, "space": 0.5, "combined": 0.75}
    assert result["points"] == points
    assert result["baseline"] == {"time_ms": 6.0, "memory_kb": 660}


def test_no_expected_means_no_fit() -> None:
    result = run([point(n, 6.0 + 0.01 * n, 700) for n in DOUBLING])
    assert result["fit"] == {"time": None, "space": None, "combined": None}


def test_space_not_in_score_switch(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "SPACE_COMPLEXITY_IN_SCORE", False)
    points = [point(n, 6.0 + 0.01 * n, 660 + 4 * n) for n in DOUBLING]
    assert run(points, "O(n)", "O(1)")["fit"]["combined"] == 1.0


# --- fit_score (K8) ---

@pytest.mark.parametrize("measured, expected, score", [
    ("O(1)", "O(n)", 1.0), ("O(n)", "O(n)", 1.0),
    ("O(n log n)", "O(n)", 1.0), ("O(n^2)", "O(n log n)", 0.5), ("O(n^2)", "O(n)", 0.0), ("O(2^n)", "O(n log n)", 0.0),
    ("O(n^3)", "O(n^2)", 0.5), ("O(log n)", "O(1)", 0.5), ("O(n)", "O(log n)", 0.5),
    ("O(n^2)", "O(log n)", 0.0),
])
def test_fit_score_time_order(measured: str, expected: str, score: float) -> None:
    assert fit_score(measured, expected, None, "time") == score


@pytest.mark.parametrize("measured, expected, score", [
    ("O(1)", "O(n)", 1.0), ("O(n)", "O(1)", 0.5), ("O(n^2)", "O(1)", 0.0),
    ("O(n^2)", "O(n)", 0.5), ("O(n)", "O(n^2)", 1.0),
])
def test_fit_score_space_order(measured: str, expected: str, score: float) -> None:
    assert fit_score(measured, expected, None, "space") == score


def test_fit_score_time_and_space_orders_differ() -> None:
    # Zamanda O(n) ile O(n^2) arasında O(n log n) var (2 sınıf fark → 0); bellekte komşudurlar (→ 0,5).
    assert fit_score("O(n^2)", "O(n)", None, "time") == 0.0
    assert fit_score("O(n^2)", "O(n)", None, "space") == 0.5
    # O(n log n) bellek sınıfı değildir.
    with pytest.raises(ValueError):
        fit_score("O(n log n)", "O(n)", None, "space")


def test_fit_score_unmeasured() -> None:
    assert fit_score(None, "O(n)", "program_error", "time") == 0.0
    assert fit_score(None, "O(n)", "insufficient", "time") == 0.5
    with pytest.raises(ValueError):
        fit_score(None, "O(n)", None, "time")


# --- Üreteçler ---

@pytest.mark.parametrize("name", list(config.INPUT_GENERATORS))
def test_generators_are_deterministic(name: str) -> None:
    assert generate(name, 500) == generate(name, 500)
    assert generate(name, 500) != generate(name, 501)


def test_generators_match_config_names() -> None:
    from evaluator import generators
    assert set(generators._GENERATORS) == set(config.INPUT_GENERATORS)


def test_generator_formats() -> None:
    assert generate("int_n", 7) == "7\n"
    lines = generate("array_n", 50).split("\n")
    assert lines[0] == "50" and len(lines[1].split()) == 50
    assert all(-1000 <= int(x) <= 1000 for x in lines[1].split())
    numbers = [int(x) for x in generate("sorted_array_n", 50).split("\n")[1].split()]
    assert numbers == sorted(numbers) and len(numbers) == 50
    text = generate("string_n", 30).split("\n")
    assert text[0] == "30" and len(text[1]) == 30 and text[1].islower() and text[1].isalpha()


def test_generator_errors_are_turkish_value_errors() -> None:
    with pytest.raises(ValueError, match="Bilinmeyen"):
        generate("yok", 10)
    with pytest.raises(ValueError, match="en az 2"):
        generate("int_n", -1)


@pytest.mark.parametrize("name", list(config.INPUT_GENERATORS))
def test_generator_size_limits(name: str) -> None:
    from evaluator import generators
    assert generators.max_size(name) == generators.MAX_N[name]
    for bad in (0, 1):
        with pytest.raises(ValueError, match="en az 2"):
            generators.check_size(name, bad)
    with pytest.raises(ValueError, match="en fazla"):
        generators.check_size(name, generators.MAX_N[name] + 1)
    generators.check_size(name, 2)
    generators.check_size(name, generators.MAX_N[name])   # sınırın kendisi geçerli (metin üretilmez)


def test_generate_rejects_huge_array_without_building_it() -> None:
    with pytest.raises(ValueError, match="en fazla"):
        generate("array_n", 256_000_000)
    assert generate("int_n", 2_000_000_000) == "2000000000\n"


# --- Ölçüm mantığı (run_program taklit edilir, gcc gerekmez) ---

class FakeRuns:
    """run_program yerine geçer: sırayla verilen (durum, süre_ms, bellek_kb) sonuçlarını döner.

    Liste biterse son sonucu tekrarlar. Sahte saat her çalıştırmada 1 saniye ilerler.
    """

    def __init__(self, results: list[tuple[str, float, int]]) -> None:
        self.results = results
        self.calls = 0

    def __call__(self, exe, input_text, limits=None, cancel=None):
        status, wall_ms, memory_kb = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        return SimpleNamespace(status=status, wall_ms=wall_ms, peak_memory_kb=memory_kb)

    def clock(self) -> float:
        return float(self.calls)


@pytest.fixture
def patch_measure(monkeypatch: pytest.MonkeyPatch):
    from evaluator import complexity

    def install(results: list[tuple[str, float, int]]) -> FakeRuns:
        fake = FakeRuns(results)
        monkeypatch.setattr(complexity, "run_program", fake)
        monkeypatch.setattr(complexity, "measure_baseline", lambda: BASE)
        monkeypatch.setattr(complexity, "time", SimpleNamespace(perf_counter=fake.clock))
        return fake
    return install


def test_slow_first_repeat_does_not_stop_measurement(patch_measure) -> None:
    from evaluator.complexity import measure
    # Isınma, sonra her boyutta: ilk tekrar 600 ms (anlık yavaşlık), sonrakiler 100 ms.
    fake = patch_measure([("ok", 5.0, 700)] + [("ok", 600.0, 700), ("ok", 100.0, 700), ("ok", 100.0, 700)] * 3)
    result = measure("exe", "int_n", [1000, 2000, 4000], budget_sec=1000)
    assert [p["n"] for p in result.points] == [1000, 2000, 4000]
    assert all(p["time_ms"] == 100.0 and p["status"] == "ok" for p in result.points)
    assert fake.calls == 1 + 3 * 3          # ısınma + 3 boyut x 3 tekrar
    assert result.complete


def test_min_time_over_stop_threshold_stops_larger_sizes(patch_measure) -> None:
    from evaluator.complexity import measure
    fake = patch_measure([("ok", 5.0, 700)] + [("ok", 700.0, 700)] * 20)
    result = measure("exe", "int_n", [1000, 2000, 4000], budget_sec=1000)
    assert [p["n"] for p in result.points] == [1000]
    assert fake.calls == 1 + 3
    assert result.complete                    # bütçe yüzünden değil, durma eşiği yüzünden bitti


def test_budget_cut_is_insufficient_not_constant(patch_measure) -> None:
    from evaluator.complexity import measure
    patch_measure([("ok", 7.0, 700)])         # hepsi eşiğin altında (taban 6 ms)
    sizes = [1000, 2000, 4000, 8000, 16000, 32000]
    result = measure("exe", "int_n", sizes, budget_sec=11)
    assert len(result.points) == 3 and not result.complete
    analysis = analyze_measurements(result, "O(n)", "O(1)")
    assert analysis["time"]["complexity"] is None and analysis["time"]["cause"] == "insufficient"
    assert analysis["fit"]["time"] == 0.5
    # Aynı noktalar bütçe kesilmeden gelseydi sabit sayılırdı:
    full = analyze_measurements(Measurements(BASE, result.points, complete=True), "O(n)", "O(1)")
    assert full["time"]["complexity"] == "O(1)"


def test_no_run_starts_when_budget_is_already_over(patch_measure) -> None:
    from evaluator.complexity import measure
    fake = patch_measure([("ok", 7.0, 700)])
    result = measure("exe", "int_n", [1000, 2000], budget_sec=0)
    assert fake.calls == 0 and result.points == [] and not result.complete


def test_failed_point_shows_failed_run_time(patch_measure) -> None:
    from evaluator.complexity import measure
    patch_measure([("ok", 5.0, 700), ("ok", 8.0, 700), ("runtime_error", 300.0, 900)])
    result = measure("exe", "int_n", [1000, 2000], budget_sec=1000)
    assert result.points == [{"n": 1000, "time_ms": 300.0, "memory_kb": 900, "status": "runtime_error"}]


def test_time_limit_point_shows_timeout_duration(patch_measure) -> None:
    from evaluator.complexity import measure
    patch_measure([("ok", 5.0, 700), ("ok", 10.0, 700), ("time_limit", 2000.0, 800)])
    result = measure("exe", "int_n", [1000, 2000], budget_sec=1000)
    assert result.points[0]["time_ms"] == 2000.0 and result.points[0]["status"] == "time_limit"


# --- analyze_code.py ---

def test_analyze_code_json_write_error_is_turkish(monkeypatch: pytest.MonkeyPatch, tmp_path, capsys) -> None:
    import contextlib
    from scripts import analyze_code

    source = tmp_path / "a.c"
    source.write_text("int main(void){return 0;}", encoding="utf-8")

    @contextlib.contextmanager
    def fake_compile(code):
        yield SimpleNamespace(ok=True, exe_path="exe", output="")

    fake_result = {"baseline": {"time_ms": 1.0, "memory_kb": 1}, "points": [],
                   "time": {"complexity": None, "slope": None, "valid_points": 0, "note": None, "cause": None},
                   "space": {"complexity": None, "slope": None, "valid_points": 0, "note": None, "cause": None},
                   "fit": {"time": None, "space": None, "combined": None}}
    monkeypatch.setattr(analyze_code, "compile_c", fake_compile)
    monkeypatch.setattr(analyze_code.complexity, "analyze", lambda *a, **k: fake_result)
    # Çıktı yolu bir klasör olduğu için yazma başarısız olur.
    code = analyze_code.main([str(source), "--generator", "int_n", "--sizes", "10,20", "--json", str(tmp_path)])
    captured = capsys.readouterr()
    assert code == 2
    assert "JSON dosyası yazılamadı" in captured.err and "Traceback" not in captured.err


def test_analyze_code_rejects_oversized_n(tmp_path, capsys) -> None:
    from scripts import analyze_code

    source = tmp_path / "a.c"
    source.write_text("int main(void){return 0;}", encoding="utf-8")
    code = analyze_code.main([str(source), "--generator", "array_n", "--sizes", "1000,256000000"])
    assert code == 2 and "en fazla" in capsys.readouterr().err


def test_fast_computer_uses_lower_floor() -> None:
    """40 öğrencilik koşudan gerçek ölçüm: 3. nokta 19,9 ms ile eşiğin hemen altında kalmıştı."""
    times = {64000: 7.7, 128000: 12.9, 256000: 22.9, 512000: 43.5, 1024000: 84.0}
    points = [{"n": n, "time_ms": t, "memory_kb": 660, "status": "ok"} for n, t in times.items()]
    result = analyze_measurements(Measurements(Baseline(3.0, 656), points), "O(n)", "O(1)")
    assert result["time"]["complexity"] in ("O(n)", "O(n log n)") and result["fit"]["time"] == 1.0
    # Hiçbir nokta 20 ms'yi geçmiyorsa kural değişmez: O(1)
    small = [{**point, "time_ms": 12.0} for point in points]
    assert analyze_measurements(Measurements(Baseline(3.0, 656), small), "O(n)", "O(1)")["time"]["complexity"] == "O(1)"


# --- Gerçek ölçüm (gcc gerekir) ---

LINEAR_C = r"""
#include <stdio.h>
int main(void) {
    long long n; scanf("%lld", &n);
    volatile long long sum = 0;
    for (long long i = 0; i < n; i++) sum += i;
    printf("%lld\n", sum);
    return 0;
}
"""
QUADRATIC_C = r"""
#include <stdio.h>
int main(void) {
    long long n; scanf("%lld", &n);
    volatile long long sum = 0;
    for (long long i = 0; i < n; i++)
        for (long long j = 0; j < n; j++) sum += j;
    printf("%lld\n", sum);
    return 0;
}
"""


def measure_source(code: str, sizes: list[int]) -> dict:
    with compile_c(code) as compiled:
        assert compiled.ok, compiled.output
        return analyze(compiled.exe_path, "int_n", sizes, None, None, budget_sec=15)


@pytest.mark.slow
@needs_gcc
def test_real_programs_linear_and_quadratic_are_separated() -> None:
    linear = measure_source(LINEAR_C, [16_000_000, 32_000_000, 64_000_000, 128_000_000, 256_000_000])
    quadratic = measure_source(QUADRATIC_C, [3000, 4000, 6000, 8000, 12000, 16000])
    # Bilgisayar meşgulse O(n), O(n log n) görünebilir (docs/OLCUM_NOTLARI.md); önemli olan kareselden ayrılması.
    assert linear["time"]["complexity"] in ("O(n)", "O(n log n)"), linear
    assert quadratic["time"]["complexity"] == "O(n^2)", quadratic
    assert linear["space"]["complexity"] == "O(1)"
