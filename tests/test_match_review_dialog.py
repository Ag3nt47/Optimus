"""Offscreen Qt interactions use fixtures; no real scan, remedy or shell is run."""
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QThread
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QFileDialog

from optimus.match_review import defender_findings, zero_breach_findings
from optimus.widgets.match_review_dialog import ReviewMatchesDialog


def wait_until(qapp, predicate, seconds=4):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        qapp.processEvents()
        if predicate():
            return
        time.sleep(.005)
    assert predicate(), "Fixture worker did not finish"


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


class FixtureService:
    def __init__(self, root):
        self.root = root
        self.file = root / "sample.txt"
        self.file.write_text("disposable fixture")
        self.report = root / "report.json"
        self.report.write_text("{}")
        zero = {"modules": {"hash": {"hits": [
            {"indicator": "fixture-sha256", "location": str(self.file), "detail": "Fixture file match",
             "kind": "file", "confidence": "reported", "tier": "hash"},
            {"indicator": "192.0.2.1", "location": "Fixture connection evidence", "detail": "Fixture IP match"},
        ], "leads": [{"what": "Fixture lead", "location": "Not a detection"}]}}}
        defender = {"threats": {"items": [
            {"id": 17, "name": "Fixture active detection", "active": True},
            {"id": 18, "name": "Fixture retained detection", "active": False}]}}
        self.snapshot = {"findings": zero_breach_findings(zero, self.report) + defender_findings(defender),
                         "notes": ["Fixture reports only. No host scan or mutation was performed."]}
        self.security_reads = 0

    def load(self):
        return self.snapshot

    def current_security(self):
        self.security_reads += 1
        return {"fresh_read": self.security_reads, "threats": {
            "active_ids": [17], "active_ids_complete": True,
            "active_fingerprint": "a" * 64, "active_fingerprint_complete": True}}

    def file_evidence(self, finding, cancel_event=None):
        return {"sha256": "fixture-hash", "authenticode": {"status": "NotSigned"}}

    def file_location(self, finding):
        return str(self.root)

    def report_location(self, finding):
        return str(self.report)


@pytest.fixture
def dialog(qapp, tmp_path):
    service = FixtureService(tmp_path)
    reviews = []
    value = ReviewMatchesDialog(SimpleNamespace(), service=service,
                                security_review=reviews.append, autoload=False)
    value.set_snapshot(service.snapshot)
    value.show()
    qapp.processEvents()
    yield value, service, reviews
    value.reject()
    value.deleteLater()
    qapp.processEvents()


def test_filters_preserve_indicator_detection_and_history_labels(dialog, qapp):
    value, _, _ = dialog
    assert value.table.rowCount() == 4
    labels = {value.table.item(row, 0).text() for row in range(4)}
    assert labels == {"Indicator match", "Active Defender detection", "Retained Defender history"}
    value.show_observations.setChecked(True)
    assert value.table.rowCount() == 5
    value.source.setCurrentText("Microsoft Defender")
    assert value.table.rowCount() == 2
    assert not value.folder_button.isEnabled()
    assert not value.file_action.isEnabled()
    assert value.review_action.isEnabled()


def test_investigations_update_on_the_gui_thread(dialog, qapp):
    value, service, _ = dialog
    threads = []
    original = service.file_evidence
    service.file_evidence = lambda *args: original(*args)
    original_set = value.investigation.setPlainText
    def capture(text):
        threads.append(QThread.currentThread() == qapp.thread())
        original_set(text)
    value.investigation.setPlainText = capture
    value.investigate("file")
    wait_until(qapp, lambda: not value._busy)
    assert threads and all(threads)
    assert "fixture-hash" in value.investigation.toPlainText()
    assert service.security_reads == 0


def test_late_result_after_selection_change_cannot_replace_current_evidence(dialog, qapp):
    value, service, _ = dialog
    started, release = threading.Event(), threading.Event()
    def blocked(*args):
        started.set()
        assert release.wait(3)
        return {"sha256": "EARLIER_SELECTION_HASH"}
    service.file_evidence = blocked
    value.investigate("file")
    wait_until(qapp, started.is_set)
    value.table.selectRow(1)
    release.set()
    wait_until(qapp, lambda: not value._busy)
    assert "EARLIER_SELECTION_HASH" not in value.investigation.toPlainText()
    assert "Selection changed" in value.status.text()


def test_close_discards_late_results_without_opening_anything(qapp, tmp_path, monkeypatch):
    service = FixtureService(tmp_path)
    started, release, finished = threading.Event(), threading.Event(), threading.Event()
    def blocked(*args):
        started.set()
        assert release.wait(3)
        finished.set()
        return {"sha256": "AFTER_CLOSE"}
    service.file_evidence = blocked
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url) or True)
    value = ReviewMatchesDialog(SimpleNamespace(), service=service, autoload=False)
    value.set_snapshot(service.snapshot)
    value.investigate("file")
    wait_until(qapp, started.is_set)
    value.reject()
    assert value._closed and value._cancel.is_set()
    release.set()
    wait_until(qapp, finished.is_set)
    for _ in range(5):
        qapp.processEvents()
    assert "AFTER_CLOSE" not in value.investigation.toPlainText()
    assert opened == []
    value.deleteLater()


def test_remedies_request_fresh_scope_and_only_open_existing_review(dialog, qapp):
    value, service, reviews = dialog
    assert service.security_reads == 0 and reviews == []
    value.review_remedies()
    wait_until(qapp, lambda: not value._busy)
    assert service.security_reads == 1
    assert reviews == [{"fresh_read": 1, "threats": {
        "active_ids": [17], "active_ids_complete": True,
        "active_fingerprint": "a" * 64, "active_fingerprint_complete": True}}]


def test_location_action_opens_only_the_containing_folder(dialog, qapp, monkeypatch):
    value, service, _ = dialog
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    value.open_location()
    wait_until(qapp, lambda: not value._busy)
    assert [Path(path) for path in opened] == [service.root]
    assert str(service.file) not in opened


def test_export_is_explicit_and_scoped_to_the_selected_finding(dialog, tmp_path, monkeypatch):
    value, _, _ = dialog
    target = tmp_path / "selected-evidence.json"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(target), "JSON evidence"))
    value.save_evidence()
    report = json.loads(target.read_text())
    assert report["finding"]["title"] == "Fixture file match"
    assert "Fixture active detection" not in target.read_text()
    assert "saved" in value.status.text()


def test_investigation_failure_is_not_reported_as_completed(dialog, qapp):
    value, service, _ = dialog
    def failed(*args):
        raise PermissionError("Fixture access denied")
    service.file_evidence = failed
    value.investigate("file")
    wait_until(qapp, lambda: not value._busy)
    assert value.status.text().startswith("Investigation failed:")
    assert "completed" not in value.status.text().lower()


def test_settings_navigation_constructs_review_without_scanning(qapp, tmp_path):
    from optimus.ui import DetailedSettingsWindow
    backend = SimpleNamespace(data_dir=tmp_path)
    value = DetailedSettingsWindow(backend, smoke_test=True)
    try:
        assert "Review matches" in value.pages
        assert value.match_review_panel.dialog is None
        value.select_page("Review matches")
        assert value.match_review_panel.dialog is None
    finally:
        value.shutdown()
        value.close()
        value.deleteLater()
        qapp.processEvents()



def test_late_error_after_selection_change_does_not_replace_current_details(dialog, qapp):
    value, service, _ = dialog
    started, release = threading.Event(), threading.Event()
    def failed(*args):
        started.set()
        assert release.wait(3)
        raise PermissionError("EARLIER_SELECTION_FAILURE")
    service.file_evidence = failed
    value.investigate("file")
    wait_until(qapp, started.is_set)
    value.table.selectRow(1)
    release.set()
    wait_until(qapp, lambda: not value._busy)
    assert "EARLIER_SELECTION_FAILURE" not in value.investigation.toPlainText()
    assert "Selection changed" in value.status.text()


def test_review_callback_failure_is_visible_and_releases_busy_state(dialog, qapp):
    value, _, _ = dialog
    def failed(report):
        raise RuntimeError("Fixture review could not be opened")
    value.security_review = failed
    value.review_remedies()
    wait_until(qapp, lambda: not value._busy)
    assert "Fixture review could not be opened" in value.status.text()
    assert value.refresh_button.isEnabled()


def test_active_maintenance_cannot_open_a_remedy_dialog():
    from optimus.widgets.match_review_dialog import MatchReviewPanel
    messages = []
    owner = SimpleNamespace(busy=True)
    panel = SimpleNamespace(owner=owner, dialog=SimpleNamespace(status=SimpleNamespace(setText=messages.append)))
    MatchReviewPanel._security_review(panel, {})
    assert messages and "Finish the active maintenance" in messages[0]


def test_native_platform_does_not_offer_windows_remedies(qapp, tmp_path):
    from PySide6.QtWidgets import QWidget
    from optimus.widgets.match_review_dialog import MatchReviewPanel
    class Owner(QWidget):
        busy = False
        backend = SimpleNamespace(data_dir=tmp_path, system="linux")
    owner = Owner()
    panel = MatchReviewPanel(owner)
    panel.open_review("All sources")
    try:
        assert panel.dialog.security_review is None
        assert not panel.dialog.review_action.isVisible()
        assert not panel.dialog.remedies_button.isVisible()
    finally:
        panel.shutdown()
        owner.deleteLater()
        qapp.processEvents()
