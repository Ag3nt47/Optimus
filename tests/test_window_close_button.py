"""The main window's X close control and its confirmed force-quit fallback."""
from __future__ import annotations
from types import SimpleNamespace
import pytest
from PySide6.QtWidgets import QApplication
import optimus.ui as ui
from optimus.ui import OptimusWindow


@pytest.fixture(scope='module')
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setenv('OPTIMUS_REDUCE_MOTION', '1')
    value = OptimusWindow(SimpleNamespace(data_dir=tmp_path, preferences=lambda: {}))
    yield value
    value._quitting = True
    value.shutdown()
    value.close()
    value.deleteLater()
    qapp.processEvents()


def test_close_button_quits_when_nothing_blocks(window, monkeypatch):
    calls = []
    monkeypatch.setattr(window, 'quit_application', lambda: calls.append('quit') or True)
    monkeypatch.setattr(window, 'offer_force_quit', lambda: calls.append('offer'))
    window.close_button.click()
    assert calls == ['quit']


def test_refused_close_offers_force_quit_and_honours_keep_waiting(window, qapp, monkeypatch):
    monkeypatch.setattr(window, 'quit_application', lambda: False)
    asked, forced = [], []
    monkeypatch.setattr(ui, 'ask_yes_no', lambda *args, **kwargs: asked.append(args[1]) or False)
    monkeypatch.setattr(window, 'force_quit', lambda: forced.append(True))
    assert window.request_window_close() is False
    window._prompt_force_quit_if_still_open()
    assert asked == ['Force quit Optimus?']
    assert forced == []


def test_confirmed_force_quit_runs(window, monkeypatch):
    monkeypatch.setattr(window, 'quit_application', lambda: False)
    monkeypatch.setattr(ui, 'ask_yes_no', lambda *args, **kwargs: True)
    forced = []
    monkeypatch.setattr(window, 'force_quit', lambda: forced.append(True))
    window.request_window_close()
    window._prompt_force_quit_if_still_open()
    assert forced == [True]


def test_no_prompt_once_quitting(window, monkeypatch):
    asked = []
    monkeypatch.setattr(ui, 'ask_yes_no', lambda *args, **kwargs: asked.append(True) or True)
    window._quitting = True
    assert window._prompt_force_quit_if_still_open() is False
    assert asked == []


def test_force_quit_arms_watchdog_and_quits(window, qapp, monkeypatch):
    exits, quits = [], []
    monkeypatch.setattr(ui.os, '_exit', lambda code: exits.append(code))
    fake_app = SimpleNamespace(quit=lambda: quits.append(True))
    monkeypatch.setattr(ui, 'QApplication', SimpleNamespace(instance=lambda: fake_app))
    assert window.force_quit(grace_seconds=0.05) is True
    assert window._quitting and window._cancel.is_set()
    assert quits == [True]
    window._force_quit_watchdog.join(2)
    assert exits == [0]


def test_second_refused_window_close_schedules_force_quit_prompt(window, monkeypatch):
    monkeypatch.setattr(window, 'quit_application', lambda: False)
    scheduled = []
    monkeypatch.setattr(ui.QTimer, 'singleShot', staticmethod(lambda delay, callback: scheduled.append(callback)))
    window.busy = True
    monkeypatch.setattr(window, 'request_safe_stop', lambda: True)
    window.close()
    assert scheduled == []  # The first close while busy is the normal safe stop.
    window.close()
    assert scheduled == [window._prompt_force_quit_if_still_open]
    window.busy = False
