"""Run saved-approved app and driver updates without approving cleanup."""
from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, Signal

from .automation import CURRENT_SETUP_VERSION


def approved_update_scopes(backend, settings=None):
    """Return validated settings and whether an install-capable scope is saved."""
    from .software_app_rules import apply_update_rules
    from .workflow import Preferences

    current = backend.preferences() if settings is None else settings
    validator = getattr(getattr(backend, 'preference_store', None), 'validate', Preferences.validate)
    configuration = validator(current)
    if configuration.get('setup_version') != CURRENT_SETUP_VERSION:
        return configuration, False
    effective_software = apply_update_rules(configuration)
    software_policy = effective_software.get('software_update_policy')
    software = (effective_software.get('software_updates_enabled') is True
        and software_policy in ('selected', 'all_supported')
        and configuration.get('software_update_agreements_accepted') is True
        and (software_policy != 'selected'
             or bool(effective_software.get('software_update_ids')))
        and (software_policy != 'all_supported'
             or configuration.get('software_update_all_approved') is True))
    windows = getattr(backend, 'system', 'win32') == 'win32'
    drivers = (windows and configuration.get('driver_updates_enabled') is True
        and configuration.get('driver_policy') in ('install_approved', 'install_matching', 'install_all')
        and configuration.get('driver_changes_approved') is True
        and configuration.get('driver_update_agreements_accepted') is True
        and (configuration.get('driver_policy') == 'install_all' or bool(configuration.get('driver_approved_updates')
                 if configuration.get('driver_policy') == 'install_approved'
                 else configuration.get('driver_approved_devices'))))
    return configuration, bool(software or drivers)


class SavedUpdatesController(QObject):
    """One automatic updates-only attempt, followed by the normal cleanup gate."""
    progress = Signal(object)

    def __init__(self, backend, window, *, continue_startup=None, modal_active=None):
        # Production windows are QObjects and own this controller.  A few
        # startup tests replace the window with a plain Mock; leaving the Qt
        # parent empty in that seam keeps the controller testable without
        # weakening its production lifetime (app.py also retains it).
        super().__init__(window if isinstance(window, QObject) else None)
        self.backend, self.window = backend, window
        self.continue_startup = continue_startup or window.review_launch
        self.modal_active = modal_active or (lambda: False)
        self.started = self.attempted = self.running = self.stopped = False
        self._continued = self._waiting_for_existing = False
        self._claim = self._worker = None
        self.last_report = None
        self._final_message = ''
        self._retry = QTimer(self)
        self._retry.setInterval(500)
        self._retry.timeout.connect(self.tick)
        self.progress.connect(self._progress)

    def _stopping(self):
        window = self.window
        return (self.stopped or getattr(window, '_quitting', False)
            or getattr(window, '_close_when_idle', False)
            or getattr(window, '_emergency_stopping', False) is True)

    def _available(self):
        window = self.window
        if (self._stopping() or getattr(window, 'smoke_test', False)
                or getattr(window, '_startup_update_pending', False)
                or getattr(window, 'busy', False) or self.modal_active()):
            return False
        for name in ('_setup_wizard', '_settings_window', '_sandbox_window', '_progress_window'):
            child = getattr(window, name, None)
            visible = getattr(child, 'isVisible', None)
            if child is not None and (getattr(child, 'busy', False)
                    or callable(visible) and visible()):
                return False
        return not getattr(getattr(self.backend, 'workflow', None), 'active', False)

    def start(self):
        if self.started or self._stopping():
            return
        self.started = True
        self.tick()

    def tick(self):
        if not self.started:
            return
        if self.running or self._stopping():
            self._retry.stop()
            return
        from .widgets.update_review_dialog import continuation_running
        if self._waiting_for_existing:
            if continuation_running(self.backend):
                return
            self._waiting_for_existing = False
            self._retry.stop()
            self._continue_once()
            return
        if self.attempted:
            self._retry.stop()
            return
        try:
            configuration, approved = approved_update_scopes(self.backend)
        except (OSError, ValueError, TypeError) as error:
            self.attempted = True
            self._final_message = 'Automatic updates are paused until Settings saves a valid approved scope: ' + str(error)[:500]
            self.window.status.setText(self._final_message)
            self._continue_once()
            return
        from .unattended_configuration import matches_unattended
        if matches_unattended(configuration):
            # The unchanged unattended workflow already contains these update
            # stages. Running a continuation first would install them twice.
            self.attempted = True
            self._continue_once()
            return
        if not approved:
            self.attempted = True
            self._continue_once()
            return
        if not self._available():
            self._retry.start()
            return
        from .widgets.update_review_dialog import claim_continuation
        claim = claim_continuation(self.backend)
        if claim is None:
            # A review dialog already owns this backend's updates-only run.
            # Wait for it rather than queueing a duplicate behind the lease.
            self.attempted = True
            self._waiting_for_existing = True
            self.window.status.setText('Approved updates are already running; Auto Clean waits for their saved outcome.')
            self._retry.start()
            return
        self._claim = claim
        self.attempted = self.running = True
        self._retry.stop()
        self.window.busy = True
        self.window.status.setText('Installing available app and driver updates from saved approvals. Auto Clean remains unapproved.')
        if getattr(self.window, 'main_buttons', None):
            self.window.main_buttons[0].setEnabled(False)
        try:
            from .ui import BackendWorker
            self._worker = BackendWorker(self._run, (), {})
            self._worker.signals.result.connect(self._result)
            self._worker.signals.error.connect(self._failed)
            self._worker.signals.finished.connect(self._finished)
            self.window.pool.start(self._worker)
        except Exception as error:
            self._failed(str(error))
            self._finished()

    def _run(self):
        from .continue_updates import run_saved_updates
        return run_saved_updates(self.backend, progress_callback=self.progress.emit,
                                 cancel_event=self.window._cancel)

    def _progress(self, event):
        if self.running and isinstance(event, dict):
            description = str(event.get('description') or event.get('stage') or '').strip()
            if description:
                self.window.status.setText(description[:1000])

    def _result(self, report):
        self.last_report = report if isinstance(report, dict) else {}
        status = str(self.last_report.get('status') or 'unknown')
        messages = {
            'completed': 'Approved automatic updates finished.',
            'completed_with_skips': 'Approved automatic updates finished; some offers were skipped. Review the saved report.',
            'no_enabled_updates': 'No saved-approved app or driver update scope was enabled.',
            'blocked': 'Automatic updates stopped at an installer or restart safety barrier.',
            'needs_review': 'Automatic update discovery was incomplete; review the saved report before retrying.',
            'cancelled': 'Automatic updates were cancelled safely.',
        }
        self._final_message = messages.get(status, 'Automatic updates ended with status: ' + status.replace('_', ' '))
        detail = self.last_report.get('installation_block_reason') or self.last_report.get('error')
        if detail:
            self._final_message += ' ' + str(detail)[:500]
        report_path = self.last_report.get('report')
        if report_path:
            self._final_message += ' Saved report: ' + str(report_path)[:1000]
        self.window.status.setText(self._final_message)

    def _failed(self, error):
        self.last_report = {'status': 'error', 'error': str(error)[:2000]}
        self._final_message = 'Automatic updates could not run: ' + str(error)[:1000]
        self.window.status.setText(self._final_message)

    def _finished(self):
        if not self.running and self._claim is None:
            return
        from .widgets.update_review_dialog import release_continuation
        if self._claim is not None:
            release_continuation(self.backend, self._claim)
        self._claim = None
        self._worker = None
        self.running = False
        self.window.busy = False
        if getattr(self.window, 'main_buttons', None) and not self._stopping():
            self.window.main_buttons[0].setEnabled(True)
        if getattr(self.window, '_close_when_idle', False):
            QTimer.singleShot(0, self.window.quit_application)
            return
        self._continue_once()

    def _continue_once(self):
        if self._continued or self._stopping():
            return
        self._continued = True
        result = self.continue_startup()
        if result is not True and self._final_message and not self._stopping():
            self.window.status.setText(self._final_message + ' Auto Clean remains paused until you review it.')

    def shutdown(self):
        self.stopped = True
        self._retry.stop()
        if self.running:
            self.window._cancel.set()
