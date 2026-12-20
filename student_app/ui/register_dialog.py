"""Öğrencinin kendi hesabını oluşturduğu pencere ("Kayıt ol"). (Sahibi: C)

Pencere bilgileri toplar, sadece boş alan ve "iki şifre aynı mı" kontrolünü yapar.
Asıl kurallar (öğrenci no biçimi, isim uzunluğu, şifre kuralları, sınıf kodu) sunucudadır;
sonucu main.py bildirir: başarıda öğrenci doğrudan giriş yapmış olur, hatada show_error().
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from shared.protocol import RegisterRequest


def _line(max_length: int, password: bool = False) -> QLineEdit:
    field = QLineEdit()
    field.setMaxLength(max_length)
    if password:
        field.setEchoMode(QLineEdit.EchoMode.Password)
    return field


# ÖZELLİK: Öğrenci kaydı ve kayıt kodu — Öğrenci uygulamasındaki Kayıt ol penceresi.
class RegisterDialog(QDialog):
    register_requested = Signal(object)  # RegisterRequest

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Kayıt ol")
        self.setMinimumWidth(420)
        self.first_name_input = _line(70)
        self.last_name_input = _line(70)
        self.student_no_input = _line(20)
        self.join_code_input = _line(12)
        self.join_code_input.setPlaceholderText("Eğitmenin verdiği 8 karakterlik kod")
        self.password_input = _line(128, password=True)
        self.password_input.setPlaceholderText("En az 6 karakter")
        self.again_input = _line(128, password=True)

        form = QFormLayout()
        form.addRow("Ad", self.first_name_input)
        form.addRow("Soyad", self.last_name_input)
        form.addRow("Öğrenci no", self.student_no_input)
        form.addRow("Sınıf kodu", self.join_code_input)
        form.addRow("Şifre", self.password_input)
        form.addRow("Şifre (tekrar)", self.again_input)

        self.error_label = QLabel()
        self.error_label.setObjectName("error")
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        self.save_button = QPushButton("Kayıt ol")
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
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addLayout(buttons)

    def show_error(self, message: str) -> None:
        self.set_busy(False)
        self.error_label.setText(message)
        self.error_label.show()

    def set_busy(self, busy: bool) -> None:
        self.save_button.setEnabled(not busy)
        self.save_button.setText("Kaydediliyor…" if busy else "Kayıt ol")

    def form(self) -> RegisterRequest:
        return RegisterRequest(
            first_name=self.first_name_input.text().strip(),
            last_name=self.last_name_input.text().strip(),
            student_no=self.student_no_input.text().strip(),
            join_code=self.join_code_input.text().strip(),
            password=self.password_input.text(),
            password_again=self.again_input.text(),
        )

    def _submit(self) -> None:
        self.error_label.hide()
        form = self.form()
        if not all((form.first_name, form.last_name, form.student_no, form.join_code, form.password)):
            self.show_error("Bütün alanları doldurun.")
        elif form.password != form.password_again:
            self.show_error("Şifreler birbiriyle aynı değil.")
        else:
            self.set_busy(True)
            self.register_requested.emit(form)
