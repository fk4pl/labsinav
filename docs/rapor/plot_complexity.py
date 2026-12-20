"""Rapor grafikleri (pip install matplotlib).

Kullanım: python docs/rapor/plot_complexity.py docs/rapor/olcumler/*.json
PowerShell'de dosyaları ayrı ayrı vermek veya --output-dir kullanmak mümkündür.
"""

import argparse
import glob
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

FIGURES = Path(__file__).resolve().parents[1] / "sekiller"
NAMES = {
    "s1_toplam_formul": "S1 Formül",
    "s1_toplam_dongu": "S1 Döngü",
    "s2_kadane_akis": "S2 Kadane (akış)",
    "s2_kadane_dizi": "S2 Kadane (dizi)",
    "s2_kaba_kuvvet": "S2 Kaba kuvvet",
    "s3_fib_dongu": "S3 Döngü",
    "s3_fib_ozyineleme": "S3 Özyineleme",
}
MARKERS = ["o", "s", "^", "D", "v", "P", "X"]
STYLES = ["-", "--", "-.", ":"]


def load_measurements(patterns: list[str]) -> list[tuple[str, dict]]:
    files = []
    for pattern in patterns:
        matches = glob.glob(pattern)
        if not matches:
            raise ValueError(f"Ölçüm dosyası bulunamadı: {pattern}")
        files.extend(Path(path) for path in sorted(matches))
    measurements = []
    for path in dict.fromkeys(files):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data.get("points"), list):
            raise ValueError(f"Ölçüm noktaları eksik: {path}")
        measurements.append((NAMES.get(path.stem, path.stem), data))
    return measurements


def plot_measurements(measurements: list[tuple[str, dict]], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    for kind, key, ylabel, filename, statuses in (
        ("time", "time_ms", "Duvar saati (ms)", "sekil7_n_sure.png", {"ok"}),
        ("space", "memory_kb", "Tepe bellek (KB)", "sekil8_n_bellek.png", {"ok", "time_limit"}),
    ):
        fig, ax = plt.subplots(figsize=(9.4, 4.4))
        for index, (name, data) in enumerate(measurements):
            part = data.get(kind) or {}
            slope = part.get("slope")
            slope_text = "—" if slope is None else f"{slope:.2f}".replace(".", ",")
            points = sorted(
                (p["n"], p[key]) for p in data["points"]
                if p.get("status") in statuses and p.get("n", 0) > 0
                and p.get(key) is not None and p[key] > 0
            )
            label = f"{name} (eğim {slope_text})"
            if not points:
                ax.plot([], [], label=f"{label} – nokta yok", color="gray")
                continue
            n, values = zip(*points)
            ax.plot(n, values, marker=MARKERS[index % len(MARKERS)],
                    linestyle=STYLES[index % len(STYLES)], linewidth=1.5,
                    markersize=4, label=label)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlabel("Girdi boyutu (n)")
        ax.set_ylabel(ylabel)
        ax.grid(True, which="major", alpha=0.35)
        # Kutu grafiğin sağında: içeride olursa ölçüm noktalarını kapatıyor.
        ax.legend(loc="center left", bbox_to_anchor=(1.01, 0.5), fontsize=8, frameon=True)
        fig.text(0.5, 0.016, "Çizgiler ham ölçümlerdir. Eğimler analiz çıktısındaki log-log değerleridir.",
                 ha="center", fontsize=8)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        fig.savefig(output_dir / filename, dpi=300, bbox_inches="tight")
        plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Karmaşıklık ölçüm JSON dosyalarından rapor grafikleri üretir.")
    parser.add_argument("files", nargs="+", help="analyze_code --json dosyaları veya glob deseni")
    parser.add_argument("--output-dir", type=Path, default=FIGURES)
    args = parser.parse_args()
    try:
        plot_measurements(load_measurements(args.files), args.output_dir)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(f"Grafikler yazıldı: {args.output_dir}")


if __name__ == "__main__":
    main()
