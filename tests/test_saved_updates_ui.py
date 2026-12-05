"""Saved update consent runs independently without granting cleanup consent."""
from __future__ import annotations

import copy
import os
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

pytest.importorskip('PySide6')
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget  # noqa: E402

from optimus.automation import CURRENT_SETUP_VERSION  # noqa: E402
from optimus.saved_updates_ui import SavedUpdatesController, approved_update_scopes  # noqa: E402
from optimus.widgets import update_review_dialog as review  # noqa: E402
from optimus.workflow import DEFAULTS, Preferences  # noqa: E402

DRIVER = {'id': '11111111-1111-4111-8111-111111111111',
          'revision': 1, 'title': 'Fixture driver'}


@pytest.fixture(scope='module')
def app():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    return QApplication.instance() or QApplication([])


def settings(**changes):
    value = copy.deepcopy(DEFAULTS)
    value.update(setup_version=CURRENT_SETUP_VERSION, automation_mode='manual',
                 software_updates_enabled=True, software_update_policy='selected',
                 software_update_ids=['Fixture.One'], software_update_agreements_accepted=True)
    value.update(changes)
    return Preferences.validate(value)


def fixture(app, tmp_path, configuration=None):
    backend = SimpleNamespace(data_dir=tmp_path, system='win32',
        preferences=Mock(return_value=configuration or settings()),
        preference_store=SimpleNamespace(validate=Preferences.validate),
        workflow=SimpleNamespace(active=False))
    window = QWidget()
    window.smoke_test = window.busy = window._quitting = window._close_when_idle = False
    window._emergency_stopping = window._startup_update_pending = False
    window._setup_wizard = window._settings_window = None
    window._sandbox_window = window._progress_window = None
    window.status = QLabel(window)
    window.main_buttons = [QPushButton(window)]
    window._cancel = threading.Event()
    window.session_approved = Mock(return_value=False)
    window.start_optimization = Mock()
    window.review_launch = Mock(return_value=False)
    window.quit_application = Mock(return_value=True)
    queued = []
    window.pool = SimpleNamespace(start=lambda worker: queued.append(worker))
    return backend, window, queued


def finish(app, worker):
    worker.run()
    app.processEvents()


def test_manual_cleanup_mode_runs_saved_updates_once_without_cleanup_approval(app, tmp_path, monkeypatch):
    backend, window, queued = fixture(app, tmp_path)
    continuation = Mock(return_value=False)
    seen = []
    def run(service, **options):
        seen.append(options)
        options['progress_callback']({'description': 'Fixture update progress'})
        return {'status': 'completed', 'updates_only': True, 'cleanup_actions_executed': 0,
                'report': str(tmp_path / 'report.json')}
    monkeypatch.setattr('optimus.continue_updates.run_saved_updates', run)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.start()
    assert len(queued) == 1 and window.busy
    assert not window.session_approved() and not continuation.called
    finish(app, queued[0])
    assert seen[0]['cancel_event'] is window._cancel
    assert controller.last_report['updates_only'] is True
    assert not window.busy and continuation.call_count == 1
    assert not window.start_optimization.called
    controller.tick()
    assert len(queued) == 1 and continuation.call_count == 1
    window.deleteLater()


def test_timer_tick_cannot_arm_updates_before_startup_handoff(app, tmp_path):
    backend, window, queued = fixture(app, tmp_path)
    continuation = Mock(return_value=False)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.tick()
    assert not controller.started and not controller.attempted
    assert not queued and not continuation.called
    window.deleteLater()


@pytest.mark.parametrize('changes', [
    {'software_updates_enabled': False},
    {'software_update_policy': 'review', 'software_update_agreements_accepted': False},
])
def test_unapproved_or_review_only_software_scope_does_not_dispatch(app, tmp_path, changes):
    backend, window, queued = fixture(app, tmp_path, settings(**changes))
    continuation = Mock(return_value=False)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.start()
    assert not queued and controller.attempted and continuation.call_count == 1
    window.deleteLater()


def test_changed_all_supported_scope_without_approval_fails_closed(app, tmp_path):
    raw = dict(settings(), software_update_policy='all_supported',
               software_update_all_approved=False, software_update_ids=[])
    backend, window, queued = fixture(app, tmp_path)
    backend.preferences.return_value = raw
    backend.preference_store.validate = lambda value: value
    continuation = Mock(return_value=False)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.start()
    assert not queued and controller.attempted and continuation.call_count == 1
    window.deleteLater()


@pytest.mark.parametrize(('changes', 'approved'), [
    ({'software_updates_enabled': False, 'software_update_policy': 'review',
      'software_update_agreements_accepted': False,
      'driver_updates_enabled': True, 'driver_policy': 'install_approved',
      'driver_changes_approved': True, 'driver_update_agreements_accepted': True,
      'driver_approved_updates': [DRIVER]}, True),
    ({'software_update_policy': 'selected', 'software_update_ids': ['Fixture.One'],
      'driver_updates_enabled': True, 'driver_policy': 'review'}, True),
    ({'software_update_policy': 'review', 'software_update_ids': [],
      'driver_updates_enabled': True, 'driver_policy': 'review'}, False),
])
def test_software_and_driver_scopes_are_independent(tmp_path, changes, approved):
    configuration = settings(**changes)
    backend = SimpleNamespace(system='win32', preferences=lambda: configuration,
                              preference_store=SimpleNamespace(validate=lambda value: value))
    assert approved_update_scopes(backend)[1] is approved


def test_driver_install_scope_never_runs_on_native(tmp_path):
    configuration = dict(settings(software_updates_enabled=False,
        software_update_policy='review', software_update_agreements_accepted=False),
        driver_updates_enabled=True, driver_policy='install_approved',
        driver_changes_approved=True, driver_update_agreements_accepted=True,
        driver_approved_updates=[DRIVER])
    backend = SimpleNamespace(system='win32', preferences=lambda: configuration,
                              preference_store=SimpleNamespace(validate=lambda value: value))
    assert approved_update_scopes(backend)[1] is True
    backend.system = 'darwin'
    assert approved_update_scopes(backend)[1] is False


def test_exact_always_update_rule_is_an_approved_software_scope(tmp_path):
    configuration = settings(software_update_policy='review', software_update_ids=[],
        software_app_rules=[{'id': 'Fixture.One', 'source': 'winget',
                             'update_policy': 'always_update', 'presence': 'keep_current'}])
    backend = SimpleNamespace(system='win32', preferences=lambda: configuration,
                              preference_store=SimpleNamespace(validate=lambda value: value))
    assert approved_update_scopes(backend)[1] is True


def test_unattended_cleanup_uses_full_workflow_instead_of_duplicate_continuation(app, tmp_path, monkeypatch):
    backend, window, queued = fixture(app, tmp_path)
    continuation = Mock(return_value=True)
    monkeypatch.setattr('optimus.unattended_configuration.matches_unattended', lambda value: True)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.start()
    assert not queued and controller.attempted and continuation.call_count == 1
    controller.tick()
    assert continuation.call_count == 1
    window.deleteLater()


@pytest.mark.parametrize('blocked', ['window', 'settings'])
def test_busy_surface_defers_dispatch_until_available(app, tmp_path, blocked):
    backend, window, queued = fixture(app, tmp_path)
    if blocked == 'window':
        window.busy = True
    else:
        visible = {'value': True}
        window._settings_window = SimpleNamespace(busy=False, isVisible=lambda: visible['value'])
    controller = SavedUpdatesController(backend, window, continue_startup=Mock(return_value=False))
    controller.start()
    assert not queued and controller._retry.isActive() and not controller.attempted
    if blocked == 'window':
        window.busy = False
    else:
        visible['value'] = False
    controller.tick()
    assert len(queued) == 1 and controller.attempted
    controller.shutdown()
    queued[0].signals.finished.emit()
    app.processEvents()
    window.deleteLater()


def test_existing_review_continuation_suppresses_duplicate_scheduled_run(app, tmp_path):
    backend, window, queued = fixture(app, tmp_path)
    continuation = Mock(return_value=False)
    token = review.claim_continuation(backend)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    try:
        controller.start()
        assert not queued and controller.attempted and controller._waiting_for_existing
        assert not continuation.called
        review.release_continuation(backend, token)
        controller.tick()
        assert not queued and continuation.call_count == 1
    finally:
        review.release_continuation(backend, token)
        window.deleteLater()


def test_safe_stop_event_reaches_runner_and_failure_is_not_retried(app, tmp_path, monkeypatch):
    backend, window, queued = fixture(app, tmp_path)
    continuation = Mock(return_value=False)
    calls = []
    def run(service, **options):
        calls.append(options['cancel_event'].is_set())
        raise RuntimeError('Fixture installer failure')
    monkeypatch.setattr('optimus.continue_updates.run_saved_updates', run)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.start()
    window._cancel.set()
    finish(app, queued[0])
    assert calls == [True] and controller.last_report['status'] == 'error'
    assert 'Fixture installer failure' in window.status.text()
    assert not review.continuation_running(backend)
    assert continuation.call_count == 1
    controller.tick()
    assert len(queued) == 1 and continuation.call_count == 1
    window.deleteLater()


def test_revoked_approval_is_reread_inside_worker_before_execution(app, tmp_path, monkeypatch):
    approved = settings()
    revoked = settings(software_update_policy='review', software_update_ids=[])
    backend, window, queued = fixture(app, tmp_path, approved)
    observed = []

    def run(service, **unused):
        observed.append(approved_update_scopes(service)[1])
        return {'status': 'no_enabled_updates', 'updates_only': True,
                'cleanup_actions_executed': 0}

    monkeypatch.setattr('optimus.continue_updates.run_saved_updates', run)
    controller = SavedUpdatesController(backend, window, continue_startup=Mock(return_value=False))
    controller.start()
    assert len(queued) == 1 and review.continuation_running(backend)
    backend.preferences.return_value = revoked
    finish(app, queued[0])
    assert observed == [False]
    assert controller.last_report['status'] == 'no_enabled_updates'
    assert not review.continuation_running(backend)
    window.deleteLater()


def test_shutdown_cancels_worker_and_releases_reservation_without_cleanup(app, tmp_path, monkeypatch):
    backend, window, queued = fixture(app, tmp_path)
    continuation = Mock(return_value=False)
    observed = []

    def run(service, **options):
        observed.append(options['cancel_event'].is_set())
        return {'status': 'cancelled', 'updates_only': True,
                'cleanup_actions_executed': 0}

    monkeypatch.setattr('optimus.continue_updates.run_saved_updates', run)
    controller = SavedUpdatesController(backend, window, continue_startup=continuation)
    controller.start()
    assert review.continuation_running(backend)
    controller.shutdown()
    finish(app, queued[0])
    assert observed == [True]
    assert not review.continuation_running(backend)
    assert not continuation.called
    window.deleteLater()
