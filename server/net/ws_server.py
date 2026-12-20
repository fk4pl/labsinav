"""WebSocket sunucusu. (Sahibi: A)

- Kendi asyncio döngüsüyle AYRI BİR THREAD'de çalışır, böylece Qt arayüzü donmaz.
- Gelen her mesaj tipine göre HANDLERS sözlüğündeki fonksiyon çağrılır.
  Yeni mesaj tipi eklemek: `async def handle_xxx(server, client, envelope)` yaz,
  HANDLERS sözlüğüne ekle. Giriş gerektirmiyorsa PUBLIC_TYPES'a da ekle.
- Kurallar (süre doldu mu, zaten gönderildi mi...) server/services/exam_session.py'dedir.
  Bu dosya sadece mesajları alır, servisi çağırır ve cevabı/yayını gönderir.
- Veri tabanı işleri asyncio.to_thread ile ayrı thread'de yapılır; böylece bir öğrencinin
  kaydı diğerlerini bekletmez.
- Kod çalıştırma/ölçme/puanlama uzun sürer; bunlar asyncio.to_thread ile DEĞİL, ayrı executor'larla
  yapılır (docs/PROMPTLAR_FINAL.md K9). Yoksa sırada bekleyen ölçümler cevap kayıtlarını geciktirirdi.
- Arayüze haber vermek için ServerObserver kullanılır. DİKKAT: observer metotları
  sunucu thread'inde çağrılır; Qt tarafı bunları Signal'e çevirmelidir
  (bkz. instructor_app/server_bridge.py).

Kullanım:
    server = start_server(observer)   # port doluysa OSError fırlatır
    server.start_exam(exam_id)        # eğitmen arayüzünden (Qt thread'i)
    ...
    server.stop()
"""

import asyncio
import contextlib
import logging
import math
import threading
import time
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from typing import Any, Protocol, TypeVar

from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

from evaluator.compiler import CompilerMissingError
from evaluator.runner import EvaluationCancelled
from server.db.models import User, utcnow
from server.services import code_eval, exam_session, grading
from server.services import registration
from server.services.auth import PasswordChangeError, authenticate, change_password, load_user
from server.services.registration import RegistrationError
from server.services.event_log import Event, log_event
from server.services.exam_session import ExamSessionError, FinishedExam
from shared import config
from shared.protocol import (
    ChangePasswordOk,
    ChangePasswordRequest,
    RegisterRequest,
    Envelope,
    ErrorCode,
    ExamEnd,
    ExamUpdate,
    FocusLostRequest,
    LoginOk,
    LoginRequest,
    MeasureCodeRequest,
    MeasureResult,
    MsgType,
    Pong,
    ProtocolError,
    RunCodeRequest,
    RunResult,
    SaveAnswerRequest,
    SaveOk,
    SubmitOk,
    SubmitRequest,
    UserInfo,
    decode,
    encode,
    make_error,
    parse_payload,
)

logger = logging.getLogger(__name__)

# Aynı öğrenci başka yerden girince eski bağlantıyı bu kodla kapatırız.
CLOSE_DUPLICATE_SESSION = 4001
CLOSE_ACCOUNT_CHANGED = 4002

# Öğrenci kaydı: aynı IP'den art arda bu kadar yanlış sınıf kodu girilirse bu süre beklenir.
MAX_WRONG_JOIN_CODES = 5
JOIN_CODE_LOCK_SEC = 60

# Süresi dolan sınav kontrolü bu aralıkla yapılır (saniye).
EXAM_TICK_SEC = 1.0

# Qt thread'inden çağrılan işlemlerin en fazla bekleme süresi (saniye).
CALL_TIMEOUT_SEC = 30

# Kapanırken yarım kalan arka plan işlerinin (puanlama vb.) bitmesi için beklenen süre (saniye).
SHUTDOWN_GRACE_SEC = 5

T = TypeVar("T")


@dataclass(frozen=True)
class ConnectedStudent:
    """Giriş yapmış bir öğrencinin özeti (arayüzde göstermek için)."""

    user_id: int
    username: str
    full_name: str
    class_id: int | None
    class_name: str | None
    ip: str
    connected_at: datetime


class ServerObserver(Protocol):
    """Sunucudaki olaylardan haberdar olmak isteyenler bu metotları yazar.

    Hepsini yazmak zorunlu değildir; observer'da olmayan metot sessizce atlanır.
    """

    def on_student_connected(self, student: ConnectedStudent) -> None: ...

    def on_student_disconnected(self, student: ConnectedStudent) -> None: ...

    def on_answer_saved(self, student: ConnectedStudent, exam_id: int, answered_count: int) -> None: ...

    # Otomatik gönderilen öğrenci o an bağlı olmayabilir; bu yüzden sadece kullanıcı adı.
    def on_submitted(self, username: str, exam_id: int, auto_submitted: bool) -> None: ...

    def on_exam_finished(self, exam_id: int, reason: str) -> None: ...

    def on_focus_lost(self, student: ConnectedStudent, exam_id: int) -> None: ...

    # Sunucu açılırken gcc bulunamadı: kod soruları değerlendirilemeyecek.
    def on_evaluator_missing(self) -> None: ...


@dataclass
class CodeSlot:
    """Bir öğrencinin run_code (veya measure_code) hakkı: aynı anda tek iş, işler arası bekleme süresi."""

    busy: bool = False
    last_request: float | None = None  # time.monotonic()


@dataclass
class ClientState:
    """Tek bir WebSocket bağlantısının durumu."""

    websocket: ServerConnection
    ip: str
    student: ConnectedStudent | None = None  # giriş yapınca dolar
    login_ready: bool = False  # login_ok gönderilmeden sınav olayı yollanmaz
    extra: dict = field(default_factory=dict)  # ileride modüller kendi verilerini koyabilir

    async def send(self, text: str) -> None:
        try:
            await self.websocket.send(text)
        except ConnectionClosed:
            pass  # bağlantı kopmuş; temizlik _handle_connection'da yapılır

    async def send_error(self, code: str, message: str, msg_id: str | None) -> None:
        await self.send(make_error(code, message, msg_id))


class WsServer:
    def __init__(
        self,
        observer: ServerObserver | None = None,
        host: str = "0.0.0.0",
        port: int = config.WS_PORT,
        clock: Callable[[], datetime] = utcnow,
        tick_interval: float = EXAM_TICK_SEC,
    ) -> None:
        self.observer = observer
        self.host = host
        self.port = port  # port=0 verilirse start() sonrası gerçek port yazılır
        self.clock = clock  # "şu an" — testler sahte saat verir
        self.tick_interval = tick_interval
        self._sessions: dict[int, ClientState] = {}  # user_id -> bağlantı
        self._lock = threading.Lock()                # _sessions Qt thread'inden de okunur
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_future: asyncio.Future | None = None
        self._ready = threading.Event()
        self._start_error: OSError | None = None
        self._background_tasks: set[asyncio.Task] = set()  # çöp toplayıcı silmesin diye
        # (öğrenci id, "run" | "measure") -> hak. Bağlantıya değil öğrenciye bağlı: yeniden
        # bağlanmak bekleme süresini sıfırlamaz. Sadece sunucu thread'i kullanır.
        self._code_slots: dict[tuple[int, str], CodeSlot] = {}
        # IP -> (art arda yanlış sınıf kodu sayısı, bekleme bitişi). Bellekte tutulur; sadece
        # sunucu thread'inden kullanılır. Bağlantı başına tutulsaydı yeniden bağlanınca sıfırlanırdı.
        self._join_code_failures: dict[str, tuple[int, datetime | None]] = {}
        # Puanlama sırası: kâğıtlar tek tek puanlanır. Bu thread ağır iş yapmaz; derleme, test ve
        # ölçümü code_eval'deki executor'lara verip sonuçlarını bekler.
        self._grading_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Puanlama")

    # ------------------------------------------------------------------
    # Başlatma / durdurma (Qt thread'inden çağrılır)
    # ------------------------------------------------------------------

    def start(self, timeout: float = 5.0) -> None:
        """Sunucuyu ayrı thread'de başlatır ve dinlemeye başlayana kadar bekler."""
        self._thread = threading.Thread(target=self._run, name="WsServer", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout):
            raise OSError("Sunucu zamanında başlatılamadı.")
        if self._start_error is not None:
            raise self._start_error

    def stop(self) -> None:
        """Tüm bağlantıları kapatıp sunucuyu durdurur. Zaten durmuşsa bir şey yapmaz."""
        if self._loop is not None and self._stop_future is not None and not self._loop.is_closed():
            self._loop.call_soon_threadsafe(self._finish)
        if self._thread is not None:
            self._thread.join(timeout=5)

    def connected_students(self) -> list[ConnectedStudent]:
        """Şu an bağlı ve giriş yapmış öğrenciler (her thread'den çağrılabilir)."""
        with self._lock:
            return [c.student for c in self._sessions.values() if c.student is not None]

    # ------------------------------------------------------------------
    # Eğitmen işlemleri (Qt thread'inden çağrılır)
    # Hata olursa ExamSessionError fırlatır; arayüz exc.message'ı gösterir.
    # ------------------------------------------------------------------

    def start_exam(self, exam_id: int) -> datetime:
        """Sınavı başlatır, sınıftaki bağlı öğrencilere exam_start yollar. Bitiş saatini döner."""
        return self._call_in_loop(self._start_exam(exam_id))

    def extend_exam(self, exam_id: int, minutes: int) -> datetime:
        """Süre ekler, öğrencilere exam_update yollar. Yeni bitiş saatini döner."""
        return self._call_in_loop(self._extend_exam(exam_id, minutes))

    def reopen_exam(self, exam_id: int, minutes: int) -> datetime:
        """Bitmiş sınavı ek süreyle yeniden açar, kâğıdı olan bağlı öğrencilere exam_start yollar."""
        return self._call_in_loop(self._reopen_exam(exam_id, minutes))

    def stop_exam(self, exam_id: int) -> None:
        """Sınavı erken bitirir; gönderilmemiş cevaplar otomatik gönderilir."""
        self._call_in_loop(self._stop_exam(exam_id))

    def _call_in_loop(self, coro: Coroutine[Any, Any, T]) -> T:
        """Başka thread'den, sunucu thread'indeki asyncio döngüsünde iş çalıştırır ve bekler."""
        if self._loop is None or not self._loop.is_running():
            coro.close()
            raise ExamSessionError(ErrorCode.INTERNAL, "Sunucu çalışmıyor.")
        future = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return future.result(timeout=CALL_TIMEOUT_SEC)

    # ------------------------------------------------------------------
    # Sunucu thread'i
    # ------------------------------------------------------------------

    def _finish(self) -> None:
        if self._stop_future is not None and not self._stop_future.done():
            self._stop_future.set_result(None)

    def _run(self) -> None:
        asyncio.run(self._main())

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop_future = self._loop.create_future()
        code_eval.start()
        if not code_eval.compiler_available():
            logger.warning("gcc bulunamadı: kod soruları değerlendirilemeyecek")
            self.notify("on_evaluator_missing")  # start() dönmeden önce: arayüz açılırken bilsin
        try:
            async with serve(
                self._handle_connection, self.host, self.port, max_size=config.MAX_MESSAGE_BYTES
            ) as ws_server:
                self.port = ws_server.sockets[0].getsockname()[1]
                ticker = asyncio.create_task(self._exam_ticker())
                self._spawn(self._grade_leftovers())
                self._ready.set()
                await self._stop_future
                ticker.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await ticker
                code_eval.shutdown()  # çalışan C programı öldürülür, kuyruk iptal edilir
                await self._finish_background_tasks()
                self._grading_executor.shutdown(wait=False, cancel_futures=True)
        except OSError as exc:
            self._start_error = exc
            self._ready.set()

    async def _handle_connection(self, websocket: ServerConnection) -> None:
        client = ClientState(websocket=websocket, ip=websocket.remote_address[0])
        try:
            async for raw in websocket:
                await self._dispatch(client, raw)
        except ConnectionClosed:
            pass
        finally:
            await self._unregister(client)

    # ÖZELLİK: Mesaj yönlendirme (HANDLERS) — Gelen JSON mesajı çözer, giriş kontrolü yapar ve HANDLERS'taki fonksiyona yollar.
    async def _dispatch(self, client: ClientState, raw: str | bytes) -> None:
        """Gelen mesajı çözer ve uygun handler'a yönlendirir."""
        msg_id = None
        try:
            envelope = decode(raw)
            msg_id = envelope.id
            if client.student is None and envelope.type not in PUBLIC_TYPES:
                await client.send_error(
                    ErrorCode.NOT_AUTHENTICATED, "Önce giriş yapmalısınız.", msg_id
                )
                return
            if client.student is not None and not self._is_current(client):
                return  # öğrenci başka yerden girdi; kapanmakta olan eski bağlantı artık işlem yapamaz
            handler = HANDLERS.get(envelope.type)
            if handler is None:
                await client.send_error(
                    ErrorCode.UNKNOWN_TYPE, "Bu istek sunucu tarafından desteklenmiyor.", msg_id
                )
                return
            await handler(self, client, envelope)
        except ProtocolError as exc:
            await client.send_error(exc.code, exc.message, msg_id)
        except ExamSessionError as exc:
            await client.send_error(exc.code, exc.message, msg_id)
        except Exception:
            logger.exception("Mesaj işlenirken beklenmeyen hata")
            await client.send_error(
                ErrorCode.INTERNAL, "Sunucuda beklenmeyen bir hata oluştu.", msg_id
            )

    # ------------------------------------------------------------------
    # Oturum kaydı
    # ------------------------------------------------------------------

    # ÖZELLİK: Oturum ve yeniden bağlanma — Öğrenciyi bağlı listesine ekler; aynı öğrencinin eski bağlantısını kapatır.
    async def register(self, client: ClientState, student: ConnectedStudent) -> None:
        """Girişi kaydeder. Aynı öğrenci başka yerden bağlıysa eski bağlantıyı kapatır."""
        with self._lock:
            old = self._sessions.get(student.user_id)
            client.student = student
            self._sessions[student.user_id] = client
        if old is not None and old is not client:
            await self.log(
                Event.DUPLICATE_SESSION, username=student.username, ip=client.ip,
                detail=f"Eski bağlantı kapatıldı (eski IP: {old.ip})",
            )
            # Kapatmayı beklemeyiz: eski bilgisayar ağdan kopmuşsa kapanma 10 sn sürebilir.
            self._spawn(
                old.websocket.close(CLOSE_DUPLICATE_SESSION, "Bu hesapla başka bir yerden giriş yapıldı.")
            )
            self.notify("on_student_disconnected", old.student)
        self.notify("on_student_connected", student)

    def _is_current(self, client: ClientState) -> bool:
        """Bu bağlantı, öğrencinin güncel (en son giriş yaptığı) oturumu mu?"""
        assert client.student is not None
        with self._lock:
            return self._sessions.get(client.student.user_id) is client

    async def _unregister(self, client: ClientState) -> None:
        if client.student is None:
            return
        with self._lock:
            # Yerine yeni bağlantı geçtiyse (duplicate) kaydı silme.
            if self._sessions.get(client.student.user_id) is not client:
                return
            del self._sessions[client.student.user_id]
        self.notify("on_student_disconnected", client.student)
        await self.log(Event.DISCONNECTED, username=client.student.username, ip=client.ip)

    def _clients_in_class(self, class_id: int) -> list[ClientState]:
        with self._lock:
            return [
                c for c in self._sessions.values()
                if c.login_ready and c.student is not None and c.student.class_id == class_id
            ]

    # ------------------------------------------------------------------
    # Sınav akışı (sunucu thread'inde)
    # ------------------------------------------------------------------

    async def _start_exam(self, exam_id: int) -> datetime:
        started = await asyncio.to_thread(exam_session.start_exam, exam_id, self.clock())
        await self.log(Event.EXAM_STARTED, exam_id=exam_id, detail=f"Bitiş: {started.ends_at.isoformat()}")
        # Öğrencilere gönderim arka planda yapılır: eğitmen arayüzü 40 öğrencinin
        # exam_start'ının hazırlanmasını beklemesin (yük testinde bulunan bekleme).
        self._spawn(self._send_exam_start_to_class(started.class_id, exam_id))
        return started.ends_at

    # ÖZELLİK: Sınav başlatma ve dağıtma — Sınıftaki bağlı tüm öğrencilere exam_start gönderir.
    async def _send_exam_start_to_class(self, class_id: int, exam_id: int) -> None:
        # Üyelik girişten sonra değişebilir; servis güncel sınıfı doğrular.
        with self._lock:
            clients = [client for client in self._sessions.values() if client.login_ready]
        for client in clients:
            try:
                await self.send_exam_start(client, exam_id)
            except ExamSessionError as error:
                if error.code == ErrorCode.NOT_AUTHENTICATED:
                    self._spawn(client.websocket.close(CLOSE_ACCOUNT_CHANGED, error.message))
                continue
            except Exception:
                # Bir öğrencideki hata diğerlerini engellemesin; öğrenci tekrar girince sınavı alır.
                logger.exception("exam_start gönderilemedi (%s)", client.student)

    async def _extend_exam(self, exam_id: int, minutes: int) -> datetime:
        updated = await asyncio.to_thread(exam_session.extend_exam, exam_id, minutes, self.clock())
        await self.log(
            Event.EXAM_EXTENDED, exam_id=exam_id,
            detail=f"+{minutes} dk, yeni bitiş: {updated.ends_at.isoformat()}",
        )
        message = encode(
            MsgType.EXAM_UPDATE,
            ExamUpdate(exam_id=exam_id, ends_at=updated.ends_at, server_now=self.clock()),
        )
        for client in self._clients_in_class(updated.class_id):
            await client.send(message)
        return updated.ends_at

    # ÖZELLİK: Sınavı yeniden açma — Yeniden açılan sınavı loglar ve öğrencilere tekrar gönderir.
    async def _reopen_exam(self, exam_id: int, minutes: int) -> datetime:
        reopened = await asyncio.to_thread(exam_session.reopen_exam, exam_id, minutes, self.clock())
        await self.log(
            Event.EXAM_REOPENED, exam_id=exam_id,
            detail=f"+{minutes} dk, yeni bitiş: {reopened.ends_at.isoformat()}, "
                   f"yeniden açılan kâğıt: {reopened.reopened_count}",
        )
        # Sınava girmemiş öğrencilerde send_exam_start EXAM_NOT_ACTIVE verir ve atlanır.
        self._spawn(self._send_exam_start_to_class(reopened.class_id, exam_id))
        return reopened.ends_at

    async def _stop_exam(self, exam_id: int) -> None:
        finished = await asyncio.to_thread(exam_session.stop_exam, exam_id, self.clock())
        await self.log(Event.EXAM_STOPPED, exam_id=exam_id)
        await self._announce_finished(finished)

    # ÖZELLİK: Süre yönetimi (ends_at) — Her saniye süresi dolan sınavları bulup bitirir.
    async def _exam_ticker(self) -> None:
        """Saniyede bir süresi dolan sınavları bitirir.

        Süre veri tabanındaki ends_at'ten okunduğu için uygulama kapatılıp açılsa da
        sınav kaldığı yerden devam eder.
        """
        while True:
            try:
                finished_list = await asyncio.to_thread(exam_session.finish_expired_exams, self.clock())
                for finished in finished_list:
                    await self._announce_finished(finished)
            except Exception:
                logger.exception("Süre kontrolünde hata")
            await asyncio.sleep(self.tick_interval)

    async def _announce_finished(self, finished: FinishedExam) -> None:
        """Bitmiş sınav için: otomatik gönderimleri logla, exam_end yolla, puanlamayı başlat."""
        for item in finished.auto_submitted:
            await self.log(
                Event.AUTO_SUBMITTED, username=item.username, exam_id=finished.exam_id,
                detail=finished.reason, at=item.submitted_at,
            )
            self.notify("on_submitted", item.username, finished.exam_id, True)
        message = encode(MsgType.EXAM_END, ExamEnd(exam_id=finished.exam_id, reason=finished.reason))
        for client in self._clients_in_class(finished.class_id):
            await client.send(message)
        self.notify("on_exam_finished", finished.exam_id, finished.reason)
        self.grade_in_background([item.submission_id for item in finished.auto_submitted])

    async def send_exam_start(self, client: ClientState, exam_id: int) -> None:
        """Öğrenciyi sınava sokar ve exam_start (kayıtlı cevaplarla) gönderir."""
        assert client.student is not None
        if not client.login_ready or not self._is_current(client):
            return
        exam_start, identity, class_id, class_name = await asyncio.to_thread(
            exam_session.join_exam_for_connection, exam_id, client.student.user_id,
            client.student.username, client.ip, self.clock()
        )
        if self._is_current(client):
            client.student = replace(client.student, class_id=class_id, class_name=class_name)
            # Bağımsız exam_start olayının sabit kimliği, yedeğin doğru sınava ait olmasını sağlar.
            await client.send(encode(MsgType.EXAM_START, exam_start, "exam:" + identity))

    # ------------------------------------------------------------------
    # Yardımcılar
    # ------------------------------------------------------------------

    def grade_in_background(self, submission_ids: list[int]) -> None:
        """Puanlamayı arka planda, tek tek yapar. Bir hata diğerlerini durdurmaz."""
        if submission_ids:
            self._spawn(self._grade_all(submission_ids))

    async def _grade_leftovers(self) -> None:
        """Açılışta: önceki çalışmada puanlanamadan kalmış kâğıtları puanlar."""
        try:
            leftovers = await asyncio.to_thread(grading.ungraded_submission_ids)
        except Exception:
            logger.exception("Puanlanmamış kâğıtlar okunamadı")
            return
        if leftovers:
            logger.info("Puanlanmamış %d kâğıt puanlanıyor", len(leftovers))
            await self._grade_all(leftovers)

    async def _finish_background_tasks(self) -> None:
        """Kapanırken: devam eden puanlamaların bitmesini kısa bir süre bekler."""
        pending = list(self._background_tasks)
        if not pending:
            return
        _, still_running = await asyncio.wait(pending, timeout=SHUTDOWN_GRACE_SEC)
        for task in still_running:
            task.cancel()  # kalanlar bir sonraki açılışta _grade_leftovers ile puanlanır

    async def _grade_all(self, submission_ids: list[int]) -> None:
        loop = asyncio.get_running_loop()
        for submission_id in submission_ids:
            try:
                await loop.run_in_executor(self._grading_executor, grading.grade_submission, submission_id)
            except EvaluationCancelled:
                logger.info("Sunucu kapanıyor; kâğıt %s sonraki açılışta puanlanacak", submission_id)
            except Exception:
                logger.exception("Puanlama hatası (submission %s)", submission_id)

    def take_code_slot(self, student_id: int, kind: str, cooldown_sec: float) -> CodeSlot:
        """Öğrencinin çalıştırma/ölçme hakkını alır; önceki iş sürüyorsa veya çok erkense RUN_BUSY.

        İş bitince çağıran `slot.busy = False` yapar.
        """
        slot = self._code_slots.setdefault((student_id, kind), CodeSlot())
        now = time.monotonic()
        too_early = slot.last_request is not None and now - slot.last_request < cooldown_sec
        if slot.busy or too_early:
            raise ExamSessionError(
                ErrorCode.RUN_BUSY,
                "Önceki işlem bitmeden veya bekleme süresi dolmadan tekrar çalıştırılamaz.",
            )
        slot.busy, slot.last_request = True, now
        return slot

    # ÖZELLİK: Öğrenci kaydı ve kayıt kodu — Yanlış kod yüzünden bu IP'nin kaç saniye beklemesi gerektiğini döner.
    def join_code_wait_sec(self, ip: str) -> int:
        """Bu IP kayıt denemesi için kaç saniye daha beklemeli (0 = bekleme yok)."""
        _count, locked_until = self._join_code_failures.get(ip, (0, None))
        if locked_until is None:
            return 0
        remaining = (locked_until - self.clock()).total_seconds()
        if remaining <= 0:
            self._join_code_failures.pop(ip, None)  # süre doldu: sayaç sıfırdan başlar
            return 0
        return math.ceil(remaining)

    def note_wrong_join_code(self, ip: str) -> None:
        count = self._join_code_failures.get(ip, (0, None))[0] + 1
        locked_until = None
        if count >= MAX_WRONG_JOIN_CODES:
            locked_until = self.clock() + timedelta(seconds=JOIN_CODE_LOCK_SEC)
        self._join_code_failures[ip] = (count, locked_until)

    def clear_join_code_failures(self, ip: str) -> None:
        self._join_code_failures.pop(ip, None)

    async def log(self, event: str, at: datetime | None = None, **fields: Any) -> None:
        """Olayı ayrı thread'de loglar (dosya + veri tabanı yazması döngüyü bekletmesin)."""
        await asyncio.to_thread(log_event, event, at=at or self.clock(), **fields)

    def notify(self, method: str, *args: Any) -> None:
        """Observer'a haber verir. Observer'da bu metot yoksa veya hata verirse atlanır."""
        if self.observer is None or any(arg is None for arg in args):
            return
        callback = getattr(self.observer, method, None)
        if callback is None:
            return
        try:
            callback(*args)
        except Exception:
            logger.exception("Observer hatası: %s", method)

    def _spawn(self, coro: Coroutine[Any, Any, Any]) -> None:
        task = asyncio.create_task(coro)
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)


def start_server(observer: ServerObserver | None = None, port: int = config.WS_PORT) -> WsServer:
    """Sunucuyu oluşturup başlatır. Port kullanımdaysa OSError fırlatır."""
    server = WsServer(observer=observer, port=port)
    server.start()
    return server


# ----------------------------------------------------------------------
# Mesaj handler'ları
# ----------------------------------------------------------------------

Handler = Callable[[WsServer, ClientState, Envelope], Awaitable[None]]


# ÖZELLİK: Giriş ve rol kontrolü — Öğrenci girişini işler: şifre, rol (sadece öğrenci) ve pasif hesap kontrolü.
async def handle_login(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    request = parse_payload(envelope)
    assert isinstance(request, LoginRequest)
    if client.student is not None:
        await client.send_error(ErrorCode.BAD_REQUEST, "Zaten giriş yapılmış.", envelope.id)
        return

    # bcrypt yavaştır; ayrı thread'de çalıştır ki diğer öğrenciler beklemesin.
    user = await asyncio.to_thread(authenticate, request.username, request.password)
    if user is None:
        await server.log(
            Event.LOGIN_FAILED, username=request.username.strip(), ip=client.ip,
            detail="Hatalı kullanıcı adı veya şifre",
        )
        await client.send_error(
            ErrorCode.INVALID_CREDENTIALS, "Öğrenci numarası veya şifre hatalı.", envelope.id
        )
        return
    if user.role != "student":
        await server.log(
            Event.LOGIN_FAILED, username=user.username, ip=client.ip,
            detail="Öğrenci olmayan hesapla öğrenci uygulamasına giriş",
        )
        await client.send_error(
            ErrorCode.NOT_STUDENT, "Bu uygulamaya yalnızca öğrenciler giriş yapabilir.", envelope.id
        )
        return
    if not user.is_active:
        await server.log(
            Event.LOGIN_FAILED, username=user.username, ip=client.ip, detail="Pasif hesapla giriş denemesi",
        )
        await client.send_error(
            ErrorCode.ACCOUNT_INACTIVE, "Hesabınız pasif, eğitmene başvurun.", envelope.id
        )
        return

    await _complete_login(server, client, user, envelope.id)


async def _complete_login(server: WsServer, client: ClientState, user: User, msg_id: str | None) -> None:
    """Kimliği doğrulanmış öğrenciyi oturuma alır: login_ok, varsa aktif sınavın exam_start'ı."""
    class_name = user.school_class.name if user.school_class else None
    student = ConnectedStudent(
        user_id=user.id, username=user.username, full_name=user.full_name,
        class_id=user.class_id, class_name=class_name, ip=client.ip, connected_at=server.clock(),
    )
    await server.register(client, student)
    await server.log(Event.LOGIN, username=user.username, ip=client.ip)
    user_info = UserInfo(
        id=user.id, username=user.username, full_name=user.full_name, class_name=class_name
    )
    await client.send(encode(MsgType.LOGIN_OK, LoginOk(user=user_info), msg_id))
    client.login_ready = True

    # Sınav başladıktan sonra giren veya bağlantısı kopup geri gelen öğrenci:
    # exam_start kayıtlı cevaplarıyla birlikte tekrar gönderilir.
    exam_id = await asyncio.to_thread(
        exam_session.find_active_exam_for_student, user.id, server.clock()
    )
    if exam_id is not None:
        await server.send_exam_start(client, exam_id)


# ÖZELLİK: Öğrenci kaydı ve kayıt kodu — register mesajını işler; aynı IP'den çok yanlış kodu engeller.
async def handle_register(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    """Öğrenci kendi hesabını oluşturur; başarılıysa normal giriş akışıyla oturum açılır."""
    request = parse_payload(envelope)
    assert isinstance(request, RegisterRequest)
    if client.student is not None:
        await client.send_error(ErrorCode.BAD_REQUEST, "Zaten giriş yapılmış.", envelope.id)
        return
    wait = server.join_code_wait_sec(client.ip)
    if wait:
        await client.send_error(
            ErrorCode.TOO_MANY_ATTEMPTS,
            f"Çok sayıda hatalı sınıf kodu girildi. {wait} saniye sonra tekrar deneyin.", envelope.id,
        )
        return
    try:
        # bcrypt yavaştır; ayrı thread'de çalıştır ki diğer öğrenciler beklemesin.
        user_id = await asyncio.to_thread(
            registration.register_student, request.first_name, request.last_name, request.student_no,
            request.join_code, request.password, request.password_again,
        )
    except RegistrationError as exc:
        if exc.wrong_code:
            server.note_wrong_join_code(client.ip)
        await client.send_error(ErrorCode.REGISTER_REJECTED, exc.message, envelope.id)
        return
    server.clear_join_code_failures(client.ip)
    user = await asyncio.to_thread(load_user, user_id)
    assert user is not None
    class_name = user.school_class.name if user.school_class else ""
    await server.log(Event.REGISTERED, username=user.username, ip=client.ip, detail=class_name)
    await _complete_login(server, client, user, envelope.id)


# ÖZELLİK: Cevap kaydetme — save_answer mesajını işler ve save_ok döner.
async def handle_save_answer(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    request = parse_payload(envelope)
    assert isinstance(request, SaveAnswerRequest) and client.student is not None
    try:
        result = await asyncio.to_thread(
            exam_session.save_answer, client.student.user_id, request, client.ip, server.clock()
        )
    except ExamSessionError as exc:
        await _reject(server, client, envelope, request.exam_id, exc)
        return
    reply = SaveOk(question_id=result.question_id, saved_at=result.saved_at)
    await client.send(encode(MsgType.SAVE_OK, reply, envelope.id))
    server.notify("on_answer_saved", client.student, request.exam_id, result.answered_count)


async def handle_submit(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    request = parse_payload(envelope)
    assert isinstance(request, SubmitRequest) and client.student is not None
    try:
        result = await asyncio.to_thread(
            exam_session.submit, client.student.user_id, request.exam_id, client.ip, server.clock()
        )
    except ExamSessionError as exc:
        await _reject(server, client, envelope, request.exam_id, exc)
        return
    await server.log(
        Event.SUBMITTED, username=client.student.username, exam_id=request.exam_id, ip=client.ip
    )
    await client.send(encode(MsgType.SUBMIT_OK, SubmitOk(submitted_at=result.submitted_at), envelope.id))
    server.notify("on_submitted", client.student.username, request.exam_id, False)
    server.grade_in_background([result.submission_id])


# ÖZELLİK: Odak kaybı ve kiosk — Öğrenci pencereden çıktığında olayı loglar, eğitmene haber verir.
async def handle_focus_lost(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    """Öğrenci sınav penceresinden çıktı. Sadece loglanır, cevap gönderilmez."""
    request = parse_payload(envelope)
    assert isinstance(request, FocusLostRequest) and client.student is not None
    await server.log(
        Event.FOCUS_LOST, username=client.student.username, exam_id=request.exam_id,
        ip=client.ip, detail=f"İstemci saati: {request.at.isoformat()}",
    )
    server.notify("on_focus_lost", client.student, request.exam_id)


async def handle_run_code(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    """Derle ve Test Et. Kontroller burada, asıl iş arka planda; bağlantı döngüsü beklemez (K9)."""
    request = parse_payload(envelope)
    assert isinstance(request, RunCodeRequest) and client.student is not None
    student_id = client.student.user_id
    await asyncio.to_thread(
        exam_session.check_can_run_code, student_id, request.exam_id, request.question_id, server.clock()
    )
    slot = server.take_code_slot(student_id, "run", config.RUN_COOLDOWN_SEC)

    def job() -> RunResult:
        return code_eval.run_for_student(code_eval.load_spec(request.question_id), request.code)

    server._spawn(_run_code_job(client, envelope.id, slot, code_eval.run_executor, job, MsgType.RUN_RESULT))


async def handle_measure_code(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    """Karmaşıklığı Ölç. Ölçümler tek tek yapıldığı için sıra beklenebilir."""
    request = parse_payload(envelope)
    assert isinstance(request, MeasureCodeRequest) and client.student is not None
    if not config.STUDENT_MEASURE_ENABLED:
        await client.send_error(
            ErrorCode.MEASURE_DISABLED,
            "Karmaşıklık ölçümü şu an kapalı; kodun gönderildikten sonra yine değerlendirilecek.",
            envelope.id,
        )
        return
    student_id = client.student.user_id

    def check() -> None:
        exam_session.check_can_run_code(student_id, request.exam_id, request.question_id, server.clock())

    await asyncio.to_thread(check)
    slot = server.take_code_slot(student_id, "measure", config.MEASURE_COOLDOWN_SEC)

    def job() -> MeasureResult:
        check()  # sıra beklerken sınav bitmiş veya gönderilmiş olabilir; boşuna ölçme
        return code_eval.measure_for_student(code_eval.load_spec(request.question_id), request.code)

    server._spawn(
        _run_code_job(client, envelope.id, slot, code_eval.measure_executor, job, MsgType.MEASURE_RESULT)
    )


async def _run_code_job(
    client: ClientState, msg_id: str | None, slot: CodeSlot, executor: ThreadPoolExecutor,
    job: Callable[[], RunResult | MeasureResult], reply_type: str,
) -> None:
    """İşi executor'da çalıştırır, sonucu (veya hatayı) isteğin id'siyle gönderir."""
    try:
        if code_eval.is_stopped():
            return
        try:
            result = await asyncio.get_running_loop().run_in_executor(executor, job)
        finally:
            slot.busy = False
        await client.send(encode(reply_type, result, msg_id))
    except EvaluationCancelled:
        pass  # sunucu kapanıyor
    except ExamSessionError as exc:
        await client.send_error(exc.code, exc.message, msg_id)
    except CompilerMissingError:
        await client.send_error(
            ErrorCode.COMPILER_MISSING, "Sunucuda C derleyicisi bulunamadı, eğitmene haber verin.", msg_id
        )
    except Exception:
        logger.exception("Kod değerlendirilirken beklenmeyen hata")
        await client.send_error(ErrorCode.INTERNAL, "Sunucuda beklenmeyen bir hata oluştu.", msg_id)


async def _reject(
    server: WsServer, client: ClientState, envelope: Envelope, exam_id: int, exc: ExamSessionError
) -> None:
    """İsteği reddeder. Süre dolduktan sonra gelen istekler 'rejected_late' olarak loglanır."""
    if exc.code == ErrorCode.TIME_UP:
        assert client.student is not None
        await server.log(
            Event.REJECTED_LATE, username=client.student.username, exam_id=exam_id,
            ip=client.ip, detail=envelope.type,
        )
    await client.send_error(exc.code, exc.message, envelope.id)


# ÖZELLİK: Şifre değiştirme — change_password mesajını işler; sınav sırasında reddeder.
async def handle_change_password(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    """Öğrenci kendi şifresini değiştirir. Aktif (gönderilmemiş) sınavı varken yapılamaz."""
    request = parse_payload(envelope)
    assert isinstance(request, ChangePasswordRequest) and client.student is not None
    user_id = client.student.user_id
    exam_id = await asyncio.to_thread(exam_session.find_active_exam_for_student, user_id, server.clock())
    if exam_id is not None:
        await client.send_error(
            ErrorCode.PASSWORD_REJECTED, "Sınav sırasında şifre değiştirilemez.", envelope.id
        )
        return
    try:
        # bcrypt yavaştır; ayrı thread'de çalıştır ki diğer öğrenciler beklemesin.
        await asyncio.to_thread(change_password, user_id, request.old_password, request.new_password)
    except PasswordChangeError as exc:
        await client.send_error(ErrorCode.PASSWORD_REJECTED, exc.message, envelope.id)
        return
    await client.send(encode(MsgType.CHANGE_PASSWORD_OK, ChangePasswordOk(), envelope.id))


async def handle_ping(server: WsServer, client: ClientState, envelope: Envelope) -> None:
    await client.send(encode(MsgType.PONG, Pong(server_now=server.clock()), envelope.id))


# Mesaj tipi -> handler. Yeni mesaj tipleri buraya eklenir.
# ÖZELLİK: Mesaj yönlendirme (HANDLERS) — Mesaj tipi → işleyici fonksiyon tablosu.
HANDLERS: dict[str, Handler] = {
    MsgType.LOGIN: handle_login,
    MsgType.SAVE_ANSWER: handle_save_answer,
    MsgType.SUBMIT: handle_submit,
    MsgType.FOCUS_LOST: handle_focus_lost,
    MsgType.PING: handle_ping,
    MsgType.RUN_CODE: handle_run_code,
    MsgType.MEASURE_CODE: handle_measure_code,
    MsgType.CHANGE_PASSWORD: handle_change_password,
    MsgType.REGISTER: handle_register,
}

# Giriş yapmadan gönderilebilen mesaj tipleri.
PUBLIC_TYPES: set[str] = {MsgType.LOGIN, MsgType.PING, MsgType.REGISTER}
