"""Veri tabanı yedeği ve geri yükleme (eğitmen uygulaması: Ayarlar → Veri tabanını yedekle… /
Yedekten geri yükle…).

Neden dosyayı düz kopyalamıyoruz? Veri tabanı WAL modunda çalışır: son yazmalar bir süre
labsinav.db-wal dosyasında bekler. Sadece labsinav.db kopyalanırsa bu yazmalar eksik kalır.
SQLite'ın kendi backup() fonksiyonu WAL'dekiler dahil tutarlı bir kopya üretir;
sunucu çalışırken (sınav sırasında bile) güvenle kullanılabilir.
"""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

from server.db.session import exclusive_write, get_engine

SQLITE_HEADER = b"SQLite format 3\x00"
# Bu tablolar yoksa dosya bir LabSınav veri tabanı değildir.
REQUIRED_TABLES = {"users", "classes", "questions", "exams", "exam_questions", "submissions", "answers"}


class BackupError(Exception):
    """Geri yükleme yapılamadı. message: kullanıcıya gösterilebilir Türkçe açıklama."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def default_backup_name(now: datetime) -> str:
    """Tarihli dosya adı, ör. labsinav_yedek_2026-11-10_14-30.db"""
    return f"labsinav_yedek_{now:%Y-%m-%d_%H-%M}.db"


def current_db_path() -> Path:
    """Uygulamanın şu an kullandığı veri tabanı dosyası (testlerde geçici dosya)."""
    return Path(get_engine().url.database or "")


# ÖZELLİK: Yedek ve geri yükleme — Veritabanının çalışırken güvenli kopyasını alır.
def backup_database(target: Path, source: Path | None = None) -> Path:
    """source veri tabanını (varsayılan: uygulamanın kullandığı dosya) target'a kopyalar.

    Disk hatasında OSError / sqlite3.Error fırlar; çağıran kullanıcıya mesaj gösterir.
    """
    source = source or current_db_path()
    if not source.exists():
        raise FileNotFoundError(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    # closing(): bağlantılar iş bitince kapansın (Windows'ta dosya kilitli kalmasın).
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    return target


# ---------------------------------------------------------------------------
# Yedekten geri yükleme
# ---------------------------------------------------------------------------

def safety_backup_name(now: datetime) -> str:
    """Geri yüklemeden önce alınan otomatik yedeğin adı."""
    return f"labsinav_geri_yukleme_oncesi_{now:%Y-%m-%d_%H-%M-%S}.db"


# ÖZELLİK: Yedek ve geri yükleme — Geri yüklenecek dosyanın sağlam bir LabSınav yedeği olduğunu kontrol eder.
def validate_backup(path: Path) -> None:
    """Dosya geçerli bir LabSınav veri tabanı mı? Değilse BackupError."""
    if not path.is_file():
        raise BackupError("Seçilen dosya bulunamadı.")
    if path.resolve() == current_db_path().resolve():
        raise BackupError("Seçilen dosya uygulamanın şu an kullandığı veri tabanı. Bir yedek dosyası seçin.")
    with path.open("rb") as file:
        if file.read(len(SQLITE_HEADER)) != SQLITE_HEADER:
            raise BackupError("Seçilen dosya bir veri tabanı yedeği değil.")
    try:
        with closing(sqlite3.connect(path)) as connection:
            check = connection.execute("PRAGMA quick_check").fetchone()[0]
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    except sqlite3.Error:
        raise BackupError("Yedek dosyası okunamadı; bozuk olabilir.") from None
    if check != "ok":
        raise BackupError("Yedek dosyası bozuk (bütünlük kontrolü başarısız).")
    if not REQUIRED_TABLES <= tables:
        raise BackupError("Seçilen dosya bir LabSınav veri tabanı değil.")


# ÖZELLİK: Yedek ve geri yükleme — Önce güvenlik yedeği alır, sonra seçilen yedeği geri yükler.
def restore_database(source: Path, now: datetime) -> Path:
    """source yedeğini uygulamanın veri tabanının yerine koyar; otomatik yedeğin yolunu döner.

    Çağıran önce WebSocket sunucusunu durdurmalıdır (sunucu thread'i yazmasın). Burada da
    yazma kilidi tutulur ve bağlantı havuzu kapatılır; geri yüklemeden sonra uygulama yeniden başlatılır.
    1) Mevcut veri tabanının otomatik yedeği alınır (data/ klasörüne).
    2) Yedek, SQLite backup API'si ile mevcut dosyanın üzerine kopyalanır.
    Hata olursa BackupError / OSError / sqlite3.Error; SQLite kopyayı tek işlemde yaptığı için
    yarım kalan geri yükleme mevcut dosyayı bozmaz.
    """
    validate_backup(source)
    current = current_db_path()
    with exclusive_write():
        safety = backup_database(current.parent / safety_backup_name(now), source=current)
        get_engine().dispose()  # açık bağlantılar eski dosyayı tutmasın
        with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(current)) as dst:
            # WAL modunda hedefin sayfa boyutu değiştirilemez; kopya sırasında normal moda alınır.
            # (Uygulama yeniden açılınca bağlantılar WAL'i tekrar açar.)
            dst.execute("PRAGMA journal_mode=DELETE")
            src.backup(dst)
    return safety
