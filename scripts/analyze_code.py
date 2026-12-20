"""Bir C dosyasının zaman/bellek karmaşıklığını komut satırından ölçer. (Sahibi: D — FİNAL)

Kullanım:
    python -m scripts.analyze_code dosya.c --generator array_n --sizes 1000,2000,4000 \
        [--expected-time "O(n)"] [--expected-space "O(1)"] [--json cikti.json]

Eğitmen, soruya boyut listesi girmeden önce referans çözümü bu araçla deneyerek uygun boyutları seçer.
Ölçüm mantığı evaluator/complexity.py'dedir; bu dosya sadece derler, çağırır ve sonucu yazdırır.
"""

import argparse
import json
import sys
from pathlib import Path

from evaluator import complexity
from evaluator.compiler import CompilerMissingError, compile_c
from evaluator.generators import check_size, generate
from shared import config

STATUS_TEXT = {
    "ok": "tamam",
    "time_limit": "süre aşıldı",
    "runtime_error": "çalışma hatası",
    "memory_limit": "bellek aşıldı",
}


def parse_sizes(text: str) -> list[int]:
    """'1000,2000,4000' -> [1000, 2000, 4000]. Geçersizse argparse.ArgumentTypeError."""
    try:
        sizes = sorted({int(part) for part in text.split(",") if part.strip()})
    except ValueError:
        raise argparse.ArgumentTypeError("boyutlar virgülle ayrılmış tam sayılar olmalı (ör. 1000,2000,4000)")
    if not sizes or sizes[0] < 2:
        raise argparse.ArgumentTypeError("en az bir boyut ve hepsi 2 veya daha büyük olmalı")
    return sizes


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m scripts.analyze_code",
                                     description="C programının zaman ve bellek karmaşıklığını ölçer.")
    parser.add_argument("file", type=Path, help="ölçülecek .c dosyası")
    parser.add_argument("--generator", required=True, choices=list(config.INPUT_GENERATORS),
                        help="girdi üreteci: " + ", ".join(f"{k} ({v})" for k, v in config.INPUT_GENERATORS.items()))
    parser.add_argument("--sizes", required=True, type=parse_sizes, help="virgülle ayrılmış n değerleri")
    parser.add_argument("--expected-time", choices=config.COMPLEXITY_CLASSES, help='beklenen zaman, ör. "O(n)"')
    parser.add_argument("--expected-space", choices=config.SPACE_COMPLEXITY_CLASSES, help='beklenen bellek, ör. "O(1)"')
    parser.add_argument("--json", type=Path, help="sonucu measurements_json biçiminde bu dosyaya yaz")
    return parser


def decimal(value: float | None, digits: int = 2) -> str:
    """Türkçe ondalık virgülüyle sayı; None → '-'."""
    return "-" if value is None else f"{value:.{digits}f}".replace(".", ",")


def format_table(points: list[dict]) -> str:
    lines = [f"{'n':>12} | {'süre (ms)':>10} | {'bellek (KB)':>11} | durum", "-" * 52]
    for point in points:
        lines.append(f"{point['n']:>12} | {decimal(point['time_ms'], 1):>10} | {point['memory_kb']:>11} | "
                     f"{STATUS_TEXT[point['status']]}")
    return "\n".join(lines)


def format_part(title: str, part: dict, expected: str | None, fit: float | None) -> str:
    label = part["complexity"]
    text = config.complexity_display(label) if label else "belirlenemedi"
    line = f"{title}: {text}   (log-log eğim {decimal(part['slope'])}, geçerli nokta {part['valid_points']})"
    if expected is not None:
        line += f"   beklenen {config.complexity_display(expected)}   uygunluk {decimal(fit, 1)}"
    if part["note"]:
        line += f"\n  Not: {part['note']}"
    return line


def format_report(result: dict, expected_time: str | None, expected_space: str | None) -> str:
    baseline = result["baseline"]
    lines = [
        format_table(result["points"]),
        "",
        f"Taban ölçüm: süre {decimal(baseline['time_ms'], 1)} ms, bellek {baseline['memory_kb']} KB",
        format_part("Zaman karmaşıklığı ", result["time"], expected_time, result["fit"]["time"]),
        format_part("Bellek karmaşıklığı", result["space"], expected_space, result["fit"]["space"]),
    ]
    if result["fit"]["combined"] is not None:
        lines.append(f"Toplam uygunluk: {decimal(result['fit']['combined'], 2)}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    # Çıktı dosyaya/boruya yönlendirilince O(n²) gibi karakterlerde kodlama hatası olmasın.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        code = args.file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        print(f"Dosya okunamadı: {error}", file=sys.stderr)
        return 2
    try:
        generate(args.generator, 2)   # üreteç adı yanlışsa derlemeden önce anlaşılsın
        for size in args.sizes:
            check_size(args.generator, size)   # sınır dışı boyut varsa derlemeden önce anlaşılsın
        with compile_c(code) as compiled:
            if not compiled.ok or compiled.exe_path is None:
                print("Derleme başarısız:\n" + compiled.output, file=sys.stderr)
                return 1
            result = complexity.analyze(compiled.exe_path, args.generator, args.sizes,
                                        args.expected_time, args.expected_space, config.COMPLEXITY_BUDGET_SEC)
    except (CompilerMissingError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    print(format_report(result, args.expected_time, args.expected_space))
    if args.json:
        try:
            args.json.write_text(json.dumps({"version": 1, **result}, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError as error:
            print(f"JSON dosyası yazılamadı: {error}", file=sys.stderr)
            return 2
        print(f"\nJSON yazıldı: {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
