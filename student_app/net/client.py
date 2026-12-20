"""Öğrenci uygulamasının sunucuyla konuşan istemcisi. (Sahibi: C)

QWebSocket Qt'nin olay döngüsüyle çalışır: ayrı thread gerekmez, arayüz donmaz.
Sunucudan gelen her mesaj tipi için ayrı bir sinyal vardır; arayüz bunlara bağlanır.

Yeniden bağlanma:
    Giriş başarılı olduktan sonra bağlantı koparsa istemci 1, 2, 4, 8, 15, 15… saniye
    bekleyerek tekrar bağlanmayı dener ve kayıtlı bilgilerle otomatik giriş yapar.
    Sunucu, aktif sınav varsa exam_start'ı kayıtlı cevaplarla tekrar gönderir.
    Başka bir bilgisayardan aynı hesapla girilirse (close code 4001) tekrar denenmez.

Ölü bağlantı tespiti:
    WiFi koptuğunda işletim sistemi bunu bazen dakikalarca fark etmez. Bu yüzden
    PONG_TIMEOUT_SEC boyunca sunucudan hiçbir mesaj gelmezse bağlantıyı kendimiz keseriz.
"""

import logging
import random
import time

from pydantic import BaseModel
from PySide6.QtCore import QObject, QTimer, QUrl, Signal, SignalInstance
from PySide6.QtNetwork import QAbstractSocket
from PySide6.QtWebSockets import QWebSocket

from shared import config
from shared.protocol import (
    ChangePasswordOk,
    ChangePasswordRequest,
    Envelope,
    ErrorPayload,
    ExamStart,
    ExamUpdate,
    FocusLostRequest,
    LoginOk,
    LoginRequest,
    RegisterRequest,
    MeasureCodeRequest,
    MeasureResult,
    MsgType,
    PingRequest,
    Pong,
    ProtocolError,
    RunCodeRequest,
    RunResult,
    decode,
    encode,
    new_id,
    parse_payload,
)
from student_app.net.server_clock import ServerClock

logger = logging.getLogger(__name__)

# server/net/ws_server.py içindeki CLOSE_DUPLICATE_SESSION ile aynı değer.
CLOSE_DUPLICATE_SESSION = 4001
CLOSE_ACCOUNT_CHANGED = 4002
CONNECT_TIMEOUT_MS = 5000          # yanlış IP girilirse bu süre sonunda vazgeç
PONG_TIMEOUT_SEC = 25              # bu süre sunucudan ses çıkmazsa bağlantı ölü sayılır
RECONNECT_DELAYS_SEC = [1, 2, 4, 8, 15]  # son değer tekrar tekrar kullanılır


class ConnectionState:
    CONNECTED = "connected"        # bağlı ve giriş yapılmış
    RECONNECTING = "reconnecting"  # koptu, tekrar deniyoruz
    OFFLINE = "offline"            # bağlı değil, denemiyoruz


class ServerClient(QObject):
    # Giriş
    logged_in = Signal(object)            # UserInfo
    login_failed = Signal(str)            # Türkçe mesaj
    # Sınav
    exam_started = Signal(object)         # ExamStart
    exam_updated = Signal(object)         # ExamUpdate
    exam_ended = Signal(object)           # ExamEnd
    save_confirmed = Signal(object)       # SaveOk
    submit_confirmed = Signal(object)     # SubmitOk
    error_received = Signal(str, str, str)  # (code, message, isteğin tipi)
    # Kod çalıştırma (FİNAL)
    run_result_received = Signal(object)      # RunResult
    measure_result_received = Signal(object)  # MeasureResult
    run_timed_out = Signal(int)               # soru id: cevap zamanında gelmedi
    measure_timed_out = Signal(int)
    code_error_received = Signal(str, int, str, str)  # (isteğin tipi, soru id, code, message)
    # Bağlantı
    connection_changed = Signal(str)      # ConnectionState değeri
    connection_error = Signal(str)        # ilk bağlantı kurulamadı (giriş ekranında gösterilir)
    connection_lost = Signal(str)         # koptu ve tekrar denenmeyecek (sebep, Türkçe)
    session_replaced = Signal()           # aynı hesapla başka yerden giriş yapıldı
    password_changed = Signal()           # şifre değişti
    password_change_failed = Signal(str)  # şifre değişmedi (Türkçe sebep)
    register_failed = Signal(str)         # kayıt yapılamadı (Türkçe sebep); başarıda logged_in gelir

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.host: str | None = None
        self.port: int | None = None
        self.clock = ServerClock()
        self.exam_identity: str | None = None

        self._socket_open = False         # WebSocket bağlı mı
        self._credentials: LoginRequest | None = None
        self._registration: RegisterRequest | None = None  # cevabı beklenen kayıt isteği
        self._logged_in_once = False      # en az bir kez başarıyla giriş yapıldı mı (otomatik yeniden giriş için)
        self._reconnecting = False
        self._attempt = 0
        self._pending: dict[str, str] = {}  # mesaj id -> istek tipi (cevabı eşleştirmek için)
        self._code_timers: dict[str, QTimer] = {}  # run/measure isteği id -> zaman aşımı sayacı
        self._code_questions: dict[str, int] = {}   # run/measure isteği id -> soru id
        self._new_passwords: dict[str, str] = {}    # change_password isteği id -> yeni şifre
        self._last_received = time.monotonic()

        self._socket = QWebSocket()
        self._socket.connected.connect(self._on_connected)
        self._socket.disconnected.connect(self._on_disconnected)
        self._socket.textMessageReceived.connect(self._on_text_message)
        self._socket.errorOccurred.connect(self._on_error)

        self._ping_timer = QTimer(self)
        self._ping_timer.setInterval(config.PING_INTERVAL_SEC * 1000)
        self._ping_timer.timeout.connect(self._on_ping_tick)

        self._connect_timer = QTimer(self)
        self._connect_timer.setSingleShot(True)
        self._connect_timer.setInterval(CONNECT_TIMEOUT_MS)
        self._connect_timer.timeout.connect(self._on_connect_timeout)

        self._reconnect_timer = QTimer(self)
        self._reconnect_timer.setSingleShot(True)
        self._reconnect_timer.timeout.connect(self._open_socket)

        # Mesaj tipi -> o mesaj gelince yayılacak sinyal
        self._signal_by_type = {
            MsgType.EXAM_START: self.exam_started,
            MsgType.EXAM_UPDATE: self.exam_updated,
            MsgType.EXAM_END: self.exam_ended,
            MsgType.SAVE_OK: self.save_confirmed,
            MsgType.SUBMIT_OK: self.submit_confirmed,
        }

    # ------------------------------------------------------------------
    # Dışarıdan çağrılanlar
    # ------------------------------------------------------------------

    @property
    def is_connected(self) -> bool:
        return self._socket_open

    def login(self, host: str, port: int, username: str, password: str) -> None:
        """Gerekirse bağlanır ve giriş yapar. Sonuç: logged_in / login_failed / connection_error."""
        self._credentials = LoginRequest(username=username, password=password)
        self._logged_in_once = False
        if self._socket_open and (self.host, self.port) == (host, port):
            self._send_login()
            return
        self.close()
        self.host, self.port = host, port
        self._open_socket()

    def register(self, host: str, port: int, form: RegisterRequest) -> None:
        """Gerekirse bağlanır ve kayıt olur. Sonuç: logged_in / register_failed / connection_error.

        Başarılı kayıttan sonra bağlantı koparsa otomatik yeniden giriş öğrenci no + şifreyle yapılır.
        """
        self._registration = form
        self._credentials = None
        self._logged_in_once = False
        if self._socket_open and (self.host, self.port) == (host, port):
            self.request(MsgType.REGISTER, form)
            return
        self.close()
        self._registration = form  # close() siler
        self.host, self.port = host, port
        self._open_socket()

    def request(self, msg_type: str, payload: BaseModel | None = None) -> str | None:
        """İstek yollar ve id'sini döner. Bağlı değilse None (istek gönderilmedi)."""
        if not self._socket_open:
            return None
        msg_id = new_id()
        self._pending[msg_id] = msg_type
        self._socket.sendTextMessage(encode(msg_type, payload, msg_id))
        return msg_id

    def change_password(self, old_password: str, new_password: str) -> bool:
        """Şifre değiştirme isteği. Bağlı değilse False. Sonuç: password_changed / password_change_failed."""
        payload = ChangePasswordRequest(old_password=old_password, new_password=new_password)
        msg_id = self.request(MsgType.CHANGE_PASSWORD, payload)
        if msg_id is None:
            return False
        self._new_passwords[msg_id] = new_password
        return True

    def run_code(self, exam_id: int, question_id: int, code: str) -> bool:
        """Derle + testleri çalıştır. Sonuç: run_result_received, hata: code_error_received,
        RUN_CLIENT_TIMEOUT_SEC içinde cevap gelmezse run_timed_out. Bağlı değilse False."""
        payload = RunCodeRequest(exam_id=exam_id, question_id=question_id, code=code)
        return self._send_code_request(
            MsgType.RUN_CODE, payload, question_id, config.RUN_CLIENT_TIMEOUT_SEC, self.run_timed_out
        )

    def measure_code(self, exam_id: int, question_id: int, code: str) -> bool:
        """Derle + karmaşıklığı ölç (yavaş). Sonuç: measure_result_received."""
        payload = MeasureCodeRequest(exam_id=exam_id, question_id=question_id, code=code)
        return self._send_code_request(
            MsgType.MEASURE_CODE, payload, question_id, config.MEASURE_CLIENT_TIMEOUT_SEC,
            self.measure_timed_out,
        )

    def _send_code_request(self, msg_type: str, payload: BaseModel, question_id: int,
                           timeout_sec: float, timed_out: SignalInstance) -> bool:
        msg_id = self.request(msg_type, payload)
        if msg_id is None:
            return False
        timer = QTimer(self)
        timer.setSingleShot(True)
        timer.timeout.connect(lambda: self._on_code_timeout(msg_id, question_id, timed_out))
        timer.start(int(timeout_sec * 1000))
        self._code_timers[msg_id] = timer
        self._code_questions[msg_id] = question_id
        return True

    def _on_code_timeout(self, msg_id: str, question_id: int, timed_out: SignalInstance) -> None:
        # İstek bekleyenlerden silinir: sonradan gelen cevap eşleşmez ve yok sayılır.
        self._pending.pop(msg_id, None)
        self._drop_code_timer(msg_id)
        timed_out.emit(question_id)

    def cancel_code_requests(self) -> None:
        """Sınav bitti: bekleyen çalıştırma/ölçümlerin geç gelen cevabı sonraki sınavı etkilemesin."""
        for msg_id in list(self._code_timers):
            self._pending.pop(msg_id, None)
            self._drop_code_timer(msg_id)

    def _drop_code_timer(self, msg_id: str) -> None:
        self._code_questions.pop(msg_id, None)
        timer = self._code_timers.pop(msg_id, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()

    def _clear_pending(self) -> None:
        self._pending.clear()
        self._new_passwords.clear()
        for msg_id in list(self._code_timers):
            self._drop_code_timer(msg_id)

    def send_focus_lost(self, exam_id: int) -> None:
        """Öğrenci pencereden çıktı. Sunucu cevap vermez, sadece loglar."""
        if self._socket_open:
            payload = FocusLostRequest(exam_id=exam_id, at=self.clock.now())
            self._socket.sendTextMessage(encode(MsgType.FOCUS_LOST, payload))

    def close(self) -> None:
        """Bağlantıyı kapatır ve yeniden bağlanmayı durdurur (çıkış / pencere kapanışı)."""
        self._stop_reconnecting()
        self._registration = None
        self._logged_in_once = False
        self._ping_timer.stop()
        self._connect_timer.stop()
        self._socket_open = False
        self._clear_pending()
        if self._socket.state() != QAbstractSocket.SocketState.UnconnectedState:
            self._socket.abort()

    # ÖZELLİK: Çıkış — Bağlantıyı kapatır ve kayıtlı giriş bilgisini siler.
    def logout(self) -> None:
        """Öğrenci "Çıkış yap"a bastı: bağlantı kapanır, kayıtlı giriş bilgisi unutulur."""
        self.close()
        self._credentials = None

    # ------------------------------------------------------------------
    # Bağlanma ve yeniden bağlanma
    # ------------------------------------------------------------------

    def _open_socket(self) -> None:
        self._connect_timer.start()
        self._socket.open(QUrl(f"ws://{self.host}:{self.port}"))

    # ÖZELLİK: Oturum ve yeniden bağlanma — Bağlantı koparsa bir süre sonra otomatik tekrar bağlanmayı planlar.
    def _schedule_reconnect(self) -> None:
        delay = RECONNECT_DELAYS_SEC[min(self._attempt, len(RECONNECT_DELAYS_SEC) - 1)]
        delay += random.uniform(0, 1)  # 40 öğrenci aynı saniyede saldırmasın
        self._attempt += 1
        logger.info("Yeniden bağlanma denemesi %d, %.1f sn sonra", self._attempt, delay)
        self._reconnect_timer.start(int(delay * 1000))

    def _stop_reconnecting(self) -> None:
        self._reconnecting = False
        self._attempt = 0
        self._reconnect_timer.stop()

    def _give_up(self, reason: str) -> None:
        """Bağlantı koptu ve bir daha denemeyeceğiz."""
        self._stop_reconnecting()
        self._registration = None  # tekrar gönderilmez; öğrenci yeniden denerse "kayıtlı" cevabı alır
        self._logged_in_once = False
        self.connection_changed.emit(ConnectionState.OFFLINE)
        self.connection_lost.emit(reason)

    # ------------------------------------------------------------------
    # QWebSocket olayları
    # ------------------------------------------------------------------

    def _on_connected(self) -> None:
        self._connect_timer.stop()
        self._socket_open = True
        self._last_received = time.monotonic()
        self._ping_timer.start()
        if self._registration is not None:
            self.request(MsgType.REGISTER, self._registration)
        elif self._credentials is not None:
            self._send_login()

    def _on_disconnected(self) -> None:
        self._ping_timer.stop()
        self._clear_pending()
        if not self._socket_open:
            return  # hiç bağlanamadık; _on_error / _on_connect_timeout ilgilendi
        self._socket_open = False
        if self._socket.closeCode().value == CLOSE_DUPLICATE_SESSION:  # closeCode() enum döner
            self._stop_reconnecting()
            self._logged_in_once = False
            self.connection_changed.emit(ConnectionState.OFFLINE)
            self.session_replaced.emit()
        elif self._socket.closeCode().value == CLOSE_ACCOUNT_CHANGED:
            self._give_up("Hesap bilgileri değişti. Yeni bilgilerinle tekrar giriş yap.")
        elif self._logged_in_once:
            self._reconnecting = True
            self.connection_changed.emit(ConnectionState.RECONNECTING)
            self._schedule_reconnect()
        else:
            self._give_up("Sunucuyla bağlantı koptu.")

    def _on_error(self, error: QAbstractSocket.SocketError) -> None:
        logger.info("WebSocket hatası: %s (%s)", error, self._socket.errorString())
        if self._socket_open or not self._connect_timer.isActive():
            return  # bağlıyken oluşan hata disconnected olarak gelir; zaman aşımı ise zaten işlendi
        self._connect_timer.stop()
        self._connect_failed(self._connect_error_message(error))

    def _on_connect_timeout(self) -> None:
        self._socket.abort()
        self._connect_failed(
            "Sunucuya bağlanılamadı (zaman aşımı). IP adresini ve ağ bağlantınızı kontrol edin."
        )

    def _connect_failed(self, message: str) -> None:
        if self._reconnecting:
            self._schedule_reconnect()  # sessizce tekrar dene
        else:
            self._credentials = None
            self._registration = None
            self.connection_error.emit(message)

    @staticmethod
    def _connect_error_message(error: QAbstractSocket.SocketError) -> str:
        if error == QAbstractSocket.SocketError.ConnectionRefusedError:
            return "Sunucuya bağlanılamadı. Eğitmen uygulamasının açık olduğundan emin olun."
        if error == QAbstractSocket.SocketError.HostNotFoundError:
            return "Sunucu adresi bulunamadı. IP adresini kontrol edin."
        return "Sunucuya bağlanılamadı. Ağ bağlantınızı ve IP adresini kontrol edin."

    def _on_ping_tick(self) -> None:
        if time.monotonic() - self._last_received > PONG_TIMEOUT_SEC:
            logger.info("Sunucudan %d sn ses yok; bağlantı ölü sayılıyor", PONG_TIMEOUT_SEC)
            self._socket.abort()  # disconnected sinyali -> yeniden bağlanma
            return
        self.request(MsgType.PING, PingRequest())

    def _send_login(self) -> None:
        assert self._credentials is not None
        self.request(MsgType.LOGIN, self._credentials)

    # ------------------------------------------------------------------
    # Gelen mesajlar
    # ------------------------------------------------------------------

    def _on_text_message(self, text: str) -> None:
        self._last_received = time.monotonic()
        try:
            envelope = decode(text)
            payload = parse_payload(envelope)
        except ProtocolError:
            logger.warning("Sunucudan çözülemeyen mesaj geldi")
            return
        request_type = self._pending.pop(envelope.id, "") if envelope.id else ""
        question_id = self._code_questions.get(envelope.id or "")
        if envelope.id:
            self._drop_code_timer(envelope.id)
        if isinstance(payload, ErrorPayload) and question_id is not None:
            # Hata mesajında soru yoktur; hangi sorunun isteği olduğu id'den bulunur.
            self.code_error_received.emit(request_type, question_id, payload.code, payload.message)
            return
        self._dispatch(envelope, payload, request_type)

    def _dispatch(self, envelope: Envelope, payload: BaseModel, request_type: str) -> None:
        """Mesajı tipine göre doğru sinyale yönlendirir."""
        if isinstance(payload, (ExamStart, ExamUpdate, Pong)):
            self.clock.update(payload.server_now)  # geri sayım sunucu saatine göre olsun

        if isinstance(payload, LoginOk):
            self._on_login_ok(payload)
        elif isinstance(payload, ChangePasswordOk):
            self._on_password_changed(envelope.id or "")
        elif isinstance(payload, ErrorPayload):
            self._on_error_message(payload, request_type)
        elif isinstance(payload, (RunResult, MeasureResult)):
            # Zaman aşımına uğramış (artık beklenmeyen) isteğin geç cevabı yok sayılır.
            if request_type:
                signal = self.run_result_received if isinstance(payload, RunResult) \
                    else self.measure_result_received
                signal.emit(payload)
        elif envelope.type in self._signal_by_type:
            if isinstance(payload, ExamStart):
                self.exam_identity = envelope.id if envelope.id and envelope.id.startswith("exam:") else None
            if envelope.type in (MsgType.SAVE_OK, MsgType.SUBMIT_OK) and not request_type:
                return
            self._signal_by_type[envelope.type].emit(payload)
        # pong: saat yukarıda güncellendi, başka iş yok

    def _on_login_ok(self, payload: LoginOk) -> None:
        if self._registration is not None:
            # Kayıt oldu: bundan sonra (yeniden bağlanınca) normal girişle devam edilir.
            form = self._registration
            self._credentials = LoginRequest(username=form.student_no.strip(), password=form.password)
            self._registration = None
        self._logged_in_once = True
        self._stop_reconnecting()
        # Önce logged_in: başka öğrenci girdiyse ekran eski cevapları siler. Ters sırada "bağlandı" haberi,
        # önceki öğrencinin kaydedilmemiş cevaplarını yeni öğrencinin adına gönderirdi.
        self.logged_in.emit(payload.user)
        self.connection_changed.emit(ConnectionState.CONNECTED)

    def _on_password_changed(self, msg_id: str) -> None:
        new_password = self._new_passwords.pop(msg_id, None)
        if new_password is None:
            return  # beklenmeyen cevap
        # Bağlantı koparsa otomatik yeniden giriş yeni şifreyle yapılsın.
        if self._credentials is not None:
            self._credentials = LoginRequest(username=self._credentials.username, password=new_password)
        self.password_changed.emit()

    def _on_error_message(self, payload: ErrorPayload, request_type: str) -> None:
        if request_type == MsgType.CHANGE_PASSWORD:
            self.password_change_failed.emit(payload.message)
            return
        if request_type == MsgType.REGISTER:
            self._registration = None
            self.register_failed.emit(payload.message)
            return
        if request_type != MsgType.LOGIN:
            self.error_received.emit(payload.code, payload.message, request_type)
            return
        if self._logged_in_once or self._reconnecting:
            # Otomatik yeniden girişte hata (ör. şifre değiştirildi): öğrenci elle girmeli.
            self.close()
            self._give_up(f"Tekrar giriş yapılamadı: {payload.message}")
        else:
            self._credentials = None
            self.login_failed.emit(payload.message)
