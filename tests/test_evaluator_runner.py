"""evaluator: derleme, yasak kontrolü ve güvenli çalıştırma testleri (F1).

gcc gerektiren testler gcc yoksa atlanır. Sınırlar kısa tutulur; dosyanın tamamı birkaç saniyede biter.
"""

import os
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from pathlib import Path

import pytest

from evaluator import compiler, runner
from evaluator.compiler import CompilerMissingError, check_banned, compile_c
from evaluator.runner import (
    EvaluationCancelled, RunLimits, TestCaseSpec, outputs_match, prepare_input, run_program, run_tests,
)

IS_WINDOWS = os.name == "nt"
needs_gcc = pytest.mark.skipif(compiler.find_gcc() is None, reason="gcc bulunamadı")
windows_only = pytest.mark.skipif(not IS_WINDOWS, reason="Job Object sadece Windows'ta")

FAST = RunLimits(time_limit_ms=1000, memory_limit_mb=64)

SUM_OK = r"""
#include <stdio.h>
int main(void) { int a, b; scanf("%d %d", &a, &b); printf("%d\n", a + b); return 0; }
"""
SUM_WRONG = SUM_OK.replace("a + b", "a + b + 1")
INFINITE = "int main(void) { volatile int x = 0; for (;;) x++; }"
NULL_WRITE = "int main(void) { int *p = 0; *p = 5; return 0; }"
BIG_MALLOC = r"""
#include <stdlib.h>
#include <string.h>
int main(void) { size_t n = (size_t)1 << 30; char *p = malloc(n); memset(p, 1, n); return p[5]; }
"""
FILL_MEMORY = r"""
#include <stdlib.h>
#include <string.h>
int main(void) { for (;;) { char *p = malloc(1 << 20); if (!p) return 1; memset(p, 1, 1 << 20); } }
"""
FLOOD_OUTPUT = r"""
#include <stdio.h>
int main(void) { for (int i = 0; i < 10 * 1024 * 1024 / 16; i++) fputs("0123456789abcde\n", stdout); return 0; }
"""
TRAILING_SPACES = r"""
#include <stdio.h>
int main(void) { printf("1 2 3   \n4\t\n\n\n"); return 0; }
"""
# Gelen byte'ları sayar, ilk ve son byte'ın kodunu yazar.
ECHO_BYTES = r"""
#include <stdio.h>
int main(void) { int c, first = -1, last = -1, count = 0;
  while ((c = getchar()) != EOF) { if (first < 0) first = c; last = c; count++; }
  printf("%d %d %d\n", count, first, last); return 0; }
"""


@pytest.fixture
def build() -> Iterator[Callable[[str], Path]]:
    """Kodu derleyip exe yolunu veren yardımcı; test bitince geçici klasörler silinir."""
    with ExitStack() as stack:
        def _build(code: str) -> Path:
            result = stack.enter_context(compile_c(code))
            assert result.ok, result.output
            return result.exe_path
        yield _build


# --- gcc gerektirmeyen testler ---

def test_check_banned_finds_calls_and_headers_with_line_numbers() -> None:
    code = '#include <stdio.h>\n#include <windows.h>\nint main(void) {\n  system("dir");\n  FILE *f = fopen("a", "r");\n}\n'
    assert check_banned(code) == [
        "Satır 2: bu başlık sınavda kullanılamaz: #include <windows.h>",
        "Satır 4: 'system' kullanımı sınavda yasaktır.",
        "Satır 5: 'fopen' kullanımı sınavda yasaktır.",
    ]


def test_check_banned_ignores_comments_strings_and_similar_names() -> None:
    code = (
        '// system("dir") burada sadece yorum\n'
        '/* fopen\n popen */\n'
        'int main(void) { int open = 1, remove = 2; int subsystem(void);\n'
        '  printf("system(\\"x\\") fopen"); char c = \'"\'; return open + remove; }\n'
    )
    assert check_banned(code) == []


def test_check_banned_variants() -> None:
    assert check_banned("int main(){ _execvp(0,0); }") == ["Satır 1: '_execvp' kullanımı sınavda yasaktır."]
    assert check_banned("int main(){ CreateProcessA(0); }") == [
        "Satır 1: 'CreateProcessA' kullanımı sınavda yasaktır."]
    assert check_banned('#include "Unistd.h"\nint x;') == [
        'Satır 1: bu başlık sınavda kullanılamaz: #include "Unistd.h"']
    assert check_banned("int main(){ __asm__(\"nop\"); }") == ["Satır 1: '__asm__' kullanımı sınavda yasaktır."]
    # Yorum satır sayısını bozmuyor: yasak kullanım doğru satırda raporlanıyor.
    assert check_banned("/* a\nb\nc */\nint main(){ system (\"x\"); }") == [
        "Satır 4: 'system' kullanımı sınavda yasaktır."]


def test_outputs_match_rules() -> None:
    assert outputs_match("5\n", "5")
    assert outputs_match("1 2\n3\n", "1 2   \r\n3\t\r\n\r\n\r\n")
    assert not outputs_match("5", "6")
    assert not outputs_match("1 2", "1  2")          # satır içindeki boşluk önemli
    assert not outputs_match("1\n2", "1\n\n2")       # aradaki boş satır önemli


def test_prepare_input_no_bom_unix_newlines_and_trailing_newline() -> None:
    assert prepare_input("\ufeff3\r\n1 2 3") == b"3\n1 2 3\n"
    assert prepare_input("5\n") == b"5\n"
    assert prepare_input("ç") == "ç\n".encode("utf-8")


def test_find_gcc_prefers_env_variable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = tmp_path / "gcc.exe"
    fake.write_text("")
    monkeypatch.setenv("LABSINAV_GCC", str(fake))
    assert compiler.find_gcc() == fake


def test_compile_without_gcc_raises_turkish_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compiler, "find_gcc", lambda: None)
    with pytest.raises(CompilerMissingError, match="derleyicisi"):
        compile_c("int main(void) { return 0; }")


def test_banned_code_is_not_compiled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compiler, "find_gcc", lambda: pytest.fail("gcc çağrılmamalıydı"))
    with compile_c('#include <stdlib.h>\nint main(void) { system("dir"); return 0; }') as result:
        assert not result.ok
        assert result.exe_path is None and result.work_dir is None
        assert result.output == "Satır 2: 'system' kullanımı sınavda yasaktır."


def test_remove_old_dirs_keeps_recent(tmp_path: Path) -> None:
    old, recent = tmp_path / "c_old", tmp_path / "c_new"
    old.mkdir()
    recent.mkdir()
    two_days_ago = time.time() - 2 * 24 * 3600
    os.utime(old, (two_days_ago, two_days_ago))
    assert compiler.remove_old_dirs(tmp_path) == 1
    assert not old.exists() and recent.exists()


def test_clean_compiler_output_hides_paths_and_truncates() -> None:
    work = Path(r"C:\Temp\labsinav\c_abc")
    raw = (r"C:\Temp\labsinav\c_abc\main.c:3:1: error: x" + "\n"
           r"C:/mingw64/bin/../lib/gcc/x86_64/16/../../../../x86_64-w64-mingw32/bin/ld.exe: undefined")
    cleaned = compiler.clean_compiler_output(raw, work)
    assert cleaned == "main.c:3:1: error: x\nld: undefined"
    long = compiler.clean_compiler_output("e" * 10_000, work)
    assert len(long) <= compiler.MAX_COMPILE_OUTPUT_CHARS and long.endswith(compiler.TRUNCATED_NOTE)


# --- F1-D: başlık izin listesi, satır aşan yasaklar, çıktı sınırı, süreli bekleme ---

ALL_ALLOWED_HEADERS = "".join(f"#include <{name}>\n" for name in sorted(compiler.ALLOWED_HEADERS))


def test_allowed_headers_pass() -> None:
    code = ALL_ALLOWED_HEADERS + "#  include<stdio.h>  // yorum\nint main(void) { return 0; }\n"
    assert check_banned(code) == []


@pytest.mark.parametrize("line", [
    '#include "stdio.h"',                     # tırnaklı biçim
    '#include "C:/LabSinav/data/labsinav.db"',  # sunucudaki dosya
    "#include <../data/labsinav.db>",         # göreli yol
    "#include <C:/Windows/win.ini>",          # mutlak yol
    "#include <sys/socket.h>",                # listede yok
    "#include <windows.h>",
    "#include HEADER",                        # makroyla include
    '#embed "secret.txt"',                    # gcc 16: dosyayı programın içine gömer
    "#import <stdio.h>",
    "#include_next <stdio.h>",
])
def test_disallowed_includes_are_rejected(line: str) -> None:
    code = "#include <stdio.h>\n" + line + "\nint main(void) { return 0; }\n"
    assert check_banned(code) == [f"Satır 2: bu başlık sınavda kullanılamaz: {line}"]


def test_include_tricks_are_rejected_with_correct_line_numbers() -> None:
    # digraf (%:) ve trigraf (??=) "#" demektir; "\" + satır sonu iki satırı birleştirir.
    assert check_banned('int a;\n%:include "x.db"\n') == [
        'Satır 2: bu başlık sınavda kullanılamaz: #include "x.db"']
    assert check_banned('??=include "x.db"\n')[0].startswith("Satır 1: bu başlık")
    spliced = '#inc\\\nlude "x.db"\nint main(void) {\n system("dir"); }\n'
    assert check_banned(spliced) == [
        'Satır 1: bu başlık sınavda kullanılamaz: #include "x.db"',
        "Satır 4: 'system' kullanımı sınavda yasaktır.",   # birleştirme sonraki satırları kaydırmadı
    ]
    assert check_banned('#inc??/\nlude "x.db"\n')[0].startswith("Satır 1: bu başlık")


def test_banned_call_split_across_lines_is_found() -> None:
    code = "#include <stdlib.h>\nint main(void) {\n  system\n  (\"dir\");\n  sys\\\ntem(\"dir\");\n}\n"
    assert check_banned(code) == [
        "Satır 3: 'system' kullanımı sınavda yasaktır.",   # eşleşmenin başladığı satır
        "Satır 5: 'system' kullanımı sınavda yasaktır.",   # "\" ile bölünmüş
    ]


def test_token_paste_and_pragma_are_banned() -> None:
    code = "#define J(a, b) a ## b\n#pragma once\n  #  pragma GCC optimize(\"O3\")\nint x;\n"
    assert check_banned(code) == [
        "Satır 1: '##' kullanımı sınavda yasaktır.",
        "Satır 2: '#pragma' kullanımı sınavda yasaktır.",
        "Satır 3: '#pragma' kullanımı sınavda yasaktır.",
    ]
    assert check_banned('int main(void) { printf("## #pragma"); return 0; }') == []


def test_compile_output_capped_even_with_10000_banned_uses(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compiler, "find_gcc", lambda: pytest.fail("gcc çağrılmamalıydı"))
    code = "int main(void) {\n" + 'system("x");\n' * 10_000 + "}\n"
    with compile_c(code) as result:
        assert not result.ok
        assert len(result.output) <= compiler.MAX_COMPILE_OUTPUT_CHARS
        assert result.output.startswith("Satır 2: 'system'")
        assert result.output.endswith(compiler.TRUNCATED_NOTE)


def test_limit_output() -> None:
    assert compiler.limit_output("kısa") == "kısa"
    exact = "x" * compiler.MAX_COMPILE_OUTPUT_CHARS
    assert compiler.limit_output(exact) == exact
    assert len(compiler.limit_output(exact + "y")) == compiler.MAX_COMPILE_OUTPUT_CHARS


def test_output_limit_wins_over_time_limit() -> None:
    raw = runner._RawRun(exit_code=0xDEAD, stdout=b"x" * 100, stopped_by="time", output_exceeded=True,
                         cpu_ms=0, wall_ms=1000, peak_memory_kb=100, memory_limit_hit=False)
    outcome = runner._to_outcome(raw, RunLimits(time_limit_ms=1000, memory_limit_mb=64, max_output_bytes=100))
    assert outcome.status == "runtime_error"
    assert "çok fazla çıktı" in outcome.message


class _StuckProcess:
    """wait() hep süre aşımı veren sahte süreç: bekleme süreli mi, kill() çağrılıyor mu?"""
    def __init__(self) -> None:
        self.waits: list[float | None] = []
        self.killed = False

    def wait(self, timeout: float | None = None) -> int:
        self.waits.append(timeout)
        raise subprocess.TimeoutExpired("prog.exe", timeout)

    def kill(self) -> None:
        self.killed = True


def test_wait_after_kill_never_waits_forever() -> None:
    proc = _StuckProcess()
    with pytest.raises(subprocess.TimeoutExpired):
        runner._wait_after_kill(proc)
    assert proc.killed
    assert proc.waits == [runner.KILL_WAIT_SEC, runner.KILL_WAIT_SEC]


def test_crash_messages_are_turkish() -> None:
    if IS_WINDOWS:
        assert runner.crash_message(0xC00000FD) == "Yığın taşması (sonsuz özyineleme?)"
        assert runner.crash_message(0xC0000135) == "Program hata koduyla bitti: 0XC0000135"
    assert runner.crash_message(1) == "Program hata koduyla bitti: 1 (main fonksiyonu 0 döndürmeli)"


# --- gcc gerektiren testler ---

@needs_gcc
def test_correct_and_wrong_programs(build: Callable[[str], Path]) -> None:
    tests = [TestCaseSpec("2 3", "5\n"), TestCaseSpec("10 -4\n", "6", hidden=True)]
    ok = run_tests(build(SUM_OK), tests, FAST)
    assert [t.status for t in ok] == ["passed", "passed"]
    assert [t.order for t in ok] == [1, 2] and ok[1].hidden
    assert ok[0].actual_output.strip() == "5" and ok[0].message is None
    assert ok[0].time_ms > 0 and ok[0].memory_kb > 0

    wrong = run_tests(build(SUM_WRONG), tests, FAST)
    assert [t.status for t in wrong] == ["wrong_answer", "wrong_answer"]
    assert wrong[0].actual_output.strip() == "6"


@needs_gcc
def test_compile_error_shows_main_c_not_temp_path() -> None:
    with compile_c("int main(void) { int x = 1 return x; }") as result:
        assert not result.ok and result.exe_path is None
        assert "main.c" in result.output and "error" in result.output
        root = str(compiler.temp_root()).lower()
        assert root not in result.output.lower()
        assert root.replace("\\", "/") not in result.output.lower()


@needs_gcc
def test_all_allowed_headers_compile() -> None:
    with compile_c(ALL_ALLOWED_HEADERS + "int main(void) { return 0; }\n") as result:
        assert result.ok, result.output


@needs_gcc
def test_work_dir_removed_after_with_block() -> None:
    with compile_c(SUM_OK) as result:
        assert result.ok and result.exe_path.is_file()
        assert result.exe_path.parent == result.work_dir
        assert str(result.work_dir).isascii()
    assert not result.work_dir.exists()


@needs_gcc
@windows_only
def test_infinite_loop_hits_time_limit_and_process_dies(build: Callable[[str], Path]) -> None:
    exe = build(INFINITE)
    started = time.perf_counter()
    outcome = run_program(exe, "", RunLimits(time_limit_ms=500, memory_limit_mb=64))
    assert outcome.status == "time_limit"
    assert "500 ms" in outcome.message
    assert time.perf_counter() - started < 2.0
    os.remove(exe)   # Windows çalışan exe'yi silmeye izin vermez: silinebiliyorsa süreç gerçekten öldü
    assert not exe.exists()


@needs_gcc
def test_cancel_event_stops_program(build: Callable[[str], Path]) -> None:
    exe = build(INFINITE)
    cancel = threading.Event()
    threading.Timer(0.2, cancel.set).start()
    started = time.perf_counter()
    with pytest.raises(EvaluationCancelled):
        run_program(exe, "", RunLimits(time_limit_ms=5000, memory_limit_mb=64), cancel=cancel)
    assert time.perf_counter() - started < 1.5
    with pytest.raises(EvaluationCancelled):   # önceden iptal edilmişse hiç başlamaz
        run_tests(exe, [TestCaseSpec("", "")], FAST, cancel=cancel)


@needs_gcc
@windows_only
@pytest.mark.parametrize("code", [BIG_MALLOC, FILL_MEMORY], ids=["malloc_1gb", "fill_1mb_blocks"])
def test_memory_limit(build: Callable[[str], Path], code: str) -> None:
    outcome = run_program(build(code), "", FAST)
    assert outcome.status == "memory_limit"
    assert outcome.message == "Bellek sınırı aşıldı (64 MB)."
    assert outcome.peak_memory_kb <= 64 * 1024 + 64


@needs_gcc
def test_null_pointer_is_runtime_error_with_turkish_message(build: Callable[[str], Path]) -> None:
    [result] = run_tests(build(NULL_WRITE), [TestCaseSpec("", "0")], FAST)
    assert result.status == "runtime_error"
    assert result.message.startswith("Bellek erişim hatası")


@needs_gcc
def test_huge_output_is_cut_and_program_stopped(build: Callable[[str], Path]) -> None:
    limits = RunLimits(time_limit_ms=3000, memory_limit_mb=64, max_output_bytes=64_000)
    started = time.perf_counter()
    outcome = run_program(build(FLOOD_OUTPUT), "", limits)
    assert time.perf_counter() - started < 2.0          # süre sınırını beklemeden durduruldu
    assert outcome.status == "runtime_error"
    assert "çok fazla çıktı" in outcome.message
    assert len(outcome.stdout.encode("utf-8")) <= 64_000


@needs_gcc
def test_crlf_and_trailing_spaces_still_pass(build: Callable[[str], Path]) -> None:
    [result] = run_tests(build(TRAILING_SPACES), [TestCaseSpec("", "1 2 3\n4")], FAST)
    assert result.status == "passed"


@needs_gcc
def test_stdin_has_no_bom_and_ends_with_newline(build: Callable[[str], Path]) -> None:
    exe = build(ECHO_BYTES)
    # "AB" → programa "AB\n" gider: 3 byte, ilk 'A' (65), son '\n' (10). BOM olsaydı ilk byte 239 olurdu.
    assert run_program(exe, "AB", FAST).stdout.split() == ["3", "65", "10"]
    assert run_program(exe, "\ufeffA\r\nB\r\n", FAST).stdout.split() == ["4", "65", "10"]
