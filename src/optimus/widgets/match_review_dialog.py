"""Evidence review UI. Only the existing security review can request remedies."""
from __future__ import annotations

import ipaddress
import json
import os
import threading

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Qt, Signal, QUrl, QSaveFile, QIODevice
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog,
    QHeaderView, QHBoxLayout, QLabel, QMenu, QPlainTextEdit, QPushButton,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget,
    QApplication,
)

from ..match_review import MatchReviewService
from .flow_layout import FlowLayout


class _Signals(QObject):
    result = Signal(object)
    error = Signal(str)
    finished = Signal()


class _Read(QRunnable):
    def __init__(self, function):
        super().__init__()
        self.function = function
        self.signals = _Signals()

    def run(self):
        try:
            self.signals.result.emit(self.function())
        except Exception as error:
            self.signals.error.emit(str(error))
        finally:
            self.signals.finished.emit()


class ReviewMatchesDialog(QDialog):
    def __init__(self, backend, parent=None, *, service=None, security_review=None,
                 provider="All sources", autoload=True):
        super().__init__(parent)
        self.service = service or MatchReviewService(backend)
        self.security_review = security_review
        self._windows_controls = os.name == "nt" and getattr(backend, "system", None) not in ("linux", "darwin")
        self._rows, self._visible = [], []
        self._investigations = {}
        self._busy, self._closed, self._job = False, False, 0
        self._cancel = threading.Event()
        self._task = None
        self.setWindowTitle("Optimus — review matches")
        self.resize(1000, 700)
        self.setMinimumSize(640, 480)
        layout = QVBoxLayout(self)
        intro = QLabel("Review source evidence before choosing an action. Indicator matches and leads are not "
                       "confirmed infections; Defender detections retain their active or historical status.")
        intro.setWordWrap(True)
        intro.setTextFormat(Qt.PlainText)
        layout.addWidget(intro)
        filters = QHBoxLayout()
        filters.addWidget(QLabel("Source"))
        self.source = QComboBox()
        self.source.addItems(["All sources", "Zero Breach", "Microsoft Defender"])
        self.source.setCurrentText(provider)
        self.source.currentTextChanged.connect(self._populate)
        filters.addWidget(self.source)
        self.show_observations = QCheckBox("Include leads and settings")
        self.show_observations.setToolTip("Include investigation leads and configuration observations, separately labelled.")
        self.show_observations.toggled.connect(self._populate)
        filters.addWidget(self.show_observations, 1)
        layout.addLayout(filters)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Assessment", "Match / detection", "Source", "Location"])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 170)
        self.table.setColumnWidth(2, 135)
        self.table.setColumnWidth(3, 200)
        self.table.setMinimumHeight(90)
        self.table.itemSelectionChanged.connect(self._selection)
        self.tabs = QTabWidget()
        self.evidence, self.investigation, self.coverage = (QPlainTextEdit() for _ in range(3))
        for title, editor in (("Evidence", self.evidence), ("Investigation", self.investigation),
                              ("Coverage / status", self.coverage)):
            editor.setReadOnly(True)
            self.tabs.addTab(editor, title)
        self.tabs.setMinimumHeight(85)
        splitter = QSplitter(Qt.Vertical)
        splitter.addWidget(self.table)
        splitter.addWidget(self.tabs)
        splitter.setSizes([260, 240])
        layout.addWidget(splitter, 1)

        toolbar = FlowLayout()
        self.copy_button = QPushButton("Copy indicator")
        self.copy_button.clicked.connect(self.copy_indicator)
        toolbar.addWidget(self.copy_button)
        self.report_button = QPushButton("Open report")
        self.report_button.clicked.connect(self.open_report)
        toolbar.addWidget(self.report_button)
        self.folder_button = QPushButton("File location")
        self.folder_button.clicked.connect(self.open_location)
        toolbar.addWidget(self.folder_button)
        self.inspect_button = QToolButton()
        self.inspect_button.setText("Investigate selected")
        self.inspect_button.setPopupMode(QToolButton.InstantPopup)
        inspect_menu = QMenu(self.inspect_button)
        self.file_action = inspect_menu.addAction("File hash, signature and publisher")
        self.file_action.triggered.connect(lambda: self.investigate("file"))
        self.activity_action = inspect_menu.addAction("Related processes, startup and process details")
        self.activity_action.triggered.connect(lambda: self.investigate("activity"))
        self.connections_action = inspect_menu.addAction("Current connections to this IP")
        self.connections_action.triggered.connect(lambda: self.investigate("connections"))
        self.inspect_button.setMenu(inspect_menu)
        toolbar.addWidget(self.inspect_button)
        self.save_button = QPushButton("Save evidence…")
        self.save_button.clicked.connect(self.save_evidence)
        toolbar.addWidget(self.save_button)
        self.remedies_button = QToolButton()
        self.remedies_button.setText("Remedies / Windows Security")
        self.remedies_button.setPopupMode(QToolButton.InstantPopup)
        remedies = QMenu(self.remedies_button)
        self.review_action = remedies.addAction("Review current supported Defender fixes…")
        self.review_action.setVisible(security_review is not None)
        self.review_action.triggered.connect(self.review_remedies)
        history = remedies.addAction("Open Windows Security")
        history.setVisible(self._windows_controls)
        history.triggered.connect(self.open_windows_security)
        self.remedies_button.setMenu(remedies)
        self.remedies_button.setVisible(security_review is not None or self._windows_controls)
        toolbar.addWidget(self.remedies_button)
        self.refresh_button = QPushButton("Refresh evidence")
        self.refresh_button.clicked.connect(self.refresh)
        toolbar.addWidget(self.refresh_button)
        layout.addLayout(toolbar)
        self.status = QLabel("Opening a review does not scan, remove, disable or upload anything.")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.PlainText)
        layout.addWidget(self.status)
        close = QDialogButtonBox(QDialogButtonBox.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        self._update_actions()
        if autoload:
            QTimer.singleShot(0, self.refresh)

    def _selected(self):
        index = self.table.currentRow()
        return self._visible[index] if 0 <= index < len(self._visible) else None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "table"):
            narrow = self.width() < 760
            self.table.setColumnWidth(0, 190)
            self.table.setColumnWidth(2, 100 if narrow else 135)
            self.table.setColumnWidth(3, 130 if narrow else 200)

    def _perform(self, function, done, *, finding_id=None):
        if self._closed or self._busy:
            return
        self._busy = True
        self._job += 1
        job = self._job
        self.status.setText("Reading local evidence…")
        self._update_actions()
        task = _Read(function)
        self._task = task

        def deliver(result):
            if self._closed or job != self._job:
                return
            if finding_id is not None and (self._selected() or {}).get("id") != finding_id:
                self.status.setText("Selection changed; the earlier result was not opened or displayed.")
                return
            try:
                done(result)
            except Exception as error:
                failed(error)

        def failed(error):
            if not self._closed and job == self._job:
                if finding_id is not None and (self._selected() or {}).get("id") != finding_id:
                    self.status.setText("Selection changed; the earlier failure was not displayed for this row.")
                    return
                self.status.setText("Investigation failed: " + str(error)[:240])
                self.investigation.setPlainText(str(error))

        def finished():
            if not self._closed and job == self._job:
                self._busy = False
                self._task = None
                self._update_actions()

        task.signals.result.connect(deliver, Qt.QueuedConnection)
        task.signals.error.connect(failed, Qt.QueuedConnection)
        task.signals.finished.connect(finished, Qt.QueuedConnection)
        QThreadPool.globalInstance().start(task)

    def refresh(self):
        self._perform(self.service.load, self.set_snapshot)

    def set_snapshot(self, result):
        self._rows = list(result.get("findings", []))
        notes = [str(note) for note in result.get("notes", [])]
        self.coverage.setPlainText("\n\n".join(notes))
        self._investigations.clear()
        self._populate()
        missing = any("unavailable" in note.lower() or "incomplete" in note.lower() for note in notes)
        self.status.setText(str(len(self._rows)) + " evidence rows loaded."
                            + (" Some evidence is unavailable; see Coverage / status." if missing else ""))

    def _populate(self, *_):
        provider = self.source.currentText()
        self._visible = [
            row for row in self._rows
            if (provider == "All sources" or row["provider"] == provider)
            and (self.show_observations.isChecked()
                 or row["assessment"] not in ("Investigation lead", "Configuration observation"))
        ]
        self.table.setRowCount(len(self._visible))
        for index, row in enumerate(self._visible):
            for column, key in enumerate(("assessment", "title", "provider", "location")):
                item = QTableWidgetItem(str(row.get(key, "")))
                item.setToolTip(str(row.get(key, "")))
                self.table.setItem(index, column, item)
        if self._visible:
            self.table.selectRow(0)
        self._selection()

    def _selection(self):
        row = self._selected()
        self.evidence.setPlainText(json.dumps(
            {key: row[key] for key in ("provider", "module", "assessment", "evidence")},
            indent=2, ensure_ascii=False, default=str) if row else "No row selected. See Coverage / status for unavailable providers.")
        self.investigation.setPlainText(json.dumps(self._investigations.get(row["id"], {}), indent=2,
                                                  ensure_ascii=False, default=str) if row else "")
        self._update_actions()

    def _update_actions(self):
        row = self._selected()
        enabled = not self._busy and not self._closed
        file = bool(row and row.get("file_path"))
        try:
            ip = bool(row and ipaddress.ip_address(row.get("indicator", "")))
        except ValueError:
            ip = False
        self.copy_button.setEnabled(enabled and bool(row and row.get("indicator")))
        self.report_button.setEnabled(enabled and bool(row and row.get("report_path")))
        self.folder_button.setEnabled(enabled and file)
        self.file_action.setEnabled(enabled and file)
        self.activity_action.setEnabled(enabled and file)
        self.connections_action.setEnabled(enabled and ip)
        self.inspect_button.setEnabled(enabled and bool(file or ip))
        self.save_button.setEnabled(enabled and bool(row))
        self.review_action.setEnabled(enabled and self.security_review is not None)
        self.remedies_button.setEnabled(enabled)
        self.refresh_button.setEnabled(enabled)

    def copy_indicator(self):
        row = self._selected()
        if row and row.get("indicator"):
            QApplication.clipboard().setText(row["indicator"])
            self.status.setText("Indicator copied to the clipboard.")

    def open_report(self):
        row = self._selected()
        if row and row.get("report_path"):
            self._perform(lambda: self.service.report_location(row),
                          lambda path: self._open_local(path, "report"), finding_id=row["id"])

    def _open_local(self, path, kind):
        if QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
            self.status.setText("Opened the " + kind + ".")
        else:
            self.status.setText("Windows could not open the " + kind + ".")

    def open_location(self):
        row = self._selected()
        if row and row.get("file_path"):
            self._perform(lambda: self.service.file_location(row),
                          lambda path: self._open_local(path, "containing folder"), finding_id=row["id"])

    def investigate(self, action):
        row = self._selected()
        if not row:
            return
        functions = {
            "file": lambda: self.service.file_evidence(row, self._cancel),
            "activity": lambda: self.service.related_activity(row),
            "connections": lambda: self.service.connections(row),
        }
        def show(result):
            self._investigations[row["id"]] = result
            self.investigation.setPlainText(json.dumps(result, indent=2, ensure_ascii=False, default=str))
            self.tabs.setCurrentWidget(self.investigation)
            self.status.setText("Read-only investigation completed. This is separate evidence, not a threat verdict.")
        self._perform(functions[action], show, finding_id=row["id"])

    def review_remedies(self):
        if self.security_review is not None:
            self._perform(self.service.current_security, self.security_review)

    def open_windows_security(self):
        if QDesktopServices.openUrl(QUrl("windowsdefender://threat/")):
            self.status.setText("Requested Windows Security. Choose Protection history to review retained detections; Windows controls any action there.")
        else:
            self.status.setText("Windows Security is unavailable on this system.")

    def save_evidence(self):
        row = self._selected()
        if not row:
            return
        destination, _ = QFileDialog.getSaveFileName(self, "Save reviewed evidence", "match-evidence.json", "JSON evidence (*.json)")
        if not destination:
            return
        body = json.dumps({"finding": row, "investigation": self._investigations.get(row["id"]),
                           "note": "Source evidence and local observations; no infection verdict is inferred."},
                          indent=2, ensure_ascii=False, default=str).encode("utf-8")
        output = QSaveFile(destination)
        if not output.open(QIODevice.WriteOnly):
            self.status.setText("Evidence was not saved: " + output.errorString())
            return
        if output.write(body) != len(body) or not output.commit():
            output.cancelWriting()
            self.status.setText("Evidence was not saved: " + output.errorString())
            return
        self.status.setText("Selected evidence saved to the file you chose.")

    def done(self, result):
        self._closed = True
        self._cancel.set()
        self._job += 1
        super().done(result)


class MatchReviewPanel(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.dialog = None
        layout = QVBoxLayout(self)
        title = QLabel("REVIEW MATCHES")
        title.setObjectName("SectionTitle")
        layout.addWidget(title)
        explanation = QLabel("Review saved Zero Breach indicator matches and current or retained Defender detections. "
                             "Investigations read local evidence. Supported remedies use the existing individual approval review.")
        explanation.setWordWrap(True)
        layout.addWidget(explanation)
        self.open_button = QToolButton()
        self.open_button.setText("Review matches…")
        self.open_button.setPopupMode(QToolButton.MenuButtonPopup)
        self.open_button.clicked.connect(lambda: self.open_review("All sources"))
        menu = QMenu(self.open_button)
        for label, provider in (("All sources", "All sources"), ("Zero Breach indicator matches", "Zero Breach"),
                                ("Defender spyware / malware detections", "Microsoft Defender")):
            menu.addAction(label).triggered.connect(lambda checked=False, source=provider: self.open_review(source))
        self.open_button.setMenu(menu)
        layout.addWidget(self.open_button)
        layout.addStretch()

    def open_review(self, provider):
        if self.dialog is not None:
            self.dialog.source.setCurrentText(provider)
            self.dialog.show()
            self.dialog.raise_()
            return
        factory = self._security_review if getattr(self.owner.backend, "system", None) not in ("linux", "darwin") else None
        self.dialog = ReviewMatchesDialog(self.owner.backend, self.owner,
                                          provider=provider, security_review=factory)
        self.dialog.finished.connect(self._closed)
        self.dialog.show()

    def _security_review(self, report):
        main = getattr(self.owner, "_main_window", None) or getattr(self.owner, "owner", None)
        if self.owner.busy or getattr(main, "busy", False):
            if self.dialog is not None:
                self.dialog.status.setText("Finish the active maintenance operation before reviewing security changes.")
            return
        # Imported only after ui.py has finished defining its existing consent dialog.
        from ..ui import SecurityReviewDialog
        dialog = SecurityReviewDialog(self.owner.backend, report, self.dialog or self.owner)
        try:
            dialog.exec()
        finally:
            dialog.shutdown()
            dialog.deleteLater()

    def _closed(self, *_):
        if self.dialog is not None:
            self.dialog.deleteLater()
        self.dialog = None

    def shutdown(self):
        if self.dialog is not None:
            self.dialog.reject()
