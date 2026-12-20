"""shared/theme.py: açık tema ve Evet/Hayır sorusu."""

from tests.qt_utils import qapp

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from shared.theme import apply_light_theme, ask_yes_no, use_turkish_buttons  # noqa: E402


def click_when_open(button_text: str) -> None:
    """Soru penceresi açılınca verilen yazılı düğmeye basar (exec() döngüyü bloklar)."""
    def click() -> None:
        box = next(w for w in QApplication.topLevelWidgets() if isinstance(w, QMessageBox) and w.isVisible())
        next(b for b in box.buttons() if b.text() == button_text).click()
    QTimer.singleShot(50, click)


def test_buttons_are_turkish_and_yes_returns_true() -> None:
    qapp()
    click_when_open("Evet")
    assert ask_yes_no(None, "Sil", "Silinsin mi?") is True


def test_no_returns_false() -> None:
    qapp()
    click_when_open("Hayır")
    assert ask_yes_no(None, "Sil", "Silinsin mi?") is False


def test_custom_button_texts_and_default_is_no() -> None:
    qapp()
    seen: list[tuple[str, ...]] = []

    def check() -> None:
        box = next(w for w in QApplication.topLevelWidgets() if isinstance(w, QMessageBox) and w.isVisible())
        seen.append(tuple(b.text() for b in box.buttons()))
        assert box.defaultButton().text() == "Vazgeç"
        box.defaultButton().click()

    QTimer.singleShot(50, check)
    assert ask_yes_no(None, "Bitir", "Bitsin mi?", yes_text="Gönder", no_text="Vazgeç") is False
    assert seen == [("Gönder", "Vazgeç")]


def test_qt_standard_buttons_are_turkish() -> None:
    use_turkish_buttons(qapp())
    box = QMessageBox()
    box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
    box.setDetailedText("ayrıntı")
    texts = " ".join(b.text().replace("&", "") for b in box.buttons())
    assert "Evet" in texts and "Hayır" in texts
    assert "Show" not in texts


def test_apply_light_theme_runs_without_error() -> None:
    """Ekransız (offscreen) platform renk şemasını raporlamaz; burada sadece hata vermediğine bakılır."""
    apply_light_theme(qapp())
