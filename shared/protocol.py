"""İstemci ile sunucu arasındaki mesaj formatı.

Her mesaj bir JSON zarfıdır (Envelope):
    {"type": "login", "id": "a1b2", "payload": {...}}

Her mesaj tipinin payload'u aşağıda bir pydantic modeliyle tanımlıdır.
Yeni mesaj tipi eklemek için: MsgType'a sabit ekle, payload modelini yaz,
PAYLOAD_MODELS sözlüğüne ekle.

ÖNEMLİ: İstemciye giden soru modelleri (QuestionForStudent, OptionForStudent)
cevap anahtarı (is_correct, kabul edilen cevaplar, gizli test case'ler) İÇERMEZ.

Bu dosyayı değiştirmek ekip onayı gerektirir.
"""

import json
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class MsgType:
    """Mesaj tipleri. Kodda string yazmak yerine bu sabitleri kullan."""

    # İstemci -> Sunucu
    LOGIN = "login"
    SAVE_ANSWER = "save_answer"
    SUBMIT = "submit"
    FOCUS_LOST = "focus_lost"
    PING = "ping"
    RUN_CODE = "run_code"          # derle + testleri çalıştır (karmaşıklık yok)
    MEASURE_CODE = "measure_code"  # derle + karmaşıklığı ölç (yavaş)
    CHANGE_PASSWORD = "change_password"  # öğrenci kendi şifresini değiştirir (sınav yokken)
    REGISTER = "register"                # öğrenci kendi hesabını oluşturur (cevap: login_ok)
    # Sunucu -> İstemci
    RUN_RESULT = "run_result"
    MEASURE_RESULT = "measure_result"
    LOGIN_OK = "login_ok"
    ERROR = "error"
    EXAM_START = "exam_start"
    SAVE_OK = "save_ok"
    SUBMIT_OK = "submit_ok"
    EXAM_END = "exam_end"
    EXAM_UPDATE = "exam_update"  # sınav süresi değişti (eğitmen süre ekledi)
    PONG = "pong"
    CHANGE_PASSWORD_OK = "change_password_ok"


class ErrorCode:
    """error mesajındaki makine tarafından okunabilir kodlar."""

    BAD_REQUEST = "BAD_REQUEST"              # bozuk JSON / eksik alan
    UNKNOWN_TYPE = "UNKNOWN_TYPE"            # sunucunun tanımadığı mesaj tipi
    INVALID_CREDENTIALS = "INVALID_CREDENTIALS"
    NOT_STUDENT = "NOT_STUDENT"              # eğitmen hesabıyla öğrenci uygulamasına giriş
    NOT_AUTHENTICATED = "NOT_AUTHENTICATED"  # giriş yapmadan istek
    TIME_UP = "TIME_UP"                      # süre dolduktan sonra gelen istek
    ALREADY_SUBMITTED = "ALREADY_SUBMITTED"  # sınav zaten gönderilmiş
    EXAM_NOT_ACTIVE = "EXAM_NOT_ACTIVE"      # sınav yok / başlamadı / bitti / bu öğrenciye ait değil
    INTERNAL = "INTERNAL"                    # beklenmeyen sunucu hatası
    RUN_BUSY = "RUN_BUSY"                    # önceki işlem sürüyor veya bekleme süresi dolmadı
    COMPILER_MISSING = "COMPILER_MISSING"    # sunucuda gcc bulunamadı
    MEASURE_DISABLED = "MEASURE_DISABLED"    # öğrenci karmaşıklık ölçümü kapalı
    ACCOUNT_INACTIVE = "ACCOUNT_INACTIVE"    # öğrenci hesabı eğitmen tarafından pasifleştirildi
    REGISTER_REJECTED = "REGISTER_REJECTED"  # kayıt yapılamadı (alan hatası / kod hatalı / numara kayıtlı)
    TOO_MANY_ATTEMPTS = "TOO_MANY_ATTEMPTS"  # art arda çok hatalı sınıf kodu; bir süre beklemeli
    PASSWORD_REJECTED = "PASSWORD_REJECTED"  # şifre değiştirilemedi (mevcut şifre hatalı / kural / aktif sınav)


class ProtocolError(Exception):
    """Gelen mesaj çözülemediğinde fırlatılır. message Türkçedir."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _Model(BaseModel):
    # Tanımsız alan gelirse hata ver: yanlışlıkla cevap anahtarı eklenmesini de engeller.
    model_config = ConfigDict(extra="forbid")


# ÖZELLİK: Mesaj yönlendirme (HANDLERS) — Her mesajın ortak zarfı: type, id, payload.
class Envelope(_Model):
    type: str
    id: str | None = None
    payload: dict = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# İstemci -> Sunucu payload'ları
# ---------------------------------------------------------------------------

class LoginRequest(_Model):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class SaveAnswerRequest(_Model):
    exam_id: int
    question_id: int
    selected_option_id: int | None = None
    text_answer: str | None = Field(default=None, max_length=10_000)
    code: str | None = Field(default=None, max_length=100_000)


class SubmitRequest(_Model):
    exam_id: int


class FocusLostRequest(_Model):
    exam_id: int
    at: datetime


class PingRequest(_Model):
    pass


class RunCodeRequest(_Model):
    exam_id: int
    question_id: int
    code: str = Field(max_length=100_000)


class MeasureCodeRequest(_Model):
    exam_id: int
    question_id: int
    code: str = Field(max_length=100_000)


class ChangePasswordRequest(_Model):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class RegisterRequest(_Model):
    first_name: str = Field(max_length=100)
    last_name: str = Field(max_length=100)
    student_no: str = Field(max_length=64)
    join_code: str = Field(max_length=32)
    password: str = Field(max_length=128)
    password_again: str = Field(max_length=128)


# ---------------------------------------------------------------------------
# Sunucu -> İstemci payload'ları
# ---------------------------------------------------------------------------

class UserInfo(_Model):
    id: int
    username: str
    full_name: str
    class_name: str | None = None


class LoginOk(_Model):
    user: UserInfo


class ErrorPayload(_Model):
    code: str
    message: str  # Türkçe, kullanıcıya gösterilebilir


class OptionForStudent(_Model):
    """Şık — is_correct alanı YOK."""

    id: int
    text: str
    order_index: int


class SampleTest(_Model):
    """Öğrenciye gösterilen örnek test (sadece gizli OLMAYAN testler)."""

    input: str
    expected_output: str


# ÖZELLİK: Cevap anahtarı gizliliği — Öğrenciye giden soru modeli: doğru şık, kabul edilen cevap, gizli test YOK.
class QuestionForStudent(_Model):
    """Öğrenciye gösterilen soru — cevap anahtarı YOK."""

    id: int
    type: Literal["mcq", "classic", "code"]
    text: str
    points: float
    order_index: int
    options: list[OptionForStudent] = Field(default_factory=list)  # sadece mcq
    starter_code: str | None = None                                # sadece code
    sample_tests: list[SampleTest] = Field(default_factory=list)   # sadece code, gizli olmayanlar


class ExamForStudent(_Model):
    id: int
    title: str
    questions: list[QuestionForStudent]


class SavedAnswer(_Model):
    selected_option_id: int | None = None
    text_answer: str | None = None
    code: str | None = None
    # Sunucuda en son ne zaman kaydedildi (UTC). İstemci, yerel yedekle çakışmada
    # hangisinin daha yeni olduğuna bununla karar verir. Eski sürümlerle uyum için isteğe bağlı.
    updated_at: datetime | None = None


class ExamStart(_Model):
    exam: ExamForStudent
    ends_at: datetime
    server_now: datetime
    saved_answers: dict[int, SavedAnswer] = Field(default_factory=dict)  # anahtar: question_id


class SaveOk(_Model):
    question_id: int
    saved_at: datetime


class SubmitOk(_Model):
    submitted_at: datetime


class ExamEnd(_Model):
    exam_id: int
    reason: Literal["time_up", "instructor_stopped"]


class ExamUpdate(_Model):
    """Sınavın bitiş saati değişti. İstemci geri sayımı yeni ends_at'e göre günceller."""

    exam_id: int
    ends_at: datetime
    server_now: datetime


class ChangePasswordOk(_Model):
    pass


class Pong(_Model):
    server_now: datetime


# --- Kod değerlendirme (FİNAL) ---

# config.COMPLEXITY_CLASSES ile aynı olmalı (testle denetlenir).
ComplexityLabel = Literal["O(1)", "O(log n)", "O(n)", "O(n log n)", "O(n^2)", "O(n^3)", "O(2^n)"]
TestStatus = Literal["passed", "wrong_answer", "time_limit", "memory_limit", "runtime_error"]
PointStatus = Literal["ok", "time_limit", "runtime_error", "memory_limit"]
MAX_VISIBLE_OUTPUT_CHARS = 2000  # görünür testte actual_output üst sınırı


class TestResultForStudent(_Model):
    """Tek testin öğrenciye giden sonucu.

    hidden=True ise input / expected_output / actual_output DAİMA None olmalı
    (öğrenci gizli girdiyi çıktıya yazdırıp öğrenemesin). Yanlışlıkla sızmasın diye
    doğrulayıcı bunu zorlar.
    """

    __test__ = False  # pytest bu sınıfı test sınıfı sanmasın

    order: int
    hidden: bool
    status: TestStatus
    time_ms: float | None = None
    message: str | None = None
    input: str | None = None
    expected_output: str | None = None
    actual_output: str | None = Field(default=None, max_length=MAX_VISIBLE_OUTPUT_CHARS)

    @model_validator(mode="after")
    def _hidden_has_no_data(self) -> "TestResultForStudent":
        if self.hidden and (
            self.input is not None or self.expected_output is not None
            or self.actual_output is not None
        ):
            raise ValueError("Gizli testin girdi/çıktısı istemciye gönderilemez.")
        return self


class RunResult(_Model):
    question_id: int
    compiled: bool
    compile_output: str | None = None
    tests: list[TestResultForStudent] = Field(default_factory=list)
    passed: int = 0
    total: int = 0


class MeasurePoint(_Model):
    """Öğrencinin KENDİ programının bir girdi boyutundaki süre/bellek değeri."""

    n: int
    time_ms: float | None = None
    memory_kb: int | None = None
    status: PointStatus


class MeasureResult(_Model):
    question_id: int
    compiled: bool
    compile_output: str | None = None
    time_complexity: ComplexityLabel | None = None    # None = belirlenemedi
    space_complexity: ComplexityLabel | None = None
    expected_time: ComplexityLabel | None = None
    expected_space: ComplexityLabel | None = None
    time_fit: Literal[0, 0.5, 1] | None = None
    space_fit: Literal[0, 0.5, 1] | None = None
    points: list[MeasurePoint] = Field(default_factory=list)
    note: str | None = None


# Mesaj tipi -> payload modeli
PAYLOAD_MODELS: dict[str, type[BaseModel]] = {
    MsgType.LOGIN: LoginRequest,
    MsgType.SAVE_ANSWER: SaveAnswerRequest,
    MsgType.SUBMIT: SubmitRequest,
    MsgType.FOCUS_LOST: FocusLostRequest,
    MsgType.PING: PingRequest,
    MsgType.RUN_CODE: RunCodeRequest,
    MsgType.MEASURE_CODE: MeasureCodeRequest,
    MsgType.RUN_RESULT: RunResult,
    MsgType.MEASURE_RESULT: MeasureResult,
    MsgType.LOGIN_OK: LoginOk,
    MsgType.ERROR: ErrorPayload,
    MsgType.EXAM_START: ExamStart,
    MsgType.SAVE_OK: SaveOk,
    MsgType.SUBMIT_OK: SubmitOk,
    MsgType.EXAM_END: ExamEnd,
    MsgType.EXAM_UPDATE: ExamUpdate,
    MsgType.PONG: Pong,
    MsgType.CHANGE_PASSWORD: ChangePasswordRequest,
    MsgType.CHANGE_PASSWORD_OK: ChangePasswordOk,
    MsgType.REGISTER: RegisterRequest,
}


# ---------------------------------------------------------------------------
# Yardımcılar
# ---------------------------------------------------------------------------

def new_id() -> str:
    """İstek-cevap eşleştirmek için kısa, benzersiz bir id."""
    return uuid.uuid4().hex[:8]


def encode(msg_type: str, payload: BaseModel | None = None, msg_id: str | None = None) -> str:
    """Mesajı gönderilecek JSON metnine çevirir."""
    if msg_type not in PAYLOAD_MODELS:
        raise ValueError(f"Bilinmeyen mesaj tipi: {msg_type}")
    payload_dict = payload.model_dump(mode="json") if payload is not None else {}
    envelope = Envelope(type=msg_type, id=msg_id, payload=payload_dict)
    return envelope.model_dump_json()


def make_error(code: str, message: str, msg_id: str | None = None) -> str:
    """Hazır 'error' mesajı üretir."""
    return encode(MsgType.ERROR, ErrorPayload(code=code, message=message), msg_id)


# ÖZELLİK: Mesaj yönlendirme (HANDLERS) — Gelen ham metni doğrulanmış Envelope'a çevirir.
def decode(raw: str | bytes) -> Envelope:
    """Gelen JSON metnini Envelope'a çevirir. Bozuksa ProtocolError fırlatır."""
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ProtocolError(ErrorCode.BAD_REQUEST, "Mesaj okunamadı (geçersiz JSON).") from None
    try:
        envelope = Envelope.model_validate(data)
    except ValidationError:
        raise ProtocolError(ErrorCode.BAD_REQUEST, "Mesaj biçimi hatalı.") from None
    if envelope.type not in PAYLOAD_MODELS:
        raise ProtocolError(ErrorCode.UNKNOWN_TYPE, f"Bilinmeyen mesaj tipi: {envelope.type}")
    return envelope


def parse_payload(envelope: Envelope) -> BaseModel:
    """Zarfın payload'unu tipine uygun pydantic modeline çevirir."""
    model = PAYLOAD_MODELS[envelope.type]
    try:
        return model.model_validate(envelope.payload)
    except ValidationError:
        raise ProtocolError(ErrorCode.BAD_REQUEST, "Mesajda eksik veya hatalı alan var.") from None
