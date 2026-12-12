"""Bottom-right notice and background runner for the macOS support package.

The notice reads "macOS support package <version> installed" with the latest
Mac check result under it. Its menu opens the reports, runs the checks again,
runs the Mac deep clean after a confirmation, and turns automatic checks or the
weekly schedule on and off. Work runs on a background thread; results return
to the interface thread through a queued signal.
"""
from __future__ import annotations

import json
import os
import subprocess
import threading
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import QMenu, QMessageBox, QSizePolicy, QSystemTrayIcon, QToolButton

from .. import macos_support

_STYLE = ('QToolButton {background:rgba(16,25,37,0.92);color:#d6e2f0;border:1px solid #2f8f5b;'
          'border-radius:9px;padding:6px 12px;font-size:12px;text-align:right;}'
          'QToolButton:hover {background:#192b40;border-color:#4fd18b;}'
          'QToolButton::menu-indicator {image:none;width:0;}')
_WARN_STYLE = _STYLE.replace('#2f8f5b', '#b7842b').replace('#4fd18b', '#f0b54a')


class MacSupportNotice(QToolButton):
    """The notice itself; owns the runner that fills it in."""
    _done = Signal(str, object)

    def __init__(self, window, parent=None):
        super().__init__(parent)
        self._owner = window
        self._busy = False
        self.setObjectName('MacSupportNotice')
        self.setCursor(Qt.PointingHandCursor)
        self.setPopupMode(QToolButton.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setStyleSheet(_STYLE)
        self.setAccessibleName('macOS support package status')
        self.setVisible(False)
        self._done.connect(self._finished, Qt.QueuedConnection)
        menu = QMenu(self)
        self.open_reports = QAction('Open latest Mac reports', self)
        self.open_reports.triggered.connect(self._open_reports)
        self.run_now = QAction('Run Mac checks now', self)
        self.run_now.triggered.connect(lambda: self.start(install=False))
        self.deep_clean = QAction('Mac deep clean…', self)
        self.deep_clean.triggered.connect(self._confirm_deep_clean)
        self.schedule = QAction('Also run checks weekly when Optimus is closed', self)
        self.schedule.setCheckable(True)
        self.schedule.toggled.connect(self._toggle_schedule)
        self.automatic = QAction('Run Mac checks automatically when Optimus starts', self)
        self.automatic.setCheckable(True)
        self.automatic.setChecked(self._automatic_enabled())
        self.automatic.toggled.connect(self._toggle_automatic)
        for action in (self.open_reports, self.run_now, self.deep_clean):
            menu.addAction(action)
        menu.addSeparator()
        menu.addAction(self.automatic)
        menu.addAction(self.schedule)
        self.setMenu(menu)

    # ── Preferences ──────────────────────────────────────────────────────────
    def _automatic_enabled(self):
        appearance = getattr(self._owner, 'appearance', {}) or {}
        return appearance.get('macos_support_auto', True) is not False

    def _toggle_automatic(self, enabled):
        appearance = getattr(self._owner, 'appearance', None)
        path = getattr(self._owner, 'preferences_path', None)
        if not isinstance(appearance, dict):
            return
        appearance['macos_support_auto'] = bool(enabled)
        if path is None:
            return
        try:
            # Merge into the file on disk so other window preferences are kept.
            try:
                stored = json.loads(Path(path).read_text(encoding='utf-8'))
            except (OSError, ValueError):
                stored = {}
            if not isinstance(stored, dict):
                stored = {}
            stored['macos_support_auto'] = bool(enabled)
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            temporary = Path(path).with_suffix('.json.tmp')
            temporary.write_text(json.dumps(stored, indent=2), encoding='utf-8')
            os.replace(temporary, path)
        except OSError as error:
            QMessageBox.warning(self._owner, 'Mac checks', f'The choice could not be saved: {error}')

    def _source_root(self):
        try:
            return self._owner.backend.source_root()
        except Exception:
            return None

    # ── Display ──────────────────────────────────────────────────────────────
    def show_result(self, result):
        title, detail = macos_support.notice(result)
        if not title:
            self.setVisible(False)
            return
        mark = '✓ ' if result.get('installed') else ''
        self.setText(f'{mark}{title}' + (f'\n{detail}' if detail else ''))
        attention = result.get('status') in ('install_failed', 'checks_failed') or int(
            (result.get('summary') or {}).get('warnings') or 0) > 0
        self.setStyleSheet(_WARN_STYLE if attention else _STYLE)
        self.setToolTip(detail or title)
        installed = bool(result.get('installed'))
        for action in (self.open_reports, self.run_now, self.deep_clean, self.schedule):
            action.setEnabled(installed and not self._busy)
        self.schedule.blockSignals(True)
        self.schedule.setChecked(bool(result.get('schedule')))
        self.schedule.blockSignals(False)
        self.setVisible(True)

    def _notify(self, title, message):
        tray = getattr(self._owner, 'tray', None)
        if tray is not None and QSystemTrayIcon.isSystemTrayAvailable() and tray.isVisible():
            tray.showMessage(title, message, QSystemTrayIcon.Information, 6000)

    # ── Work ─────────────────────────────────────────────────────────────────
    def start(self, *, install=True, delay_ms=0):
        """Install/update (when allowed) and run the read-only Mac checks."""
        if self._busy:
            return False
        if delay_ms:
            QTimer.singleShot(delay_ms, self, lambda: self.start(install=install))
            return True
        auto = install and self._automatic_enabled()
        source_root = self._source_root()
        current = macos_support.status(source_root)
        if not auto and not current['installed'] and install:
            self.show_result(dict(current, status='not_installed'))
            return False
        self._run('startup', lambda: macos_support.startup(source_root, auto_install=auto), current)
        return True

    def _run(self, kind, job, current):
        self._busy = True
        self.show_result(dict(current, status='running'))

        def work():
            try:
                result = job()
            except Exception as error:  # Reported in the notice, never raised into Qt.
                result = dict(current, status='checks_failed', error=str(error))
            self._done.emit(kind, result)

        threading.Thread(target=work, name=f'optimus-macos-support-{kind}', daemon=True).start()

    def _finished(self, kind, result):
        self._busy = False
        self.show_result(result)
        if kind == 'startup':
            if result.get('action') in ('installed', 'updated'):
                self._notify('macOS support package installed',
                             f"Version {result.get('version')} is installed and verified.")
            summary = result.get('summary') or {}
            if summary.get('message'):
                self._notify('Optimus Mac checks finished', summary['message'])
        elif kind == 'clean':
            text = (result.get('summary') or {}).get('message') or result.get('error') or 'Mac deep clean finished.'
            self._notify('Optimus Mac deep clean', text)
            box = QMessageBox(QMessageBox.Information, 'Mac deep clean', text, QMessageBox.Ok, self._owner)
            report = result.get('summary', {}).get('report_dir')
            if report:
                box.setDetailedText(self._read(Path(report) / 'deep-clean.txt'))
            box.exec()
            box.deleteLater()

    @staticmethod
    def _read(path):
        try:
            return path.read_text(encoding='utf-8')
        except OSError:
            return ''

    def _open_reports(self):
        latest = macos_support.support_dir() / 'reports' / 'latest'
        target = latest if latest.exists() else macos_support.support_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target.resolve())))

    def _confirm_deep_clean(self):
        if self._busy or getattr(self._owner, 'busy', False):
            QMessageBox.information(self._owner, 'Mac deep clean', 'Finish the current Optimus operation first.')
            return
        preview = ''
        try:
            scan = macos_support.run_script('optimus-mac-cleanup.sh', timeout=300)
            preview = scan.stdout
        except (OSError, subprocess.SubprocessError, macos_support.SupportPackageError) as error:
            QMessageBox.warning(self._owner, 'Mac deep clean', str(error))
            return
        box = QMessageBox(QMessageBox.Question, 'Mac deep clean',
            'Remove the caches, logs and build data listed below?\n\nOnly rebuildable data in your home folder is '
            'removed. Apps that are open are skipped. Documents, photos, passwords, bookmarks, cookies and '
            'history are not touched, and the Bin is not emptied.',
            QMessageBox.Yes | QMessageBox.No, self._owner)
        box.setDefaultButton(QMessageBox.No)
        box.setDetailedText(preview)
        answer = box.exec()
        box.deleteLater()
        if answer != QMessageBox.Yes:
            return
        current = macos_support.status(self._source_root())
        self._run('clean', lambda: dict(current, status='ok', summary=macos_support.run_checks(clean=True)), current)

    def _toggle_schedule(self, enabled):
        try:
            result = macos_support.run_script('optimus-autorun.sh',
                                              '--install-schedule' if enabled else '--remove-schedule', timeout=60)
            if result.returncode != 0:
                raise macos_support.SupportPackageError((result.stderr or 'The schedule could not be changed.').strip())
        except (OSError, subprocess.SubprocessError, macos_support.SupportPackageError) as error:
            QMessageBox.warning(self._owner, 'Scheduled Mac checks', str(error))
            self.schedule.blockSignals(True)
            self.schedule.setChecked(not enabled)
            self.schedule.blockSignals(False)
