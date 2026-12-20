"""Sınav ekranı: sorular, cevaplar, geri sayım. (Sahibi: C)

Bu ekran ağdan habersizdir. Sunucuya bir şey yollamak istediğinde sinyal yayar:
    save_requested(SaveAnswerRequest)   -> cevabı kaydet
    submit_requested(int)               -> sınavı bitir (exam_id)
    focus_lost(int)                     -> öğrenci pencereden çıktı (exam_id)
    run_requested(int, int, str)        -> kodu derle ve test et (exam_id, soru id, kod)
    measure_requested(int, int, str)    -> kodun karmaşıklığını ölç
    expired_offline()                   -> süre doldu ama sunucuya ulaşılamıyor (kiosk kilidi kalkmalı)
student_app/main.py bu sinyalleri gerçek sunucuya (veya --demo'da sahte sunucuya) bağlar.

Yerel yedek: her cevap değişikliğinde cevaplar bilgisayara da yazılır (local_backup.py).
Uygulama çöküp tekrar açılınca, sunucudan gelen exam_start ile yedek birleştirilir.
Sınav gönderilince (finish) yedek silinir.

Otomatik kayıt: ilk değişiklikten sonra en fazla 2 sn beklenir. Son saniyelerde
cevap hemen gönderilir. Son sürümün onayı alınana kadar teslim bekletilir.
Soru değiştirince ve "Sınavı Bitir"e basınca beklemeden gönderilir.
"""

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shared import config
from shared.protocol import (
    ErrorCode,
    ExamStart,
    MeasureResult,
    MsgType,
    RunResult,
    SaveAnswerRequest,
    SaveOk,
    UserInfo,
)
from student_app.exam_state import ExamState
from student_app.local_backup import LocalBackup
from student_app.net.client import ConnectionState
from student_app.net.server_clock import ServerClock
from student_app.ui.exam_widgets import QuestionGrid, QuestionPage, TopBar, set_level
from student_app.ui.run_panel import MEASURE_TIMEOUT_TEXT, RUN_TIMEOUT_TEXT

COUNTDOWN_TICK_MS = 250
BANNER_MS = 8000
WARNING_THRESHOLDS_SEC = (300, 60)  # 5. ve 1. dakika uyarıları
# Süre dolduktan sonra sunucunun exam_end yollaması için beklenen süre. Bu süre geçtiği hâlde
# bağlantı yoksa sunucu çökmüş sayılır ve öğrenci kilitli ekranda bırakılmaz.
OFFLINE_EXPIRY_GRACE_SEC = 15
OFFLINE_TEXT = "Bağlantı koptu, cevapların bilgisayarında saklanıyor…"

logger = logging.getLogger(__name__)


class ExamView(QWidget):
    save_requested = Signal(object)  # SaveAnswerRequest
    submit_requested = Signal(int)
    focus_lost = Signal(int)
    run_requested = Signal(int, int, str)
    measure_requested = Signal(int, int, str)
    expired_offline = Signal()
    zoom_in_requested = Signal()
    zoom_out_requested = Signal()

    def __init__(self, clock: ServerClock, backup_dir: Path | None = None,
                 parent: QWidget | None = None) -> None:
        """backup_dir None ise yerel yedek tutulmaz (--demo)."""
        super().__init__(parent)
        self.clock = clock
        self._backup_dir = backup_dir
        self._backup: LocalBackup | None = None
        self._identity: str | None = None
        self._backup_error_shown = False
        self._expired_offline = False   # süre sunucusuz doldu: yedek silinmez, kayıt gönderilmez
        self.state = ExamState()
        self._pages: list[QuestionPage] = []
        self._current = 0
        self._ends_at: datetime | None = None
        self._online = False
        self._locked = False         # süre doldu / gönderiliyor: cevaplar değiştirilemez
        self._submitting = False
        self._submit_sent = False
        self._awaiting_start = False
        self._allow_expiry_fallback = False
        self._backup_current = False
        self._save_failed = False
        self._measure_disabled = False  # sunucu MEASURE_DISABLED dedi: Karmaşıklığı Ölç gizli
        self._warned: set[int] = set()

        self._build_ui()

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(config.SAVE_DEBOUNCE_SEC * 1000)
        self._save_timer.timeout.connect(self.flush_saves)

        self._countdown_timer = QTimer(self)
        self._countdown_timer.setInterval(COUNTDOWN_TICK_MS)
        self._countdown_timer.timeout.connect(self._on_countdown_tick)

        self._banner_timer = QTimer(self)
        self._banner_timer.setSingleShot(True)
        self._banner_timer.timeout.connect(self.banner.hide)

        QApplication.instance().applicationStateChanged.connect(self._on_app_state_changed)

    # ------------------------------------------------------------------
    # Arayüzün kurulması
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.top_bar = TopBar()
        self.top_bar.zoom_in_clicked.connect(self.zoom_in_requested)
        self.top_bar.zoom_out_clicked.connect(self.zoom_out_requested)

        self.banner = QLabel()
        self.banner.setObjectName("banner")
        self.banner.setWordWrap(True)
        self.banner.hide()

        # Bağlantı yokken sürekli görünen sarı şerit (zamanlı banner'dan ayrı).
        self.offline_banner = QLabel(OFFLINE_TEXT)
        self.offline_banner.setObjectName("banner")
        self.offline_banner.setProperty("level", "warning")
        self.offline_banner.setWordWrap(True)
        self.offline_banner.hide()

        self.grid = QuestionGrid()
        self.grid.setFixedWidth(200)
        self.grid.question_clicked.connect(self.go_to)

        self.question_stack = QStackedWidget()

        self.prev_button = QPushButton("◀ Önceki")
        self.prev_button.setObjectName("secondary")
        self.prev_button.clicked.connect(self._go_previous)
        self.mark_button = QPushButton("⚑ İşaretle")
        self.mark_button.setObjectName("secondary")
        self.mark_button.setToolTip("Bu soruya sonra bakmak için işaretle")
        self.mark_button.clicked.connect(self._toggle_mark)
        self.next_button = QPushButton("Sonraki ▶")
        self.next_button.setObjectName("secondary")
        self.next_button.clicked.connect(self._go_next)
        self.finish_button = QPushButton("Sınavı Bitir")
        self.finish_button.setObjectName("danger")
        self.finish_button.clicked.connect(self._on_finish_clicked)

        nav = QHBoxLayout()
        nav.addWidget(self.prev_button)
        nav.addWidget(self.mark_button)
        nav.addWidget(self.next_button)
        nav.addStretch()
        nav.addWidget(self.finish_button)

        center = QVBoxLayout()
        center.setContentsMargins(16, 16, 16, 16)
        center.addWidget(self.question_stack, stretch=1)
        center.addLayout(nav)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        side = QFrame()
        side.setObjectName("card")
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(self.grid)
        body.addWidget(side)
        body.addLayout(center, stretch=1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.top_bar)
        layout.addWidget(self.offline_banner)
        layout.addWidget(self.banner)
        layout.addLayout(body, stretch=1)

    # ------------------------------------------------------------------
    # Dışarıdan çağrılanlar (main.py)
    # ------------------------------------------------------------------

    @property
    def exam_id(self) -> int | None:
        return self.state.exam_id

    @property
    def is_active(self) -> bool:
        """Sınav sürüyor mu (yüklü ve bitmemiş)?"""
        return self.state.exam is not None and self._countdown_timer.isActive()

    @property
    def backup_path(self) -> Path | None:
        return self._backup.path if self._backup else None

    def load_exam(self, start: ExamStart, user: UserInfo | None, identity: str | None = None) -> None:
        """exam_start geldi. Aynı sınav tekrar geldiyse ekran yeniden kurulmaz, sadece cevaplar yenilenir."""
        if (identity == self._identity and self.exam_id == start.exam.id
                and self.is_active and not self._awaiting_start):
            return  # aynı oturum için tekrar gelen dağıtım bekleyen kayıtları sıfırlamasın
        if identity != self._identity:
            self.reset()
        self._identity = identity
        same_exam = self.state.load(start)
        self.top_bar.show_exam(start.exam.title, user)
        if not same_exam:
            self._build_pages()
            self._current = 0
            self._open_backup(start.exam.id, user)
        self._expired_offline = False
        self._awaiting_start = False
        self._save_failed = False
        self._show_saved_answers()
        self._save_backup()
        self._locked = False
        self._submitting = False
        self._submit_sent = False
        self.finish_button.setEnabled(True)
        self._set_locked_editors(False)
        self._set_end_time(start.ends_at)
        self._countdown_timer.start()
        self.go_to(min(self._current, len(self._pages) - 1))
        self.flush_saves()  # yerelde kaydedilmemiş cevap varsa hemen gönder

    def update_end_time(self, ends_at: datetime) -> None:
        """Eğitmen süre ekledi (exam_update)."""
        self._set_end_time(ends_at)
        if self._locked and self.clock.seconds_until(ends_at) > 0 and not self._submitting:
            self._locked = False
            self._set_locked_editors(False)
        self.show_banner("Eğitmen sınav süresini güncelledi.", "info")

    def set_connection_state(self, state: str) -> None:
        self._online = state == ConnectionState.CONNECTED
        for page in self._pages:
            if page.run_panel is not None:
                page.run_panel.set_online(self._online)
        self.offline_banner.setVisible(not self._online)
        if state == ConnectionState.CONNECTED:
            set_level(self.top_bar.connection_label, "● Bağlı", "ok")
        elif state == ConnectionState.RECONNECTING:
            self.state.forget_sent()  # onayı gelmeyen kayıtlar tekrar gönderilecek
            set_level(self.top_bar.connection_label, "● Bağlantı koptu, yeniden bağlanıyor…", "warning")
        else:
            self.state.forget_sent()
            set_level(self.top_bar.connection_label, "● Bağlantı yok", "danger")
        if not self._online:
            self._submitting = self._submit_sent = False
        if self._online and not self._awaiting_start and self.is_active:
            self.flush_saves()
        self._refresh_save_status()

    def on_save_ok(self, reply: SaveOk) -> None:
        if not self.is_active or self._awaiting_start:
            return
        self.state.mark_saved(reply.question_id)
        self._refresh_save_status()
        self.flush_saves()
        self._submit_if_saved()

    def on_request_failed(self, request_type: str, message: str) -> None:
        """Sunucu bir isteği reddetti (sınavı bitiren hatalar dışında)."""
        self.state.forget_sent()  # tek bekleyen kayıt reddedildi; tekrar denenebilir
        if request_type == MsgType.SAVE_ANSWER:
            self._save_failed = True
        if self._submitting or request_type == "submit":
            self._submitting = self._submit_sent = False
            if self._ends_at is not None and self.clock.seconds_until(self._ends_at) > 0:
                self._locked = False
                self._set_locked_editors(False)
                self.finish_button.setEnabled(True)
        self.show_banner(f"İşlem tamamlanamadı: {message}", "danger")
        self._refresh_save_status()

    def stop(self) -> None:
        """Sınav bitti (gönderildi / süre doldu): zamanlayıcıları durdur."""
        self._save_timer.stop()
        self._countdown_timer.stop()
        self._locked = True
        self._set_locked_editors(True)

    def finish(self, confirmed: bool = True) -> None:
        """Sınav sunucuda gönderildi: durdur ve yerel yedeği sil.

        Süre sunucuya ulaşılamadan dolduysa yedek SİLİNMEZ: içinde sunucuya gitmemiş cevap olabilir.
        """
        if self.state.dirty and not self._backup_current:
            self._save_backup()
        self.stop()
        if confirmed and self._backup is not None and not self._expired_offline and not self.state.dirty:
            self._backup.delete()

    def reset(self) -> None:
        """Başka öğrenci giriş yaptı: önceki öğrencinin cevapları asla taşınmasın (yedeği silinmez)."""
        self.stop()
        self.state = ExamState()
        self._backup = None
        self._backup_current = False
        self._expired_offline = False
        self._build_pages()

    def show_banner(self, text: str, level: str = "info") -> None:
        set_level(self.banner, text, level)
        self.banner.show()
        self._banner_timer.start(BANNER_MS)

    # ------------------------------------------------------------------
    # Sorular ve gezinme
    # ------------------------------------------------------------------

    def _build_pages(self) -> None:
        for page in self._pages:
            self.question_stack.removeWidget(page)
            page.deleteLater()
        questions = self.state.questions
        self._pages = []
        for number, question in enumerate(questions, start=1):
            page = QuestionPage(question, number, len(questions))
            page.answer_changed.connect(self._on_answer_changed)
            if page.run_panel is not None:
                page.run_panel.set_online(self._online)
                if self._measure_disabled:
                    page.run_panel.disable_measure()
                page.run_requested.connect(self._on_run_requested)
                page.measure_requested.connect(self._on_measure_requested)
            self.question_stack.addWidget(page)
            self._pages.append(page)
        self.grid.build(len(questions))

    def _show_saved_answers(self) -> None:
        """ExamState'teki cevapları ekrandaki alanlara yazar (yeniden bağlanınca da)."""
        for page in self._pages:
            page.editor.set_value(self.state.answer_for(page.question.id))
        self._refresh_grid()
        self._refresh_save_status()

    def _go_previous(self) -> None:
        self.go_to(self._current - 1)

    def _go_next(self) -> None:
        self.go_to(self._current + 1)

    def go_to(self, index: int) -> None:
        if not self._pages or not 0 <= index < len(self._pages):
            return
        if index != self._current:
            self.flush_saves()
        self._current = index
        self.question_stack.setCurrentIndex(index)
        self.prev_button.setEnabled(index > 0)
        self.next_button.setEnabled(index < len(self._pages) - 1)
        self._refresh_mark_button()
        self._refresh_grid()

    def _toggle_mark(self) -> None:
        if not self._pages:
            return
        self.state.toggle_mark(self._pages[self._current].question.id)
        self._save_backup()
        self._refresh_mark_button()
        self._refresh_grid()

    def _refresh_mark_button(self) -> None:
        page = self._pages[self._current]
        marked = page.question.id in self.state.marked
        self.mark_button.setText("⚑ İşareti kaldır" if marked else "⚑ İşaretle")
        page.set_marked(marked, self._current + 1, len(self._pages))

    def _refresh_grid(self) -> None:
        for index, page in enumerate(self._pages):
            qid = page.question.id
            self.grid.set_status(
                index, self.state.is_answered(qid), qid in self.state.marked, index == self._current
            )

    # ------------------------------------------------------------------
    # Cevap kaydetme
    # ------------------------------------------------------------------

    def _on_answer_changed(self, question_id: int) -> None:
        if self._locked:
            return
        page = self._page_for(question_id)
        if page is None:
            return
        self.state.set_answer(question_id, page.editor.value(), self.clock.now())
        self._save_backup()
        self._refresh_grid()
        self._refresh_save_status()
        if self._ends_at and self.clock.seconds_until(self._ends_at) <= 5:
            self.flush_saves()
        elif not self._save_timer.isActive():
            self._save_timer.start()

    # ------------------------------------------------------------------
    # Kod çalıştırma (Derle ve Test Et / Karmaşıklığı Ölç)
    # ------------------------------------------------------------------

    def _on_run_requested(self, question_id: int, code: str) -> None:
        if self.state.exam is not None:
            self.run_requested.emit(self.state.exam.id, question_id, code)

    def _on_measure_requested(self, question_id: int, code: str) -> None:
        if self.state.exam is not None:
            self.measure_requested.emit(self.state.exam.id, question_id, code)

    def on_run_result(self, result: RunResult) -> None:
        panel = self._panel_for(result.question_id)
        if panel is not None:
            panel.show_run_result(result)

    def on_measure_result(self, result: MeasureResult) -> None:
        panel = self._panel_for(result.question_id)
        if panel is not None:
            panel.show_measure_result(result)

    def on_code_timeout(self, request_type: str, question_id: int) -> None:
        panel = self._panel_for(question_id)
        if panel is None:
            return
        if request_type == MsgType.RUN_CODE:
            panel.show_run_message(RUN_TIMEOUT_TEXT, "warning")
        else:
            panel.show_measure_message(MEASURE_TIMEOUT_TEXT, "warning")

    def on_code_error(self, request_type: str, question_id: int, code: str, message: str) -> None:
        """run_code / measure_code hatası: mesaj sadece o sorunun panelinde gösterilir."""
        panel = self._panel_for(question_id)
        if panel is not None:
            if request_type == MsgType.MEASURE_CODE:
                panel.show_measure_message(message, "danger")
            else:
                panel.show_run_message(message, "danger")
        if code == ErrorCode.MEASURE_DISABLED:
            self._measure_disabled = True
            for page in self._pages:
                if page.run_panel is not None:
                    page.run_panel.disable_measure()

    def _panel_for(self, question_id: int):  # noqa: ANN202 — RunPanel | None
        page = self._page_for(question_id)
        return page.run_panel if page is not None else None

    def _page_for(self, question_id: int) -> QuestionPage | None:
        return next((p for p in self._pages if p.question.id == question_id), None)

    # ÖZELLİK: Cevap kaydetme — Bekleyen (debounce) cevap kayıtlarını hemen sunucuya yollar.
    def flush_saves(self) -> None:
        """Kaydedilmemiş cevapları hemen gönderir (bağlıysak)."""
        self._save_timer.stop()
        if not self._online or self.state.exam is None or self._expired_offline or self._awaiting_start:
            return
        for qid in self.state.take_unsent(single=True):
            self._save_failed = False
            self._save_backup()  # geç onaylanabilecek eski sürümü de yedeğe yaz
            answer = self.state.answer_for(qid)
            assert answer is not None
            self.save_requested.emit(SaveAnswerRequest(
                exam_id=self.state.exam.id, question_id=qid,
                selected_option_id=answer.selected_option_id,
                text_answer=answer.text_answer, code=answer.code,
            ))
        self._refresh_save_status()

    # ------------------------------------------------------------------
    # Yerel yedek
    # ------------------------------------------------------------------

    def _open_backup(self, exam_id: int, user: UserInfo | None) -> None:
        """Yeni sınav yüklendi: bu öğrencinin yedeğini aç ve varsa sunucudaki cevaplarla birleştir."""
        self._backup = None
        if self._backup_dir is None or user is None:
            return
        self._backup = LocalBackup(self._backup_dir, user.username, exam_id, self._identity)
        data = self._backup.load()
        if data is not None and self.state.merge_backup(data) > 0:
            self.show_banner("Kaldığın yerden devam ediyorsun: bilgisayardaki yedekten cevapların geri yüklendi.")
        elif self._identity and LocalBackup(self._backup_dir, user.username, exam_id).path.exists():
            self.show_banner("Eski yedeğin sınav kimliği doğrulanamadı. Yedek korundu; eğitmenine haber ver.", "warning")

    def _save_backup(self) -> None:
        self._backup_current = False
        if self._backup is None or self._expired_offline:
            return
        try:
            self._backup.save(self.state.answers, self.state.marked, self.state.sent_answers)
            self._backup_current = True
            self._backup_error_shown = False
        except OSError:
            logger.warning("Yerel yedek yazılamadı: %s", self._backup.path, exc_info=True)
            if not self._backup_error_shown:
                self._backup_error_shown = True
                self.show_banner("Uyarı: cevaplar bu bilgisayara yedeklenemedi. Sınav devam ediyor.", "warning")

    def backup_message(self) -> str:
        if self._backup_current and self.backup_path is not None:
            return f"Yedek dosyası: {self.backup_path}"
        return "Son cevapların yerel yedeği doğrulanamadı. Pencereyi kapatmadan eğitmenine haber ver."

    def _refresh_save_status(self) -> None:
        label = self.top_bar.save_label
        offline_text = OFFLINE_TEXT if self._backup_current else "Bağlantı koptu. Yerel yedek güncel olmayabilir."
        self.offline_banner.setText(offline_text)
        if self.state.dirty and not self._backup_current and self._backup is not None:
            set_level(label, "Yerel yedek güncel değil — eğitmenine haber ver", "danger")
        elif self.state.dirty and not self._online:
            text = "Kaydedilemedi — cevapların bu bilgisayarda duruyor" if self._backup_current else "Kaydedilemedi — yerel yedek yok"
            set_level(label, text, "warning")
        elif self.state.dirty and self._save_failed:
            set_level(label, "Kayıt başarısız — tekrar dene", "warning")
        elif self.state.dirty:
            set_level(label, "Kaydediliyor…", "busy")
        elif self.state.answers:
            set_level(label, "Kaydedildi ✓", "ok")
        else:
            set_level(label, "", "busy")

    def _set_locked_editors(self, locked: bool) -> None:
        for page in self._pages:
            page.editor.set_locked(locked)

    # ------------------------------------------------------------------
    # Süre
    # ------------------------------------------------------------------

    def _set_end_time(self, ends_at: datetime) -> None:
        self._ends_at = ends_at
        remaining = self.clock.seconds_until(ends_at)
        # Zaten geçilmiş eşikler için uyarı verme; süre uzatılınca uyarılar yeniden kurulur.
        self._warned = {t for t in WARNING_THRESHOLDS_SEC if remaining <= t}
        self._on_countdown_tick()

    def _on_countdown_tick(self) -> None:
        if self._ends_at is None:
            return
        remaining = self.clock.seconds_until(self._ends_at)
        self.top_bar.show_remaining(remaining)
        for threshold in WARNING_THRESHOLDS_SEC:
            if remaining <= threshold and threshold not in self._warned:
                self._warned.add(threshold)
                self._warn(threshold)
        if remaining <= 0 and not self._locked:
            self._on_time_up()
        if remaining <= -OFFLINE_EXPIRY_GRACE_SEC and (not self._online or self._awaiting_start or self._allow_expiry_fallback):
            self._expire_offline()

    def _expire_offline(self) -> None:
        """Süre doldu, payı da geçti ama sunucu yok (çöktü/kapandı). Öğrenci kilitli kalmasın."""
        if self.state.dirty and not self._backup_current:
            self._save_backup()
            self._refresh_save_status()
        self.stop()
        self._expired_offline = True
        self.expired_offline.emit()

    def _warn(self, threshold: int) -> None:
        minutes = threshold // 60
        level = "danger" if threshold <= 60 else "warning"
        self.show_banner(f"Dikkat: sınavın bitmesine {minutes} dakika kaldı!", level)
        QApplication.beep()

    def _on_time_up(self) -> None:
        """Süre bizim saatimize göre doldu. Sunucu otomatik gönderip exam_end yollayacak."""
        self.flush_saves()
        self._locked = True
        self._set_locked_editors(True)
        self.finish_button.setEnabled(False)
        self.show_banner("Süre doldu. Cevapların gönderiliyor…", "danger")

    # ------------------------------------------------------------------
    # Sınavı bitirme
    # ------------------------------------------------------------------

    def _on_finish_clicked(self) -> None:
        if self.state.exam is None or self._submitting or self._awaiting_start or self._locked:
            return
        if not self._online:
            QMessageBox.warning(
                self, "Bağlantı yok",
                "Sunucuya bağlı değilsin. Bağlantı geri gelince tekrar dene.\n"
                + self.backup_message(),
            )
            return
        if not self._confirm_finish():
            return
        if not self.is_active or self._locked or not self._online:
            return
        self._submitting = True
        self._submit_sent = False
        self._locked = True
        self._set_locked_editors(True)
        self.finish_button.setEnabled(False)
        self.show_banner("Sınavın gönderiliyor…", "info")
        self.flush_saves()
        self._submit_if_saved()

    def _submit_if_saved(self) -> None:
        if (self._submitting and not self._submit_sent and not self.state.dirty
                and self._online and not self._awaiting_start and self.state.exam is not None):
            self._submit_sent = True
            self.submit_requested.emit(self.state.exam.id)

    def _confirm_finish(self) -> bool:
        lines = ["Sınavı bitirmek istediğine emin misin? Gönderdikten sonra değişiklik yapamazsın."]
        unanswered = self.state.unanswered_numbers()
        marked = self.state.marked_numbers()
        if unanswered:
            lines.append(f"\nCevaplanmamış sorular ({len(unanswered)}): {_join(unanswered)}")
        if marked:
            lines.append(f"\nSonra bakacağım diye işaretlediğin sorular: {_join(marked)}")
        box = QMessageBox(QMessageBox.Icon.Question, "Sınavı bitir", "\n".join(lines), parent=self)
        send = box.addButton("Gönder", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Vazgeç", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)  # yanlışlıkla Enter'a basınca gönderilmesin
        box.exec()
        return box.clickedButton() is send

    # ------------------------------------------------------------------
    # Pencereden çıkma
    # ------------------------------------------------------------------

    def _on_app_state_changed(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive and self.is_active and self.isVisible():
            assert self.state.exam is not None
            self.focus_lost.emit(self.state.exam.id)
            self.show_banner("Pencereden çıkış kaydedildi.", "warning")


def _join(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)
