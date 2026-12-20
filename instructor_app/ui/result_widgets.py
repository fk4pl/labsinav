"""Sonuç ekranlarının ortak parçaları: sıralanabilir tablo, özet kartı, yüzde/renk yardımcıları. (Sahibi: D)

results.py (ana sonuç sayfası) ve code_report.py (kod raporu, Kod Analizi sekmesi) bunları kullanır.
Ayrı dosyada durmalarının sebebi: iki dosya birbirini içe aktarırsa döngü oluşur.
"""

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QHeaderView,
    QLabel,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from instructor_app.ui.widgets import PaddedDelegate
from shared.theme import DANGER, MUTED, SUCCESS

ROW_ROLE = Qt.ItemDataRole.UserRole + 1   # satırın veri nesnesi (StudentResultRow / QuestionStat)
SORT_ROLE = Qt.ItemDataRole.UserRole + 2  # sıralamada kullanılan değer (sayı/metin)

WARNING_COLOR = "#f59e0b"
OTHER_OPTION_COLOR = "#94a3b8"


def format_percent(rate: float | None) -> str:
    """0.675 → '%68' (Türkçede yüzde işareti başta yazılır)."""
    return "—" if rate is None else f"%{rate * 100:.0f}"


def rate_color(rate: float | None) -> str:
    """Başarı oranına göre renk: yüksek yeşil, orta turuncu, düşük kırmızı."""
    if rate is None:
        return MUTED
    if rate >= 0.7:
        return SUCCESS
    if rate >= 0.4:
        return WARNING_COLOR
    return DANGER


def make_item(text: str, sort_value: object = None, align_right: bool = False) -> QStandardItem:
    """Tablo hücresi. sort_value verilmezse metne göre sıralanır."""
    item = QStandardItem(text)
    item.setEditable(False)
    item.setData(text if sort_value is None else sort_value, SORT_ROLE)
    if align_right:
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return item


def make_table(model: QStandardItemModel, stretch_column: int) -> tuple[QTableView, QSortFilterProxyModel]:
    """Başlığa tıklayınca sıralanan, sadece okunur tablo."""
    proxy = QSortFilterProxyModel()
    proxy.setSourceModel(model)
    proxy.setSortRole(SORT_ROLE)
    proxy.setSortLocaleAware(True)  # Türkçe harfler (ç, ğ, ı, ö, ş, ü) doğru sıralansın
    table = QTableView()
    table.setModel(proxy)
    table.setSortingEnabled(True)
    table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setAlternatingRowColors(True)
    table.setItemDelegate(PaddedDelegate(table))
    table.verticalHeader().hide()
    header = table.horizontalHeader()
    header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    header.setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    return table, proxy


class SummaryCard(QFrame):
    """Üstteki küçük bilgi kartı: başlık + büyük değer."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        title_label = QLabel(title)
        title_label.setObjectName("subtitle")
        self.value_label = QLabel("—")
        self.value_label.setObjectName("title")
        layout.addWidget(title_label)
        layout.addWidget(self.value_label)

    def set_value(self, text: str) -> None:
        self.value_label.setText(text)
