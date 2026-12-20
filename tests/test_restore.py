"""Yedekten geri yükleme: backup.validate_backup / restore_database ve Ayarlar menüsü."""

import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from tests.qt_utils import qapp  # önce gelmeli (offscreen)

from PySide6.QtWidgets import QWidget  # noqa: E402

from instructor_app.ui import data_menu as data_menu_module  # noqa: E402
from instructor_app.ui.data_menu import DataMenu  # noqa: E402
from server.db.models import User  # noqa: E402
from server.db.session import get_session, write_session  # noqa: E402
from server.services import exam_admin  # noqa: E402
from server.services.backup import (  # noqa: E402
    BackupError,
    backup_database,
    restore_database,
    validate_backup,
)

NOW = datetime(2026, 12, 20, 15, 30, 0)


def instructor_name() -> str:
    with get_session() as session:
        return session.scalar(select(User.full_name).where(User.username == "egitmen"))


def rename_instructor(name: str) -> None:
    with write_session() as session:
        session.scalars(select(User).where(User.username == "egitmen")).one().full_name = name


@pytest.fixture
def backup_file(seeded_db: Path, tmp_path: Path) -> Path:
    """Yedek alınır, sonra mevcut veri değiştirilir (geri yükleme eski adı getirmeli)."""
    rename_instructor("Yedekteki Ad")
    path = backup_database(tmp_path / "yedekler" / "yedek.db")
    rename_instructor("Yeni Ad")
    return path


# --- Servis ---

def test_restore_replaces_data_and_keeps_safety_copy(seeded_db: Path, backup_file: Path) -> None:
    safety = restore_database(backup_file, NOW)

    assert instructor_name() == "Yedekteki Ad"
    assert safety.parent == seeded_db.parent
    assert safety.name == "labsinav_geri_yukleme_oncesi_2026-12-20_15-30-00.db"
    with closing(sqlite3.connect(safety)) as connection:
        name = connection.execute("SELECT full_name FROM users WHERE username='egitmen'").fetchone()[0]
    assert name == "Yeni Ad"  # geri yüklemeden önceki hâl korunur


def test_restored_database_is_writable(seeded_db: Path, backup_file: Path) -> None:
    restore_database(backup_file, NOW)
    rename_instructor("Sonra")
    assert instructor_name() == "Sonra"


def test_validate_rejects_non_sqlite_file(seeded_db: Path, tmp_path: Path) -> None:
    path = tmp_path / "metin.db"
    path.write_text("bu bir veri tabanı değil", encoding="utf-8")
    with pytest.raises(BackupError, match="yedeği değil"):
        validate_backup(path)


def test_validate_rejects_other_sqlite_database(seeded_db: Path, tmp_path: Path) -> None:
    path = tmp_path / "baska.db"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE notlar (id INTEGER)")
        connection.commit()
    with pytest.raises(BackupError, match="LabSınav veri tabanı değil"):
        validate_backup(path)


def test_validate_rejects_missing_and_current_file(seeded_db: Path, tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="bulunamadı"):
        validate_backup(tmp_path / "yok.db")
    with pytest.raises(BackupError, match="şu an kullandığı"):
        validate_backup(seeded_db)


def test_invalid_restore_changes_nothing(seeded_db: Path, tmp_path: Path) -> None:
    path = tmp_path / "metin.db"
    path.write_bytes(b"x" * 100)
    with pytest.raises(BackupError):
        restore_database(path, NOW)
    assert instructor_name() != "Yedekteki Ad"
    assert not list(seeded_db.parent.glob("labsinav_geri_yukleme_oncesi_*"))


# --- Ayarlar menüsü ---

class FakeServer:
    def __init__(self, students: list | None = None) -> None:
        self.students = students or []
        self.stopped = False

    def connected_students(self) -> list:
        return self.students

    def stop(self) -> None:
        self.stopped = True


@pytest.fixture
def ui(monkeypatch: pytest.MonkeyPatch) -> dict:
    """Pencereler ekransız modda kilitlenmesin: tüm diyaloglar taklit edilir."""
    qapp()
    shown: dict = {"warning": [], "information": [], "critical": [], "quit": 0, "file": ""}
    box = data_menu_module.QMessageBox

    def warning(_parent, _title, text, *args):
        shown["warning"].append(text)
        return box.StandardButton.Yes

    monkeypatch.setattr(box, "warning", warning)
    monkeypatch.setattr(box, "information", lambda _p, _t, text: shown["information"].append(text))
    monkeypatch.setattr(box, "critical", lambda _p, _t, text: shown["critical"].append(text))
    monkeypatch.setattr(data_menu_module.QFileDialog, "getOpenFileName",
                        lambda *_args: (shown["file"], ""))
    monkeypatch.setattr(data_menu_module.QApplication, "quit",
                        lambda: shown.__setitem__("quit", shown["quit"] + 1))
    return shown


def test_menu_restore_stops_server_and_quits(seeded_db: Path, backup_file: Path, ui: dict) -> None:
    ui["file"] = str(backup_file)
    server = FakeServer()
    DataMenu(QWidget(), server).restore()  # type: ignore[arg-type]
    assert server.stopped and ui["quit"] == 1
    assert instructor_name() == "Yedekteki Ad"
    assert "Yedek yüklendi" in ui["information"][0]


def test_menu_restore_blocked_with_connected_students(seeded_db: Path, backup_file: Path, ui: dict) -> None:
    ui["file"] = str(backup_file)
    server = FakeServer(students=["öğrenci"])
    DataMenu(QWidget(), server).restore()  # type: ignore[arg-type]
    assert not server.stopped and ui["quit"] == 0
    assert "Bağlı öğrenciler" in ui["warning"][0]
    assert instructor_name() == "Yeni Ad"


def test_menu_restore_blocked_during_exam(
    seeded_db: Path, backup_file: Path, ui: dict, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(exam_admin, "list_running_exams", lambda: ["sınav"])
    ui["file"] = str(backup_file)
    server = FakeServer()
    DataMenu(QWidget(), server).restore()  # type: ignore[arg-type]
    assert not server.stopped and "Devam eden bir sınav" in ui["warning"][0]
    assert instructor_name() == "Yeni Ad"


def test_menu_restore_rejects_invalid_file(seeded_db: Path, tmp_path: Path, ui: dict) -> None:
    path = tmp_path / "metin.db"
    path.write_text("x", encoding="utf-8")
    ui["file"] = str(path)
    server = FakeServer()
    DataMenu(QWidget(), server).restore()  # type: ignore[arg-type]
    assert not server.stopped and ui["quit"] == 0
    assert "yedeği değil" in ui["warning"][0]


def test_menu_has_restore_action(seeded_db: Path) -> None:
    qapp()
    from PySide6.QtWidgets import QMenu

    menu = QMenu()
    DataMenu(QWidget(), FakeServer()).add_actions(menu)  # type: ignore[arg-type]
    assert "Yedekten geri yükle…" in [action.text() for action in menu.actions()]


