"""C kodunu gcc ile derleme. (Sahibi: D — FİNAL)

Akış (docs/PROMPTLAR_FINAL.md K4):
  1. check_banned: kodda izin listesinde olmayan başlık veya yasak kullanım var mı? Varsa derlenmez.
  2. find_gcc: derleyiciyi bul (LABSINAV_GCC → tools/mingw → PATH). Yoksa CompilerMissingError.
  3. Her derleme için ASCII yollu geçici klasörde ayrı bir alt klasör açılır, main.c oraya yazılır,
     `gcc -std=c11 -O0 -Wall -static main.c -o prog.exe -lm` çalıştırılır.
  4. Sonuç CompileResult'tır; `with compile_c(code) as result:` bloğu bitince klasör silinir.

Bu modül veri tabanını bilmez; sunucu (server/services/code_eval.py) onu çağırır.
"""

import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from shared import config

IS_WINDOWS = os.name == "nt"
SOURCE_NAME = "main.c"
EXE_NAME = "prog.exe" if IS_WINDOWS else "prog"
MAX_COMPILE_OUTPUT_CHARS = 4000
TRUNCATED_NOTE = "\n… (çıktının devamı kısaltıldı)"
KILL_WAIT_SEC = 5   # süresi aşan gcc öldürülürken her adım en fazla bu kadar beklenir
OLD_DIR_AGE_SEC = 24 * 60 * 60  # bundan eski geçici klasörler (uygulama çökmüşse kalanlar) silinir

# -O0 şart: daha yüksek optimizasyonda gcc toplama döngüsünü formüle çevirip O(n)'i O(1) gösterebilir.
GCC_FLAGS = ["-std=c11", "-O0", "-Wall"] + (["-static"] if IS_WINDOWS else [])


class CompilerMissingError(RuntimeError):
    """Sunucuda gcc bulunamadı."""

    def __init__(self) -> None:
        super().__init__("Sunucuda C derleyicisi (gcc) bulunamadı. Eğitmen bilgisayarına gcc kurulmalı "
                         "veya tools/mingw klasörüne kopyalanmalı.")


@dataclass
class CompileResult:
    """Derleme sonucu. ok=False ise exe_path ve work_dir None'dır; output kullanıcıya gösterilebilir."""
    ok: bool
    exe_path: Path | None
    output: str
    work_dir: Path | None

    def cleanup(self) -> None:
        """Geçici klasörü (main.c, prog.exe) siler."""
        remove_dir(self.work_dir)

    def __enter__(self) -> "CompileResult":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.cleanup()


# --- gcc'yi bulma ---

# ÖZELLİK: C derleme — gcc'yi bulur (Windows'ta tools/mingw).
def find_gcc() -> Path | None:
    """gcc'yi K4 sırasıyla arar: LABSINAV_GCC ortam değişkeni → tools/mingw/bin → PATH."""
    from_env = os.environ.get("LABSINAV_GCC")
    if from_env and Path(from_env).is_file():
        return Path(from_env)
    bundled = config.TOOLS_DIR / "mingw" / "bin" / ("gcc.exe" if IS_WINDOWS else "gcc")
    if bundled.is_file():
        return bundled
    on_path = shutil.which("gcc")
    return Path(on_path) if on_path else None


# --- Yasak kullanım kontrolü ---

# Sadece bu standart başlıklar, sadece `#include <ad.h>` biçiminde kullanılabilir (K4).
# Neden: `#include "C:/.../labsinav.db"` derleme hatasında, `#embed "..."` ise program çıktısında
# sunucudaki bir dosyanın içeriğini gösterebilir.
ALLOWED_HEADERS = {
    "stdio.h", "stdlib.h", "string.h", "math.h", "limits.h", "stdbool.h", "stdint.h", "ctype.h",
    "float.h", "assert.h", "stddef.h", "inttypes.h", "time.h",
}
# Dosya okuyan yönergeler: include ve gcc'nin aynı işi yapan diğer yönergeleri.
_FILE_DIRECTIVE_RE = re.compile(r"#[ \t]*(?:include_next|include|import|embed)\b")
_ALLOWED_INCLUDE_RE = re.compile(r"\s*#\s*include\s*<([^<>]+)>\s*")

# Sadece adı geçse bile yasak olanlar (değişken adı olarak kullanılmaları pek olası değil).
_BANNED_WORDS = [
    "popen", "_popen", "_wpopen", "fopen", "fopen_s", "_wfopen", "_wfopen_s", "freopen", "freopen_s",
    "fdopen", "_fdopen", "unlink", "_unlink", "rmdir", "_rmdir", "mkdir", "_mkdir", "WinExec",
    "asm", "__asm", "__asm__",
]
# Değişken adı da olabilecek kelimeler: sadece arkasından "(" gelirse (fonksiyon çağrısı) yasak.
# \s satır sonunu da kapsar: "system" ile "(" ayrı satırlarda olsa da yakalanır.
_BANNED_CALLS = ["system", "_wsystem", "open", "_open", "_wopen", "remove", "rename", "socket", "fork"]

_BANNED_RE = re.compile(
    r"\b(?:" + "|".join(_BANNED_WORDS) + r")\b"
    + r"|\b(?:" + "|".join(_BANNED_CALLS) + r")(?=\s*\()"
    + r"|\b(?:CreateProcess|ShellExecute|LoadLibrary)\w*"             # CreateProcessA, ShellExecuteW, ...
    + r"|\b_?(?:exec|spawn)(?:l|le|lp|lpe|v|ve|vp|vpe)\b"            # execl, _spawnvp, ...
    + r"|##"                                                         # makroyla yasak kelime oluşturma
    + r"|#[ \t]*pragma\b"
)


# ÖZELLİK: C derleme — Derlemeden önce yasaklı başlık ve fonksiyonları (system, fork vb.) arar.
def check_banned(code: str) -> list[str]:
    """İzin verilmeyen başlıkları ve yasak kullanımları bulur; Türkçe, satır numaralı mesaj listesi döner
    (boş = sorun yok).

    Yorumların ve metin sabitlerinin ("...") içi aranmaz; printf("system") yanlış alarm vermez.
    Bu kontrol atlatılabilir (ör. makro hileleri); ek koruma Job Object'tir (sandbox_win).
    """
    without_comments, without_strings = _blank_comments_and_strings(_undo_preprocessor_tricks(code))
    found = _check_includes(without_comments, without_strings) + _check_banned_words(without_strings)
    found.sort(key=lambda item: item[0])   # sort kararlıdır: aynı satırda başlık önce kalır
    return [message for _, message in found]


def _check_includes(without_comments: str, without_strings: str) -> list[tuple[int, str]]:
    """Dosya okuyan yönergeleri denetler: sadece `#include <izinli.h>` geçer. (satır no, mesaj) listesi.

    Yönergeler her zaman tek satırdır (satır birleştirme önceden yapıldı); bu yüzden satır satır bakılır.
    Arama metin sabitleri silinmiş kodda yapılır, mesajda öğrencinin yazdığı satır gösterilir.
    """
    found: list[tuple[int, str]] = []
    shown_lines = without_comments.split("\n")
    for index, line in enumerate(without_strings.split("\n")):
        if not _FILE_DIRECTIVE_RE.search(line):
            continue
        allowed = _ALLOWED_INCLUDE_RE.fullmatch(line)
        if allowed is None or allowed.group(1) not in ALLOWED_HEADERS:
            number = index + 1
            found.append((number, f"Satır {number}: bu başlık sınavda kullanılamaz: "
                                  f"{shown_lines[index].strip()}"))
    return found


def _check_banned_words(without_strings: str) -> list[tuple[int, str]]:
    """Yasak kullanımları kaynağın tamamında arar; satır no = eşleşmenin başladığı satır."""
    found: list[tuple[int, str]] = []
    line, counted_until = 1, 0
    for match in _BANNED_RE.finditer(without_strings):
        line += without_strings.count("\n", counted_until, match.start())
        counted_until = match.start()
        name = re.sub(r"\s+", "", match.group(0))   # "#  pragma" → "#pragma"
        found.append((line, f"Satır {line}: '{name}' kullanımı sınavda yasaktır."))
    return list(dict.fromkeys(found))   # aynı satırdaki aynı kullanım bir kez yazılsın


def _undo_preprocessor_tricks(code: str) -> str:
    """gcc'nin derlemeden önce yaptığı ve kontrolü atlatmaya yarayabilecek dönüşümleri burada da yapar:
      - trigraf `??=` → `#`, `??/` → `\\`; digraf `%:` → `#` (-std=c11'de gcc bunları tanır),
      - satır sonundaki `\\` ile iki satırı birleştirme (`#inc\\` + yeni satır + `lude` = `#include`).
    Birleştirilen satırların satır sonları mantıksal satırın sonuna eklenir; satır numaraları kaymaz.
    """
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    code = code.replace("??=", "#").replace("??/", "\\").replace("%:", "#")
    result: list[str] = []
    carried, joined_count = "", 0
    for line in code.split("\n"):
        stripped = line.rstrip(" \t")       # gcc "\" ile satır sonu arasındaki boşluğu da kabul eder
        if stripped.endswith("\\"):
            carried += stripped[:-1]
            joined_count += 1
            continue
        result.append(carried + line + "\n" * joined_count)
        carried, joined_count = "", 0
    if joined_count:                          # dosya "\" ile bitiyorsa
        result.append(carried + "\n" * (joined_count - 1))
    return "\n".join(result)


def _blank_comments_and_strings(code: str) -> tuple[str, str]:
    """(yorumları silinmiş kod, yorumları ve metin sabitlerinin içi silinmiş kod).

    Satır sonları korunur ki satır numaraları değişmesin.
    """
    no_comments: list[str] = []
    no_strings: list[str] = []
    i = 0
    while i < len(code):
        if code.startswith("//", i):
            end = code.find("\n", i)
            i = len(code) if end == -1 else end           # satır sonunun kendisi korunur
            continue
        if code.startswith("/*", i):
            end = code.find("*/", i + 2)
            end = len(code) if end == -1 else end + 2
            kept = " " + "\n" * code.count("\n", i, end)
            no_comments.append(kept)
            no_strings.append(kept)
            i = end
            continue
        if code[i] in "\"'":
            end = _literal_end(code, i)
            literal = code[i:end]
            no_comments.append(literal)
            no_strings.append(code[i] + "\n" * literal.count("\n") + code[i])
            i = end
            continue
        no_comments.append(code[i])
        no_strings.append(code[i])
        i += 1
    return "".join(no_comments), "".join(no_strings)


def _literal_end(code: str, start: int) -> int:
    """code[start]'taki tırnakla başlayan metin/karakter sabitinin bittiği indeks (kapanış tırnağından sonrası)."""
    quote = code[start]
    i = start + 1
    while i < len(code) and code[i] not in (quote, "\n"):
        i += 2 if code[i] == "\\" else 1
    return min(i + 1, len(code))


# --- Geçici klasörler ---

_cleanup_lock = threading.Lock()
_cleanup_done = False


def temp_root() -> Path:
    """Evaluator'ın kendi geçici kök klasörü. Yol ASCII olmalı (Türkçe karakterli yol gcc'yi bozabilir)."""
    system_temp = Path(tempfile.gettempdir())
    if str(system_temp).isascii():
        return system_temp / "labsinav"
    return Path(r"C:\LabSinavTmp") if IS_WINDOWS else Path("/tmp/labsinav")


def remove_old_dirs(root: Path, max_age_sec: float = OLD_DIR_AGE_SEC, now: float | None = None) -> int:
    """root altındaki max_age_sec'ten eski alt klasörleri siler; silinen sayısını döner."""
    now = time.time() if now is None else now
    removed = 0
    for child in root.iterdir():
        try:
            too_old = child.is_dir() and now - child.stat().st_mtime > max_age_sec
        except OSError:
            continue
        if too_old:
            shutil.rmtree(child, ignore_errors=True)
            removed += 1
    return removed


def _new_work_dir() -> Path:
    """Bu derlemeye özel yeni bir geçici klasör açar. İlk çağrıda eski artıkları temizler."""
    global _cleanup_done
    root = temp_root()
    root.mkdir(parents=True, exist_ok=True)
    with _cleanup_lock:
        if not _cleanup_done:
            _cleanup_done = True
            remove_old_dirs(root)
    return Path(tempfile.mkdtemp(prefix="c_", dir=root))


def remove_dir(path: Path | None) -> None:
    """Klasörü siler. Program yeni bittiyse exe kısa bir süre kilitli kalabilir; birkaç kez dener.

    Yine de silinemezse bir sonraki açılıştaki temizlik (remove_old_dirs) siler.
    """
    if path is None:
        return
    for _ in range(10):
        shutil.rmtree(path, ignore_errors=True)
        if not path.exists():
            return
        time.sleep(0.05)


# --- Derleme ---

# ÖZELLİK: C derleme — Öğrenci kodunu geçici klasörde gcc ile derler.
def compile_c(code: str) -> CompileResult:
    """C kodunu derler. Yasak kullanım varsa veya derleme hatası olursa ok=False döner.

    gcc yoksa CompilerMissingError fırlatır. Kullanım:
        with compile_c(code) as result:
            if result.ok:
                ... result.exe_path ...
    """
    banned = check_banned(code)
    if banned:
        return CompileResult(ok=False, exe_path=None, output=limit_output("\n".join(banned)), work_dir=None)
    gcc = find_gcc()
    if gcc is None:
        raise CompilerMissingError()
    work_dir = _new_work_dir()
    try:
        (work_dir / SOURCE_NAME).write_text(code, encoding="utf-8", newline="\n")
        ok, raw_output = _run_gcc(gcc, work_dir)
    except BaseException:
        remove_dir(work_dir)
        raise
    output = clean_compiler_output(raw_output, work_dir)
    exe = work_dir / EXE_NAME
    if not (ok and exe.is_file()):
        remove_dir(work_dir)
        return CompileResult(ok=False, exe_path=None, output=output, work_dir=None)
    return CompileResult(ok=True, exe_path=exe, output=output, work_dir=work_dir)


def _gcc_env(gcc: Path, work_dir: Path) -> dict[str, str]:
    """gcc için ortam: kendi klasörü PATH'in başında (as/ld bulunsun), ara dosyalar work_dir'e,
    mesajlar İngilizce/ASCII (yerel ayara göre bozuk karakter çıkmasın)."""
    env = dict(os.environ)
    env["PATH"] = str(gcc.parent) + os.pathsep + env.get("PATH", "")
    env["TMP"] = env["TEMP"] = env["TMPDIR"] = str(work_dir)
    env["LC_ALL"] = env["LANG"] = "C"
    return env


def _run_gcc(gcc: Path, work_dir: Path) -> tuple[bool, str]:
    """gcc'yi çalıştırır; (başarılı mı, ham çıktı) döner. Süre aşılırsa gcc ve alt süreçleri öldürülür."""
    command = [str(gcc), *GCC_FLAGS, SOURCE_NAME, "-o", EXE_NAME, "-lm"]
    proc = subprocess.Popen(
        command, cwd=work_dir, env=_gcc_env(gcc, work_dir),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0,  # eğitmen ekranında konsol açılmasın
    )
    try:
        output, _ = proc.communicate(timeout=config.COMPILE_TIMEOUT_SEC)
    except subprocess.TimeoutExpired:
        _kill_tree(proc)
        return False, f"Derleme {config.COMPILE_TIMEOUT_SEC} saniyede bitmedi (süre sınırı aşıldı)."
    return proc.returncode == 0, output.decode("utf-8", errors="replace")


def _kill_tree(proc: subprocess.Popen) -> None:
    """gcc'yi alt süreçleriyle (cc1, as, ld) birlikte öldürür. Hiçbir adım KILL_WAIT_SEC'ten uzun beklemez."""
    if IS_WINDOWS:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=KILL_WAIT_SEC, creationflags=subprocess.CREATE_NO_WINDOW)
        except subprocess.TimeoutExpired:
            pass   # aşağıdaki proc.kill() yine de gcc'yi öldürür
    proc.kill()
    try:
        proc.communicate(timeout=KILL_WAIT_SEC)
    except subprocess.TimeoutExpired:
        pass   # bir alt süreç boruyu hâlâ tutuyor; beklemeyi bırak (klasör sonra silinir)


def limit_output(text: str) -> str:
    """Öğrenciye gidecek derleme çıktısını, kısaltma notu dahil en fazla MAX_COMPILE_OUTPUT_CHARS karaktere indirir.

    compile_output'u üreten her yol (yasak mesajları, gcc çıktısı, süre aşımı) buradan geçer.
    """
    if len(text) <= MAX_COMPILE_OUTPUT_CHARS:
        return text
    return text[:MAX_COMPILE_OUTPUT_CHARS - len(TRUNCATED_NOTE)].rstrip() + TRUNCATED_NOTE


def clean_compiler_output(output: str, work_dir: Path) -> str:
    """gcc çıktısını öğrenciye gösterilebilir hale getirir: geçici klasör ve derleyici yolları silinir,
    en fazla MAX_COMPILE_OUTPUT_CHARS karakter."""
    output = output[:MAX_COMPILE_OUTPUT_CHARS * 4]   # çok uzun çıktıda boşuna uğraşma
    for form in {str(work_dir), str(work_dir).replace("\\", "/")}:
        output = re.sub(re.escape(form) + r"[\\/]?", "", output, flags=re.IGNORECASE)
    # ör. "C:/.../mingw64/bin/../lib/gcc/.../ld.exe: ..." → "ld: ..." ((?<!\S): sadece kelime başında dene)
    output = re.sub(r"(?<!\S)\S*[\\/](ld|collect2|gcc)(?:\.exe)?:", r"\1:", output, flags=re.IGNORECASE)
    return limit_output(output.strip())
