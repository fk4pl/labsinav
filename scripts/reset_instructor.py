"""Eğitmen şifre kurtarma (şifresini unutan eğitmen için).

Eğitmen bilgisayarında, proje klasöründe komut satırından çalıştırılır; ağdan çalışmaz:

    python -m scripts.reset_instructor          # python -m ile açılan uygulamanın veri tabanı (data/)
    python -m scripts.reset_instructor --exe    # .exe sürümünün veri tabanı (AppData\\Local\\LabSinav)

Kullanıcı adını ve yeni şifreyi (iki kez, ekranda görünmeden) sorar.
"""

import argparse
import getpass
from pathlib import Path

from server.db import session as db_session
from server.services.auth import PasswordChangeError, reset_instructor_password
from shared import config


def default_db_path(exe: bool) -> Path:
    """Uygulamanın kullandığı veri tabanı dosyası (config.runtime_dirs ile aynı kural)."""
    data_dir, _log_dir = config.runtime_dirs(exe)
    return data_dir / "labsinav.db"


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Eğitmen şifresini sıfırlar.")
    parser.add_argument("--exe", action="store_true", help=".exe sürümünün veri tabanını kullan")
    parser.add_argument("--db", type=Path, help="veri tabanı dosyası (verilmezse uygulamanınki)")
    return parser.parse_args(argv)


# ÖZELLİK: Eğitmen şifre kurtarma — Komut satırından eğitmen şifresini sıfırlar.
def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    db_path = args.db or default_db_path(args.exe)
    print(f"Veri tabanı: {db_path}")
    if not db_path.exists():
        print("Veri tabanı dosyası bulunamadı. Eğitmen uygulaması bu bilgisayarda hiç açılmamış olabilir.")
        return 1
    db_session.configure(db_path)
    db_session.init_db()
    username = input("Eğitmen kullanıcı adı: ").strip()
    password = getpass.getpass("Yeni şifre: ")
    password_again = getpass.getpass("Yeni şifre (tekrar): ")
    try:
        reset_instructor_password(username, password, password_again)
    except PasswordChangeError as exc:
        print(f"Şifre değiştirilmedi: {exc.message}")
        return 1
    finally:
        db_session.get_engine().dispose()
    print("Şifre değiştirildi. Eğitmen uygulamasına yeni şifreyle giriş yapabilirsiniz.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
