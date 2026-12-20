"""Öğrencinin kendi kaydı ve sınıf kayıt kodları.

- Eğitmen bir sınıf için 8 karakterlik kayıt kodu üretir (Öğrenciler sekmesi). Kodu olmayan
  sınıfa kayıt yapılamaz; kod yenilenince eski kod geçersiz olur.
- Öğrenci, öğrenci uygulamasının giriş ekranındaki "Kayıt ol" penceresinden kodu girerek kaydolur.
- Kurallar mevcut öğrenci ekleme ve şifre kurallarıyla aynıdır (students.py / auth.py).
"""

import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from server.db.models import Exam, SchoolClass, User
from server.db.session import get_session, write_session
from server.services import auth
from server.services.students import (
    StudentAdminError,
    check_full_name,
    check_student_no,
    clean_text,
    get_class,
)

# Birbirine karışan karakterler yok: O/0, I/1/L.
JOIN_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
JOIN_CODE_LENGTH = 8
MAX_NAME_PART = 70  # ad veya soyad tek başına
ALREADY_REGISTERED = "Bu numara kayıtlı. Şifreni bilmiyorsan eğitmene başvur."
WRONG_JOIN_CODE = "Sınıf kodu hatalı. Kodu eğitmeninden kontrol et."
EXAM_RUNNING = "Sınav devam ederken kayıt yapılamaz. Eğitmene başvurun."


class RegistrationError(Exception):
    """Kayıt yapılamadı. message: kullanıcıya gösterilebilir Türkçe açıklama.
    wrong_code: sebep yanlış sınıf kodu mu (sunucu art arda yanlış denemeleri sayar)."""

    def __init__(self, message: str, wrong_code: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.wrong_code = wrong_code


# ---------------------------------------------------------------------------
# Kayıt kodu (eğitmen)
# ---------------------------------------------------------------------------

def new_join_code() -> str:
    """Rastgele kod, ör. 'K7MX2QPA'. Tahmin edilemesin diye secrets kullanılır."""
    return "".join(secrets.choice(JOIN_CODE_ALPHABET) for _ in range(JOIN_CODE_LENGTH))


def normalize_join_code(text: str) -> str:
    """Öğrencinin yazdığı kodu karşılaştırmaya hazırlar: boşluk/tire atılır, büyük harf yapılır."""
    return "".join(ch for ch in text if ch not in " -").upper()


def get_join_code(class_id: int) -> str | None:
    with get_session() as session:
        return get_class(session, class_id).join_code


# ÖZELLİK: Öğrenci kaydı ve kayıt kodu — Sınıf için 8 karakterlik yeni kayıt kodu üretir.
def generate_join_code(class_id: int) -> str:
    """Sınıfa yeni kod verir (varsa eskisi geçersiz olur) ve kodu döner."""
    for _attempt in range(10):  # 31^8 olasılıkta çakışma neredeyse imkânsız; yine de denenir
        code = new_join_code()
        try:
            with write_session() as session:
                if session.scalar(select(SchoolClass.id).where(SchoolClass.join_code == code)) is not None:
                    continue
                get_class(session, class_id).join_code = code
            return code
        except IntegrityError:
            continue
    raise StudentAdminError("Kayıt kodu oluşturulamadı, tekrar deneyin.")


def clear_join_code(class_id: int) -> None:
    """Sınıfa kaydı kapatır."""
    with write_session() as session:
        get_class(session, class_id).join_code = None


# ---------------------------------------------------------------------------
# Kayıt (öğrenci)
# ---------------------------------------------------------------------------

def registration_errors(first_name: str, last_name: str, student_no: str,
                        password: str, password_again: str) -> list[str]:
    """Formdaki hatalar (boş liste = sorun yok). Veri tabanına bakmaz."""
    errors = []
    for label, value in (("Ad", first_name), ("Soyad", last_name)):
        if not value:
            errors.append(f"{label} boş olamaz.")
        elif len(value) > MAX_NAME_PART:
            errors.append(f"{label} en fazla {MAX_NAME_PART} karakter olabilir.")
    if first_name and last_name:
        error = check_full_name(f"{first_name} {last_name}")
        if error:
            errors.append(error)
    error = check_student_no(student_no)
    if error:
        errors.append(error)
    if len(password) < auth.MIN_PASSWORD_LENGTH:
        errors.append(f"Şifre en az {auth.MIN_PASSWORD_LENGTH} karakter olmalı.")
    elif len(password.encode("utf-8")) > auth.MAX_PASSWORD_BYTES:
        errors.append(auth.PASSWORD_TOO_LONG)
    elif password != password_again:
        errors.append("Şifreler birbiriyle aynı değil.")
    return errors


# ÖZELLİK: Öğrenci kaydı ve kayıt kodu — Öğrencinin kayıt koduyla kendi hesabını açmasını sağlar.
def register_student(first_name: str, last_name: str, student_no: str, join_code: str,
                     password: str, password_again: str) -> int:
    """Öğrenci hesabı oluşturur ve kullanıcı id'sini döner. Kurala uymazsa RegistrationError."""
    first_name, last_name, student_no = clean_text(first_name), clean_text(last_name), clean_text(student_no)
    errors = registration_errors(first_name, last_name, student_no, password, password_again)
    if errors:
        raise RegistrationError("\n".join(errors))
    password_hash = auth.hash_password(password)  # bcrypt yavaştır: kilidin DIŞINDA
    try:
        with write_session() as session:
            # Önce kod: kodu bilmeyen biri hangi numaraların kayıtlı olduğunu öğrenemesin.
            school_class = _class_for_code(session, join_code)
            if _has_running_exam(session, school_class.id):
                # Yeni öğrenci kayıt olup doğrudan devam eden sınava girmesin.
                # (Eğitmenin "Öğrenci ekle"si ve kayıtlı öğrencinin geç girişi bu kuraldan etkilenmez.)
                raise RegistrationError(EXAM_RUNNING)
            if _username_taken(session, student_no):
                raise RegistrationError(ALREADY_REGISTERED)
            user = User(username=student_no, full_name=f"{first_name} {last_name}",
                        password_hash=password_hash, role="student", class_id=school_class.id,
                        is_active=True)
            session.add(user)
            session.flush()  # aynı anda gelen ikinci kayıt burada IntegrityError alır
            return user.id
    except IntegrityError:
        raise RegistrationError(ALREADY_REGISTERED) from None


def _class_for_code(session, join_code: str) -> SchoolClass:
    code = normalize_join_code(join_code)
    school_class = None
    if len(code) == JOIN_CODE_LENGTH:
        school_class = session.scalar(select(SchoolClass).where(SchoolClass.join_code == code))
    if school_class is None:
        raise RegistrationError(WRONG_JOIN_CODE, wrong_code=True)
    return school_class


def _has_running_exam(session, class_id: int) -> bool:
    return session.scalar(
        select(Exam.id).where(Exam.class_id == class_id, Exam.status == "running").limit(1)
    ) is not None


def _username_taken(session, username: str) -> bool:
    return session.scalar(select(User.id).where(User.username == username)) is not None
