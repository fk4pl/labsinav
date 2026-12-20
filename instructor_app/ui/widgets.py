"""Eğitmen arayüzündeki ekranların ortak küçük yardımcıları. (Sahibi: B)"""

from datetime import datetime

from PySide6.QtCore import QEvent, QModelIndex, QObject, QSize
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QComboBox,
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from shared.theme import MONO_FONT_FAMILY

CELL_EXTRA_WIDTH = 16


class PaddedDelegate(QStyledItemDelegate):
    """Hücreye biraz fazla genişlik ister. Windows stili kenar boşluğunu genişlik hesabına katmadığı için
    içeriğe göre ayarlanan sütunlarda kısa yazılar bile "Görü…" diye kesiliyordu."""

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:
        size = super().sizeHint(option, index)
        return QSize(size.width() + CELL_EXTRA_WIDTH, size.height())


class _IgnoreWheel(QObject):
    """Fare tekerleği açılır kutunun veya sayı kutusunun değerini değiştirmesin, sayfayı kaydırsın."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Wheel:
            event.ignore()
            return True
        return False


def make_scrollable(content: QWidget) -> QScrollArea:
    """Uzun formu kaydırılabilir yapar; küçük ekranda pencerenin altındaki düğmeler görünür kalır."""
    area = QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setWidget(content)
    wheel_filter = _IgnoreWheel(area)
    for kind in (QComboBox, QAbstractSpinBox):
        for box in content.findChildren(kind):
            box.installEventFilter(wheel_filter)
    return area


def fit_to_screen(dialog: QWidget, width: int, height: int) -> None:
    """Pencereyi istenen boyutta açar ama ekrandan (görev çubuğu hariç) uzun yapmaz."""
    title_bar = 40
    available = dialog.screen().availableGeometry()
    dialog.resize(min(width, available.width()), min(height, available.height() - title_bar))


def set_monospace(widget: QWidget, enabled: bool) -> None:
    """Metin kutusunu eşit genişlikli yazı tipine geçirir (kod parçaları için).

    Tema (shared/theme.py) yazı tipini QSS ile belirlediği için setFont() işe yaramaz;
    bu yüzden widget'a kendi küçük stylesheet'i verilir.
    """
    widget.setStyleSheet(f"font-family: {MONO_FONT_FAMILY}; font-size: 13px;" if enabled else "")


def make_error_box() -> QLabel:
    """Kırmızı hata kutusu (başta gizli). Metni show_errors() ile doldurulur."""
    label = QLabel()
    label.setObjectName("error")
    label.setProperty("box", True)
    label.setWordWrap(True)
    label.hide()
    return label


def show_errors(label: QLabel, errors: list[str]) -> None:
    """Hata listesini madde madde gösterir; liste boşsa kutuyu gizler."""
    if not errors:
        label.hide()
        return
    label.setText("\n".join(f"• {e}" for e in errors))
    label.show()


def format_points(points: float) -> str:
    """10.0 → '10', 2.5 → '2,5' (Türkçe ondalık virgülü)."""
    return f"{points:g}".replace(".", ",")


def make_button(text: str, object_name: str = "") -> QPushButton:
    """Buton oluşturur. object_name: "secondary" (gri), "danger" (kırmızı) veya boş (mavi).

    autoDefault kapalı: diyaloglarda Enter'a basınca yanlışlıkla tıklanmasın.
    """
    button = QPushButton(text)
    button.setAutoDefault(False)
    if object_name:
        button.setObjectName(object_name)
    return button


def format_local(moment: datetime | None, fmt: str = "%d.%m.%Y %H:%M") -> str:
    """UTC zamanı bilgisayarın yerel saatine çevirip yazar; None ise '—'."""
    if moment is None:
        return "—"
    return moment.astimezone().strftime(fmt)
