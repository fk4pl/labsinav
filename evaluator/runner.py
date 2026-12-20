"""Derlenmiş programı test case'lerle, süre/bellek sınırıyla çalıştırma. (Sahibi: D — FİNAL)

Bir çalıştırmanın adımları (docs/PROMPTLAR_FINAL.md K5, ölçüm kararları docs/OLCUM_NOTLARI.md):
  1. Girdi hazırlanır: UTF-8, BOM'suz, satır sonları "\\n", en sonda "\\n".
  2. Program başlatılır. Windows'ta Job Object içinde (sandbox_win): bellek sınırı, alt süreç yasağı.
  3. Girdi ayrı bir thread'de yazılır, çıktı ayrı bir thread'de en fazla max_output_bytes okunur.
  4. Ana thread bekler; süre sınırı dolarsa, çıktı sınırı aşılırsa veya iptal istenirse program öldürülür.
  5. Sonuç RunOutcome'a çevrilir: ok / time_limit / memory_limit / runtime_error.
run_tests bunu her test için sırayla yapar ve çıktıyı beklenenle karşılaştırır (passed / wrong_answer).

Süre = duvar saati (program başladığı andan bittiği ana kadar). CPU zamanı Windows'ta 15,6 ms'lik adımlarla
ölçüldüğü için sadece bilgi olarak saklanır (cpu_ms).
"""

import os
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal

from shared import config

IS_WINDOWS = os.name == "nt"
if IS_WINDOWS:
    from evaluator import sandbox_win

POLL_SEC = 0.02              # bekleme döngüsü iptal/çıktı sınırını bu aralıkla kontrol eder
THREAD_JOIN_SEC = 2.0        # program öldükten sonra okuma/yazma thread'lerini en fazla bu kadar bekle
KILL_WAIT_SEC = 5.0          # öldürülen programın bitmesi en fazla bu kadar beklenir (iki deneme)
MEMORY_LIMIT_RATIO = 0.95    # tepe bellek sınırın bu oranına ulaştıysa "bellek sınırı aşıldı" sayılır

RunStatus = Literal["ok", "time_limit", "memory_limit", "runtime_error"]
TestStatus = Literal["passed", "wrong_answer", "time_limit", "memory_limit", "runtime_error"]

# Windows çökme kodları (NTSTATUS) → Türkçe açıklama.
CRASH_MESSAGES = {
    0xC0000005: "Bellek erişim hatası (geçersiz işaretçi / dizi taşması)",
    0xC00000FD: "Yığın taşması (sonsuz özyineleme?)",
    0xC0000094: "Sıfıra bölme",
    0xC0000095: "Tam sayı taşması (ör. INT_MIN / -1)",
    0xC000001D: "Geçersiz işlemci komutu",
    0xC0000409: "Program kendini acil durdurdu (yığın bozulması veya abort)",
}
MEMORY_EXIT_CODES = {0xC0000017}   # STATUS_NO_MEMORY: bellek ayrılamadı
# Linux'ta çökme sinyali (returncode = -sinyal) → Türkçe açıklama.
SIGNAL_MESSAGES = {
    11: CRASH_MESSAGES[0xC0000005],   # SIGSEGV
    8: "Sıfıra bölme / aritmetik hata",  # SIGFPE
    6: "Program abort() ile durdu",   # SIGABRT
}


class EvaluationCancelled(Exception):
    """Çalıştırma dışarıdan iptal edildi (ör. sunucu kapanıyor). Bir test sonucu değildir."""


class PlatformNotSupportedError(RuntimeError):
    """Bu işletim sisteminde kod çalıştırılamıyor."""

    def __init__(self) -> None:
        super().__init__("Kod değerlendirme şu an sadece Windows ve Linux'ta destekleniyor.")


# ÖZELLİK: Zaman ve bellek sınırı — Bir çalıştırmanın süre ve bellek sınırları.
@dataclass(frozen=True)
class RunLimits:
    time_limit_ms: int = config.DEFAULT_TIME_LIMIT_MS
    memory_limit_mb: int = config.DEFAULT_MEMORY_LIMIT_MB
    max_output_bytes: int = config.MAX_OUTPUT_BYTES


@dataclass
class RunOutcome:
    """Tek bir çalıştırmanın sonucu. status="ok": program 0 ile bitti (çıktı henüz karşılaştırılmadı)."""
    status: RunStatus
    exit_code: int | None
    stdout: str
    cpu_ms: float
    wall_ms: float
    peak_memory_kb: int
    message: str | None


@dataclass(frozen=True)
class TestCaseSpec:
    __test__ = False   # pytest adı "Test" ile başlıyor diye bunu test sınıfı sanmasın
    input: str
    expected_output: str
    hidden: bool = False


@dataclass
class TestOutcome:
    """Bir testin sonucu; alanlar code_results.tests_json biçimiyle aynıdır (K3)."""
    __test__ = False
    order: int
    hidden: bool
    status: TestStatus
    time_ms: float
    memory_kb: int
    message: str | None
    actual_output: str


@dataclass
class _RawRun:
    """Platforma özel çalıştırmanın ham sonucu; _to_outcome bunu RunOutcome'a çevirir."""
    exit_code: int | None
    stdout: bytes
    stopped_by: str | None       # None: kendisi bitti, "time": süre doldu, "output": çıktı sınırı aşıldı
    output_exceeded: bool
    cpu_ms: float
    wall_ms: float
    peak_memory_kb: int
    memory_limit_hit: bool


# --- Girdi / çıktı yardımcıları ---

def prepare_input(text: str) -> bytes:
    """Test girdisini programa verilecek byte'lara çevirir: BOM'suz UTF-8, "\\n" satır sonları, sonda "\\n"."""
    text = text.lstrip("﻿").replace("\r\n", "\n")
    if not text.endswith("\n"):
        text += "\n"
    return text.encode("utf-8")


def normalize_output(text: str) -> str:
    """Karşılaştırma için çıktıyı sadeleştirir: "\\r\\n" → "\\n", satır sonu boşlukları ve sondaki boş satırlar silinir."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


# ÖZELLİK: Test çalıştırma — Beklenen ve gerçek çıktıyı (satır sonu farklarını yok sayarak) karşılaştırır.
def outputs_match(expected: str, actual: str) -> bool:
    """Programın çıktısı beklenen çıktıyla aynı mı? (K5 kuralı: satır sonu boşlukları önemsiz.)"""
    return normalize_output(expected) == normalize_output(actual)


class _OutputReader(threading.Thread):
    """Programın çıktısını ayrı thread'de okur; en fazla `limit` byte saklar.

    Sınır aşılınca okumayı bırakır ve `exceeded` bayrağını kaldırır; ana thread programı öldürür.
    Böylece 10 MB çıktı basan bir program sunucunun belleğini şişiremez.
    """

    def __init__(self, pipe: IO[bytes], limit: int) -> None:
        super().__init__(daemon=True)
        self.pipe = pipe
        self.limit = limit
        self.data = bytearray()
        self.exceeded = False

    def run(self) -> None:
        try:
            while chunk := self.pipe.read1(65536):
                self.data += chunk
                if len(self.data) > self.limit:
                    del self.data[self.limit:]
                    self.exceeded = True
                    return
        except (OSError, ValueError):
            pass   # program öldürüldü, boru kapandı


def _start_writer(pipe: IO[bytes], data: bytes) -> threading.Thread:
    """Girdiyi ayrı thread'de yazar ve boruyu kapatır (program EOF görür).

    Ayrı thread şart: program girdiyi okumadan beklerse ana thread burada takılmasın.
    """
    def write() -> None:
        try:
            pipe.write(data)
            pipe.close()
        except OSError:
            pass   # program girdinin tamamını okumadan bitti/öldürüldü; sorun değil

    thread = threading.Thread(target=write, daemon=True)
    thread.start()
    return thread


def _wait_for_exit(has_exited: Callable[[float], bool], deadline: float,
                   reader: _OutputReader, cancel: threading.Event | None) -> str | None:
    """Program bitene kadar bekler. Kendisi bittiyse None, değilse durdurma sebebini döner:
    "time" (süre doldu), "output" (çıktı sınırı aşıldı), "cancel" (iptal istendi)."""
    while True:
        remaining = deadline - time.perf_counter()
        if remaining <= 0:
            return "time"
        if cancel is not None and cancel.is_set():
            return "cancel"
        if reader.exceeded:
            return "output"
        if has_exited(min(POLL_SEC, remaining)):
            return None


def _popen_has_exited(proc: subprocess.Popen) -> Callable[[float], bool]:
    """proc.wait'i "en fazla şu kadar bekle, bitti mi?" sorusuna çeviren küçük yardımcı."""
    def has_exited(timeout: float) -> bool:
        try:
            proc.wait(timeout=timeout)
            return True
        except subprocess.TimeoutExpired:
            return False
    return has_exited


# --- Windows: Job Object ile çalıştırma ---

def _run_windows(exe: Path, data: bytes, limits: RunLimits, cancel: threading.Event | None) -> _RawRun:
    job = sandbox_win.create_job(limits.memory_limit_mb)
    process_handle = None
    try:
        proc, process_handle = sandbox_win.start_in_job(job, exe)
        started = time.perf_counter()        # Defender taraması bitti, program şimdi başlıyor
        reader = _OutputReader(proc.stdout, limits.max_output_bytes)
        reader.start()
        writer = _start_writer(proc.stdin, data)
        stopped_by = _wait_for_exit(_popen_has_exited(proc), started + limits.time_limit_ms / 1000,
                                    reader, cancel)
        wall_ms = (time.perf_counter() - started) * 1000
        if stopped_by is not None:
            sandbox_win.terminate(job)
            _wait_after_kill(proc)
        _join_io(reader, writer, proc)
        if stopped_by == "cancel":
            raise EvaluationCancelled()
        return _RawRun(
            exit_code=proc.returncode & 0xFFFFFFFF, stdout=bytes(reader.data), stopped_by=stopped_by,
            output_exceeded=reader.exceeded, cpu_ms=sandbox_win.cpu_time_ms(process_handle),
            wall_ms=wall_ms, peak_memory_kb=sandbox_win.peak_memory_kb(job),
            memory_limit_hit=sandbox_win.memory_limit_hit(job),
        )
    finally:
        sandbox_win.close(job, process_handle)   # KILL_ON_JOB_CLOSE: hata olsa bile program arkada kalmaz


def _wait_after_kill(proc: subprocess.Popen) -> None:
    """Öldürülen programın bitmesini süreli bekler: KILL_WAIT_SEC, olmazsa proc.kill() + bir KILL_WAIT_SEC daha.

    Yine bitmezse subprocess.TimeoutExpired yukarı çıkar (sonsuza kadar beklemek yerine hata).
    """
    try:
        proc.wait(timeout=KILL_WAIT_SEC)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=KILL_WAIT_SEC)


def _join_io(reader: _OutputReader, writer: threading.Thread, proc: subprocess.Popen) -> None:
    """Okuma/yazma thread'lerinin bitmesini kısa süre bekler ve işi biten thread'in borusunu kapatır.

    Thread hâlâ çalışıyorsa borusuna dokunulmaz: Windows'ta okunmakta olan boruyu kapatmaya çalışmak
    takılabilir. Thread'ler daemon olduğu için kalsalar bile uygulamanın kapanmasını engellemez.
    """
    for thread, pipe in ((reader, proc.stdout), (writer, proc.stdin)):
        thread.join(THREAD_JOIN_SEC)
        if thread.is_alive():
            continue
        try:
            pipe.close()
        except OSError:
            pass


# --- Linux: en iyi çaba (K5). Hedef platform Windows; bu dal Windows'ta test edilmez. ---

# ÖZELLİK: Zaman ve bellek sınırı — Linux/macOS'ta programı süre ve bellek sınırıyla çalıştırır.
def _run_posix(exe: Path, data: bytes, limits: RunLimits, cancel: threading.Event | None) -> _RawRun:
    import resource

    limit_bytes = limits.memory_limit_mb * 1024 * 1024

    def limit_memory() -> None:   # çocuk süreçte, program başlamadan önce çalışır
        resource.setrlimit(resource.RLIMIT_AS, (limit_bytes, limit_bytes))

    proc = subprocess.Popen([str(exe)], cwd=exe.parent, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, preexec_fn=limit_memory)
    started = time.perf_counter()
    exited = threading.Event()
    usage: dict[str, object] = {}

    def wait4() -> None:          # os.wait4 hem bitişi bekler hem CPU zamanını ve tepe belleği verir
        _, status, rusage = os.wait4(proc.pid, 0)
        usage["status"], usage["rusage"] = status, rusage
        exited.set()

    threading.Thread(target=wait4, daemon=True).start()
    reader = _OutputReader(proc.stdout, limits.max_output_bytes)
    reader.start()
    writer = _start_writer(proc.stdin, data)
    stopped_by = _wait_for_exit(exited.wait, started + limits.time_limit_ms / 1000, reader, cancel)
    wall_ms = (time.perf_counter() - started) * 1000
    if stopped_by is not None:
        proc.kill()
        if not exited.wait(KILL_WAIT_SEC):
            raise RuntimeError("Program durdurulamadı.")
    proc.returncode = os.waitstatus_to_exitcode(usage["status"])
    _join_io(reader, writer, proc)
    if stopped_by == "cancel":
        raise EvaluationCancelled()
    rusage = usage["rusage"]
    return _RawRun(
        exit_code=proc.returncode, stdout=bytes(reader.data), stopped_by=stopped_by,
        output_exceeded=reader.exceeded, cpu_ms=(rusage.ru_utime + rusage.ru_stime) * 1000,
        wall_ms=wall_ms, peak_memory_kb=rusage.ru_maxrss, memory_limit_hit=False,
    )


# --- Sonucu yorumlama ---

def crash_message(exit_code: int) -> str:
    """Çıkış kodunu Türkçe açıklamaya çevirir."""
    if IS_WINDOWS and exit_code in CRASH_MESSAGES:
        return CRASH_MESSAGES[exit_code]
    if not IS_WINDOWS and exit_code < 0 and -exit_code in SIGNAL_MESSAGES:
        return SIGNAL_MESSAGES[-exit_code]
    if exit_code >= 0xC0000000:
        return f"Program hata koduyla bitti: {exit_code:#010X}"
    return f"Program hata koduyla bitti: {exit_code} (main fonksiyonu 0 döndürmeli)"


def _to_outcome(raw: _RawRun, limits: RunLimits) -> RunOutcome:
    """Ham sonucu durum + Türkçe mesaja çevirir (K5'teki durum eşlemesi)."""
    status: RunStatus
    memory_full = raw.peak_memory_kb >= MEMORY_LIMIT_RATIO * limits.memory_limit_mb * 1024
    if raw.output_exceeded:   # süre de dolmuş olsa bile önce bu (K5)
        status = "runtime_error"
        message = f"Program çok fazla çıktı üretti (en fazla {limits.max_output_bytes:,} bayt).".replace(",", " ")
    elif raw.stopped_by == "time":
        status, message = "time_limit", f"Süre sınırı aşıldı ({limits.time_limit_ms} ms)."
    elif raw.memory_limit_hit or memory_full or raw.exit_code in MEMORY_EXIT_CODES:
        status, message = "memory_limit", f"Bellek sınırı aşıldı ({limits.memory_limit_mb} MB)."
    elif raw.exit_code == 0:
        status, message = "ok", None
    else:
        status, message = "runtime_error", crash_message(raw.exit_code)
    return RunOutcome(
        status=status, exit_code=raw.exit_code, message=message,
        stdout=raw.stdout.decode("utf-8", errors="replace"),
        cpu_ms=round(raw.cpu_ms, 1), wall_ms=round(raw.wall_ms, 1), peak_memory_kb=raw.peak_memory_kb,
    )


# --- Dışarıya açılan fonksiyonlar ---

def run_program(exe: Path, input_text: str, limits: RunLimits = RunLimits(),
                cancel: threading.Event | None = None) -> RunOutcome:
    """Programı verilen girdiyle, sınırlar içinde bir kez çalıştırır.

    cancel set edilirse program hemen öldürülür ve EvaluationCancelled fırlatılır (sunucu kapanışı, K9).
    """
    if cancel is not None and cancel.is_set():
        raise EvaluationCancelled()
    data = prepare_input(input_text)
    if IS_WINDOWS:
        raw = _run_windows(exe, data, limits, cancel)
    elif os.name == "posix":
        raw = _run_posix(exe, data, limits, cancel)
    else:
        raise PlatformNotSupportedError()
    return _to_outcome(raw, limits)


def run_test(order: int, exe: Path, test: TestCaseSpec, limits: RunLimits,
             cancel: threading.Event | None = None) -> TestOutcome:
    """Tek testi çalıştırır; program düzgün bittiyse çıktıyı beklenenle karşılaştırır."""
    outcome = run_program(exe, test.input, limits, cancel)
    status: TestStatus
    if outcome.status == "ok":
        status = "passed" if outputs_match(test.expected_output, outcome.stdout) else "wrong_answer"
    else:
        status = outcome.status
    return TestOutcome(order=order, hidden=test.hidden, status=status, time_ms=outcome.wall_ms,
                       memory_kb=outcome.peak_memory_kb, message=outcome.message,
                       actual_output=outcome.stdout)


# ÖZELLİK: Test çalıştırma — Derlenen programı her test girdisiyle çalıştırıp çıktıyı karşılaştırır.
def run_tests(exe: Path, tests: list[TestCaseSpec], limits: RunLimits,
              cancel: threading.Event | None = None) -> list[TestOutcome]:
    """Testleri sırayla çalıştırır (K5). order 1'den başlar."""
    return [run_test(order, exe, test, limits, cancel) for order, test in enumerate(tests, start=1)]
