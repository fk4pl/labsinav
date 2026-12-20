"""Öğrencinin kendi şifresini değiştirdiği pencere. (Sahibi: C)

Pencere sadece bilgileri toplar ve "iki yeni şifre aynı mı" diye bakar. Asıl kurallar
(mevcut şifre doğru mu, en az 6 karakter, sınav sırasında yapılamaz) sunucudadır;
sonucu main.py show_error() veya accept() ile bildirir.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget


def _password_input(placeholder: str) -> QLineEdit:
    field = QLineEdit()
    field.setPlaceholderText(placeholder)
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setMaxLength(128)
    return field


# ÖZELLİK: Şifre değiştirme — Öğrencinin şifre değiştirme penceresi.
class ChangePasswordDialog(QDialog):
    # (mevcut şifre, yeni şifre)
    change_requested = Signal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Şifre değiştir")
        self.setMinimumWidth(380)
        self.old_input = _password_input("Mevcut şifre")
        self.new_input = _password_input("Yeni şifre (en az 6 karakter)")
        self.again_input = _password_input("Yeni şifre (tekrar)")
        self.error_label = QLabel()
        self.error_label.setObjectName("error")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        self.save_button = QPushButton("Kaydet")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self._submit)
        cancel_button = QPushButton("Vazgeç")
        cancel_button.setObjectName("secondary")
        cancel_button.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel_button)
        buttons.addWidget(self.save_button)
        layout = QVBoxLayout(self)
        for widget in (self.old_input, self.new_input, self.again_input, self.error_label):
            layout.addWidget(widget)
        layout.addLayout(buttons)

    def show_error(self, message: str) -> None:
        self.set_busy(False)
        self.error_label.setText(message)
        self.error_label.show()

    def set_busy(self, busy: bool) -> None:
        self.save_button.setEnabled(not busy)
        self.save_button.setText("Kaydediliyor…" if busy else "Kaydet")

    def _submit(self) -> None:
        self.error_label.hide()
        old, new, again = self.old_input.text(), self.new_input.text(), self.again_input.text()
        if not old or not new:
            self.show_error("Mevcut şifre ve yeni şifre boş bırakılamaz.")
        elif new != again:
            self.show_error("Yeni şifreler birbiriyle aynı değil.")
        else:
            self.set_busy(True)
            self.change_requested.emit(old, new)
