"""Sonuçlar sekmesi duman testi (ekransız): tablo dolar, detayda elle puan verilir."""

import pytest

from tests.qt_utils import qapp  # QT_QPA_PLATFORM=offscreen ayarı için önce bu import edilmeli

from instructor_app.ui.result_detail import StudentResultDialog  # noqa: E402
from instructor_app.ui import results as results_module  # noqa: E402
from instructor_app.ui.results import ResultsPage  # noqa: E402
from server.services import grading, results  # noqa: E402
from tests.result_helpers import create_small_exam, take_exam  # noqa: E402


@pytest.fixture
def graded_exam(seeded_db) -> int:
    exam = create_small_exam()
    grading.grade_submission(take_exam(exam, "260101001", option_id=exam.right_option, text="İstanbul"))
    grading.grade_submission(take_exam(exam, "260101002", option_id=exam.wrong_option, text="Ankara"))
    return exam.exam_id


def test_results_page_shows_exam(graded_exam: int) -> None:
    qapp()
    page = ResultsPage()
    page.reload_exams()
    assert page.current_exam_id() == graded_exam
    assert page.student_model.rowCount() == 15
    assert page.question_model.rowCount() == 2
    assert page.average_card.value_label.text() == "7,5"
    assert page.attendance_card.value_label.text() == "2 / 15"
    assert page.export_button.isEnabled()


def test_results_page_without_exams(seeded_db) -> None:
    qapp()
    page = ResultsPage()
    page.reload_exams()
    assert page.current_exam_id() is None
    assert not page.export_button.isEnabled()


def test_detail_dialog_manual_points(graded_exam: int) -> None:
    qapp()
    row = next(r for r in results.student_results(graded_exam) if r.student_no == "260101002")
    dialog = StudentResultDialog(row.submission_id)
    classic_card = dialog.cards[1]
    assert classic_card.detail.can_edit and not dialog.cards[0].detail.can_edit

    classic_card.points_spin.setValue(2.5)
    classic_card.save_points()

    assert dialog.changed
    assert "2,5" in dialog.info_label.text()
    assert classic_card.reset_button.isVisibleTo(dialog)
    assert results.student_detail(row.submission_id).score == 2.5


# ---------------------------------------------------------------------------
# Kod raporu ve Kod Analizi sekmesi (CodeResult satırları elle yazılır, gcc gerekmez)
# ---------------------------------------------------------------------------

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from instructor_app.ui.code_report import CodeReportWidget, score_breakdown  # noqa: E402
from server.services.grading import GradingError  # noqa: E402
from tests.code_report_helpers import CodeScenario, build_scenario  # noqa: E402
from tests.qt_utils import qt_wait_until  # noqa: E402


@pytest.fixture
def code(seeded_db) -> CodeScenario:
    return build_scenario()


def _report_widget(code: CodeScenario, username: str) -> tuple:
    dialog = StudentResultDialog(code.submissions[username])
    card = dialog.cards[0]
    return dialog, card, card.findChild(CodeReportWidget)


def _tab_rows(tab) -> dict[str, list[str]]:
    model = tab.student_model
    return {model.item(r, 0).text(): [model.item(r, c).text() for c in range(model.columnCount())]
            for r in range(model.rowCount())}


def test_code_report_card_is_drawn(code: CodeScenario) -> None:
    qapp()
    dialog, card, widget = _report_widget(code, "260101002")
    assert widget is not None
    assert widget.badge_texts == [
        "Derlendi ✓", "Testler 2/4",
        "Zaman: O(log n) — beklenen O(1) ~", "Bellek: O(n) — beklenen O(1) ~",
    ]
    assert widget.test_table.rowCount() == 4 and widget.measure_table.rowCount() == 2
    assert "Gizli" in [widget.test_table.item(r, 1).text() for r in range(4)]
    assert widget.formula_label.text() == (
        "Test: 2/4 × %70 × 20 = 7 · Karmaşıklık: 0,5 × 2/4 × %30 × 20 = 1,5 → 8,5")
    assert not widget.review_label.isVisibleTo(widget)
    assert card.detail.can_edit                      # elle puan satırı duruyor


def test_code_report_card_manual_points_still_work(code: CodeScenario) -> None:
    qapp()
    dialog, card, widget = _report_widget(code, "260101002")
    card.points_spin.setValue(12)
    card.save_points()
    assert dialog.changed and results.student_detail(code.submissions["260101002"]).score == 12
    assert "elle" in card.status_label.text()


def test_code_report_card_flags_review_and_cause(code: CodeScenario) -> None:
    qapp()
    dialog, _, widget = _report_widget(code, "260101003")   # dialog yaşamalı (yoksa widget silinir)
    assert widget.review_label.isVisibleTo(widget)
    assert "Karmaşıklık belirlenemedi, elle kontrol edin" in widget.review_label.text()
    assert "Zaman: Ölçüm yetersiz → 0,5, elle kontrol" in widget.formula_label.text()
    assert widget.badge_texts[2] == "Zaman: belirlenemedi — beklenen O(1) ~"


def test_code_report_card_when_no_test_passed(code: CodeScenario) -> None:
    qapp()
    dialog, _, widget = _report_widget(code, "260101004")
    assert widget.measure_table is None
    assert "Karmaşıklık: ölçülmedi = 0" in widget.formula_label.text()
    assert widget.badge_texts[:2] == ["Derlendi ✓", "Testler 0/4"]


def test_blank_code_answer_has_no_report_card(code: CodeScenario) -> None:
    qapp()
    dialog, card, widget = _report_widget(code, "260101005")
    assert widget is None                           # "(boş bırakıldı)" gösterilir
    assert card.detail.is_blank


def test_score_breakdown_text(code: CodeScenario) -> None:
    report = results.code_report(
        results.student_detail(code.submissions["260101003"]).answers[0].answer_id)
    text = score_breakdown(report)
    assert text.startswith("Test: 3/4 × %70 × 20 = 10,5 · Karmaşıklık: 0,75 × 3/4 × %30 × 20 = 3,38")


def test_code_analysis_tab(code: CodeScenario) -> None:
    qapp()
    page = ResultsPage()
    page.reload_exams()
    assert page.tabs.isTabEnabled(2)
    tab = page.code_tab
    assert tab.answered_card.value_label.text() == "4"
    assert tab.compiled_card.value_label.text() == "%100"
    assert tab.test_card.value_label.text() == "%56"
    assert tab.correct_card.value_label.text() == "1 / 4"
    assert tab.fit_card.value_label.text() == "%33 / %67"
    assert [bar.label for bar in tab.distribution_chart.bars] == ["O(1)", "O(log n)", "Belirlenemedi"]
    assert tab.distribution_chart.bars[0].text == "1 kişi"
    assert page.student_model.item(0, 7).text() in ("4/4", "—")   # "Kod testleri" sütunu var

    # Varsayılan boyut en büyüğü (160): sadece 1. öğrenci o boyuta ulaştı
    assert tab.current_size() == 160
    rows = _tab_rows(tab)
    assert len(rows) == 5
    assert rows["260101001"][6] == "8,0" and rows["260101002"][6] == "—"
    # Boyut değişince süre ve bellek sütunları yenilenir
    tab.size_combo.setCurrentIndex(tab.size_combo.findData(10))
    rows = _tab_rows(tab)
    assert (rows["260101001"][6], rows["260101001"][7]) == ("7,0", "710")
    assert (rows["260101002"][6], rows["260101002"][7]) == ("9,0", "800")
    assert "elle kontrol edin" in rows["260101003"][9]
    assert rows["260101005"][3] == "Boş"


def test_students_table_shows_code_test_column(code: CodeScenario) -> None:
    qapp()
    page = ResultsPage()
    page.reload_exams()
    texts = {page.student_model.item(r, 0).text(): page.student_model.item(r, 7).text()
             for r in range(page.student_model.rowCount())}
    assert texts["260101001"] == "4/4" and texts["260101002"] == "2/4"
    assert texts["260101010"] == "—"                 # girmeyen öğrenci
    assert page.student_model.horizontalHeaderItem(7).text() == "Kod testleri"


def test_code_tab_disabled_without_code_question(graded_exam: int) -> None:
    qapp()
    page = ResultsPage()
    page.reload_exams()
    assert not page.tabs.isTabEnabled(2)             # sınavda kod sorusu yok → sekme pasif
    assert not page.code_tab.stats


def test_waiting_papers_show_code_evaluation_message(code: CodeScenario) -> None:
    from tests.code_helpers import HALF, submit_code

    qapp()
    submit_code(code.exam, "260101006", HALF)        # gönderdi, henüz puanlanmadı
    page = ResultsPage()
    page.reload_exams()
    assert "Kod değerlendirmesi sürüyor (1 kâğıt)" in page.info_label.text()


def test_regrade_runs_in_background_and_refreshes(code: CodeScenario, monkeypatch: pytest.MonkeyPatch) -> None:
    qapp()
    calls = []
    infos = []
    monkeypatch.setattr(grading, "regrade_exam", lambda exam_id: calls.append(exam_id) or 5)
    monkeypatch.setattr(results_module, "ask_yes_no", lambda *a, **k: True)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: infos.append(a[2]))
    page = ResultsPage()
    page.reload_exams()
    page.regrade()
    assert page.regrading and not page.regrade_button.isEnabled()   # düğme hemen kapanır, arayüz donmaz
    qt_wait_until(lambda: not page.regrading)
    assert calls == [code.exam.exam_id]
    assert infos == ["5 kâğıt yeniden puanlandı."]
    assert page.regrade_button.isEnabled() and page.regrade_button.text() == "Yeniden puanla"


def test_regrade_failure_shows_message(code: CodeScenario, monkeypatch: pytest.MonkeyPatch) -> None:
    qapp()
    warnings = []

    def boom(exam_id: int) -> int:
        raise GradingError("Sınav bulunamadı.")

    monkeypatch.setattr(grading, "regrade_exam", boom)
    monkeypatch.setattr(results_module, "ask_yes_no", lambda *a, **k: True)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: warnings.append(a[2]))
    page = ResultsPage()
    page.reload_exams()
    page.regrade()
    qt_wait_until(lambda: not page.regrading)
    assert warnings == ["Sınav bulunamadı."]
    assert page.regrade_button.isEnabled()
