"""Uygulama genelindeki sabitler (port, dosya yolları, süreler).

Bu dosyayı değiştirmek ekip onayı gerektirir.
"""

import os
import sys
from pathlib import Path

import platformdirs

# --- Ağ ---
WS_PORT = 8765                    # WebSocket sunucusunun portu
DISCOVERY_PORT = 50555            # UDP broadcast ile sunucu keşfi
DISCOVERY_MAGIC = b"LABSINAV_DISCOVER"  # istemcinin yolladığı keşif mesajı
SERVICE_NAME = "labsinav"         # sunucunun keşif cevabındaki kimliği
DISCOVERY_TIMEOUT_SEC = 2.0
MAX_MESSAGE_BYTES = 1_000_000     # tek bir WebSocket mesajının üst sınırı (1 MB)

# --- Zamanlama ---
PING_INTERVAL_SEC = 10            # istemci bu aralıkla ping yollar
SAVE_DEBOUNCE_SEC = 2             # otomatik kayıt gecikmesi

# --- Puan ---
# Bir sorunun puanı (soru bankasındaki varsayılan puan ve sınavdaki puan) bu aralıkta olmalı.
# Hem arayüzdeki sayı kutuları hem servislerdeki doğrulama bu sabitleri kullanır.
MIN_QUESTION_POINTS = 0.5
MAX_QUESTION_POINTS = 100.0

# --- Kod değerlendirme (FİNAL) ---
# Ayrıntılar: docs/PROMPTLAR_FINAL.md K4–K9.
COMPILE_TIMEOUT_SEC = 15              # gcc zaman sınırı
MAX_OUTPUT_BYTES = 64_000             # programın stdout'undan en fazla bu kadar okunur
EVAL_WORKERS = max(1, min(4, (os.cpu_count() or 2) // 2))  # run_executor thread sayısı
RUN_COOLDOWN_SEC = 3                  # öğrencinin iki run_code isteği arası
RUN_CLIENT_TIMEOUT_SEC = 60           # istemci run_result beklerken vazgeçer
MEASURE_COOLDOWN_SEC = 20             # öğrencinin iki measure_code isteği arası
MEASURE_CLIENT_TIMEOUT_SEC = 180
STUDENT_MEASURE_ENABLED = True        # False: measure_code MEASURE_DISABLED döner (B planı)
STUDENT_MEASURE_BUDGET_SEC = 8        # öğrenci ölçümünün toplam bütçesi
SPACE_COMPLEXITY_IN_SCORE = True      # False: puanda sadece zaman karmaşıklığı sayılır (B planı)

COMPLEXITY_REPEATS = 3                # her boyut kaç kez çalıştırılır
COMPLEXITY_RUN_TIMEOUT_SEC = 2        # ölçümde tek çalıştırmanın süre sınırı
COMPLEXITY_STOP_SEC = 0.5             # bu süreyi aşan boyuttan sonra büyük boyutlara geçilmez
COMPLEXITY_BUDGET_SEC = 20            # puanlama ölçümünün toplam bütçesi
COMPLEXITY_TIME_FLOOR_MS = 20         # taban çıkarıldıktan sonra bundan kısa süre geçersiz
COMPLEXITY_TIME_FLOOR_LOW_MS = 5  # hızlı bilgisayarda 20 ms'yi geçen nokta 3'ten azsa bu eşik kullanılır
COMPLEXITY_MEMORY_FLOOR_KB = 32       # taban çıkarıldıktan sonra bundan az bellek geçersiz

DEFAULT_TIME_LIMIT_MS = 2000
DEFAULT_MEMORY_LIMIT_MB = 64
TIME_LIMIT_RANGE_MS = (100, 10_000)
MEMORY_LIMIT_RANGE_MB = (16, 512)

# Karmaşıklık etiketleri (veri tabanında ASCII), küçükten büyüğe sıralı.
COMPLEXITY_CLASSES = ["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n^2)", "O(n^3)", "O(2^n)"]
# Bellek için ölçülebilen sınıflar.
SPACE_COMPLEXITY_CLASSES = ["O(1)", "O(n)", "O(n^2)"]

_DISPLAY_REPLACEMENTS = (("^2", "²"), ("^3", "³"), ("2^n", "2ⁿ"))


def complexity_display(label: str) -> str:
    """'O(n^2)' -> 'O(n²)' (arayüzde gösterim için)."""
    for old, new in _DISPLAY_REPLACEMENTS:
        label = label.replace(old, new)
    return label


# Kod sorusu girdi üreteçleri: ad -> arayüz metni (evaluator/generators.py uygular).
INPUT_GENERATORS = {
    "int_n": "Sadece n",
    "array_n": "n ve n tam sayı",
    "sorted_array_n": "n ve sıralı n tam sayı",
    "string_n": "n uzunluğunda metin",
}

# --- Güvenlik ---
BCRYPT_ROUNDS = 12                # testlerde hız için düşürülür

# --- Dosya yolları ---
# Geliştirirken (python -m ...) data/ ve logs/ repo klasörünün içindedir.
# Paketlenmiş .exe'de (PyInstaller, sys.frozen) program klasörüne yazılamayabilir;
# bu yüzden kullanıcının uygulama veri klasörü kullanılır, ör.
#     Windows: C:\Users\<ad>\AppData\Local\LabSinav\data  ve  ...\LabSinav\logs
APP_DIR_NAME = "LabSinav"
BASE_DIR = Path(__file__).resolve().parent.parent
IS_FROZEN = bool(getattr(sys, "frozen", False))


def runtime_dirs(frozen: bool) -> tuple[Path, Path]:
    """(veri klasörü, log klasörü). frozen: .exe olarak mı çalışıyoruz?"""
    if frozen:
        user_dir = Path(platformdirs.user_data_dir(APP_DIR_NAME, appauthor=False))
        return user_dir / "data", user_dir / "logs"
    return BASE_DIR / "data", BASE_DIR / "logs"


# Taşınabilir gcc (MinGW) bu klasörün altında aranır: <TOOLS_DIR>/mingw/bin/gcc.exe
TOOLS_DIR = (Path(sys.executable).resolve().parent if IS_FROZEN else BASE_DIR) / "tools"

DATA_DIR, LOG_DIR = runtime_dirs(IS_FROZEN)
DB_PATH = DATA_DIR / "labsinav.db"
EVENTS_LOG_PATH = LOG_DIR / "events.log"


def ensure_runtime_dirs() -> None:
    """data/ ve logs/ klasörleri yoksa oluşturur (git'te tutulmazlar)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
