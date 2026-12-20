"""Kod sorusu yazarken "Referans çözümle dene" penceresi (FİNAL). (Sahipleri: B ve D)

Eğitmen kendi C çözümünü yapıştırır; testler ve karmaşıklık ölçümü arka planda çalışır (arayüz donmaz),
sonuç öğrenci detayındaki rapor kartının aynısıyla gösterilir. Böylece soru sınavda kullanılmadan önce
testlerin ve boyutların doğru seçildiği görülür. Hiçbir şey kaydedilmez.
"""

import logging

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from evaluator.compiler import CompilerMissingError
from evaluator.runner import EvaluationCancelled
from instructor_app.ui.code_report import CodeReportWidget
from instructor_app.ui.widgets import make_button, make_error_box, set_monospace, show_errors
from server.services import code_eval, results
from server.services.question_bank import CodeDraft

logger = logging.getLogger(__name__)

BUSY_TEXT = "Derleniyor, test ediliyor ve ölçülüyor… (30 saniye kadar sürebilir)"
OK_TEXT = "✓ Testler geçti, ölçülen karmaşıklık beklenenle aynı. Soru kullanıma hazır."


class _Signals(QObject):
    """QRunnable sinyal yayamaz; bu yüzden sinyaller ayrı bir QObject'te durur."""

    finished = Signal(object)   # CodeEvaluation
    failed = Signal(str)        # Türkçe hata mesajı


class ReferenceTask(QRunnable):
    """evaluate_reference'ı QThreadPool'da çalıştırır."""

    def __init__(self, draft: CodeDraft, code: str) -> None:
        super().__init__()
        self.signals = _Signals()
        self._draft = draft
        self._code = code

    def run(self) -> None:
        try:
            self.signals.finished.emit(code_eval.evaluate_reference(self._draft, self._code))
        except code_eval.CodeEvalError as error:
            self.signals.failed.emit(error.message)
        except CompilerMissingError as error:
            self.signals.failed.emit(str(error))
        except EvaluationCancelled:
            self.signals.failed.emit("Sunucu kapandığı için deneme yarıda kaldı.")
        except Exception:  # noqa: BLE001 — arayüze ham hata gösterilmez, loga yazılır
            logger.exception("Referans çözüm denenemedi")
            self.signals.failed.emit("Beklenmeyen bir hata oluştu. Ayrıntı logs/instructor.log dosyasında.")


class ReferenceDialog(QDialog):
    def __init__(self, draft: CodeDraft, code: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Referans çözümle dene")
        self.resize(760, 680)
        self._draft = draft
        self._task: ReferenceTask | None = None
        self.report_widget: CodeReportWidget | None = None

        self.code_edit = QPlainTextEdit(code)
        self.code_edit.setPlaceholderText("Doğru olduğunu bildiğiniz C çözümünü buraya yapıştırın.")
        set_monospace(self.code_edit, True)

        self.run_button = make_button("Dene")
        self.run_button.clicked.connect(self.start)
        close_button = make_button("Kapat", "secondary")
        close_button.clicked.connect(self.reject)
        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        buttons = QHBoxLayout()
        buttons.addWidget(self.run_button)
        buttons.addWidget(self.status_label, stretch=1)
        buttons.addWidget(close_button)

        self.warning_box = make_error_box()
        self.report_area = QScrollArea()
        self.report_area.setWidgetResizable(True)
        self.report_area.hide()

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Referans çözüm (kaydedilmez, öğrenciye gösterilmez):"))
        layout.addWidget(self.code_edit, stretch=1)
        layout.addLayout(buttons)
        layout.addWidget(self.warning_box)
        layout.addWidget(self.report_area, stretch=2)

    def code(self) -> str:
        return self.code_edit.toPlainText()

    def start(self) -> None:
        self.run_button.setEnabled(False)
        self.status_label.setText(BUSY_TEXT)
        show_errors(self.warning_box, [])
        self.report_area.hide()
        self._task = ReferenceTask(self._draft, self.code())
        self._task.signals.finished.connect(self._on_finished)
        self._task.signals.failed.connect(self._on_failed)
        QThreadPool.globalInstance().start(self._task)

    def _on_finished(self, evaluation: code_eval.CodeEvaluation) -> None:
        warnings = code_eval.reference_warnings(self._draft, evaluation)
        self.run_button.setEnabled(True)
        self.status_label.setText("" if warnings else OK_TEXT)
        show_errors(self.warning_box, warnings)
        self.report_widget = CodeReportWidget(results.reference_report(self._draft, evaluation), None)
        self.report_area.setWidget(self.report_widget)
        self.report_area.show()

    def _on_failed(self, message: str) -> None:
        self.run_button.setEnabled(True)
        self.status_label.setText("")
        show_errors(self.warning_box, message.split("\n"))
