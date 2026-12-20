"""Eğitmen şifre kurtarma: auth.reset_instructor_password ve scripts/reset_instructor.py"""

from pathlib import Path

import pytest

from scripts import reset_instructor
from server.services.auth import PasswordChangeError, authenticate, reset_instructor_password
from shared import config


def test_reset_changes_instructor_password(seeded_db) -> None:
    reset_instructor_password("egitmen", "yeni-sifre", "yeni-sifre")
    assert authenticate("egitmen", "yeni-sifre") is not None
    assert authenticate("egitmen", "egitmen123") is None


def test_reset_rejects_student_account(seeded_db) -> None:
    with pytest.raises(PasswordChangeError, match="eğitmen hesabı yok"):
        reset_instructor_password("260101001", "yeni-sifre", "yeni-sifre")
    assert authenticate("260101001", "260101001") is not None


@pytest.mark.parametrize(("password", "again", "message"), [
    ("yeni-sifre", "baska-sifre", "aynı değil"),
    ("kisa", "kisa", "en az 6"),
    ("ş" * 40, "ş" * 40, "72 bayt"),
])
def test_reset_rules(seeded_db, password: str, again: str, message: str) -> None:
    with pytest.raises(PasswordChangeError, match=message):
        reset_instructor_password("egitmen", password, again)
    assert authenticate("egitmen", "egitmen123") is not None


def test_default_db_path_follows_config() -> None:
    assert reset_instructor.default_db_path(False) == config.runtime_dirs(False)[0] / "labsinav.db"
    assert reset_instructor.default_db_path(True) == config.runtime_dirs(True)[0] / "labsinav.db"


def test_script_main(seeded_db: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    answers = iter(["yeni-sifre", "yeni-sifre"])
    monkeypatch.setattr("builtins.input", lambda _prompt: "egitmen")
    monkeypatch.setattr(reset_instructor.getpass, "getpass", lambda _prompt: next(answers))
    assert reset_instructor.main(["--db", str(seeded_db)]) == 0
    assert "Şifre değiştirildi" in capsys.readouterr().out
    assert authenticate("egitmen", "yeni-sifre") is not None


def test_script_main_wrong_user(seeded_db: Path, monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    monkeypatch.setattr("builtins.input", lambda _prompt: "yok")
    monkeypatch.setattr(reset_instructor.getpass, "getpass", lambda _prompt: "yeni-sifre")
    assert reset_instructor.main(["--db", str(seeded_db)]) == 1
    assert "Şifre değiştirilmedi" in capsys.readouterr().out


def test_script_main_missing_db(tmp_path: Path, capsys) -> None:
    assert reset_instructor.main(["--db", str(tmp_path / "yok.db")]) == 1
    assert "bulunamadı" in capsys.readouterr().out
