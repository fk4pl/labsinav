"""Ortak test hazırlıkları: her test geçici, boş bir veri tabanıyla çalışır."""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from server.db import session as db_session
from server.services import code_eval
from shared import config


@pytest.fixture(autouse=True)
def fast_bcrypt(monkeypatch: pytest.MonkeyPatch) -> None:
    """bcrypt'in gerçek ayarı (12 tur) testleri çok yavaşlatır."""
    monkeypatch.setattr(config, "BCRYPT_ROUNDS", 4)


@pytest.fixture(autouse=True)
def temp_events_log(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Olay logu geçici dosyaya yazılsın; gerçek logs/events.log kirlenmesin."""
    path = tmp_path / "events.log"
    monkeypatch.setattr(config, "EVENTS_LOG_PATH", path)
    return path


@pytest.fixture(autouse=True)
def fresh_code_eval() -> None:
    """Önceki testin sunucusu executor'ları kapatmış olabilir; ölçüm önbelleği de testler arası taşınmasın."""
    code_eval.start()


@pytest.fixture(autouse=True)
def close_qt_windows() -> Iterator[None]:
    """Test bitince açık kalan pencereleri kapatıp siler.

    Ebeveynsiz bırakılan pencereler program kapanırken PySide6 tarafından silinirken Linux'ta
    ara sıra çökmeye (Segmentation fault) yol açıyordu; testler geçse bile pytest hata koduyla bitiyordu.
    """
    yield
    if "PySide6.QtWidgets" not in sys.modules:   # Qt kullanmayan testlerde Qt yüklenmesin
        return
    from PySide6.QtCore import QEvent
    from PySide6.QtWidgets import QApplication

    if QApplication.instance() is None:
        return
    for window in QApplication.topLevelWidgets():
        window.close()
        window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def empty_db(tmp_path: Path) -> Iterator[Path]:
    """Geçici dosyada boş şema. Gerçek data/labsinav.db'ye dokunulmaz."""
    db_path = tmp_path / "test.db"
    db_session.configure(db_path)
    db_session.reset_db()
    yield db_path
    db_session.get_engine().dispose()


@pytest.fixture
def seeded_db(empty_db: Path) -> Path:
    """Örnek verilerle doldurulmuş geçici veri tabanı."""
    from scripts.seed import seed

    with db_session.get_session() as session:
        seed(session)
    return empty_db
