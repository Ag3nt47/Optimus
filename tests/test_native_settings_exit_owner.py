"""Native Settings exit and restart must reach the main window (task #35)."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from optimus.native_ui import NativeSettingsWindow
from optimus.ui import DetailedSettingsWindow


@pytest.mark.parametrize('method, owner_method', [
    ('quit_application', 'quit_application'),
    ('_restart_as_administrator', 'restart_as_administrator'),
])
def test_native_settings_routes_to_owner_while_busy(method, owner_method):
    # NativeSettingsWindow inherits these and stores its main window as `owner`.
    assert getattr(NativeSettingsWindow, method) is getattr(DetailedSettingsWindow, method)
    owner = Mock()
    getattr(owner, owner_method).return_value = True
    settings = SimpleNamespace(owner=owner, busy=True, _confirm=Mock(return_value=True),
                               close=Mock(), status=Mock())
    result = getattr(DetailedSettingsWindow, method)(settings)
    getattr(owner, owner_method).assert_called_once_with()
    settings.close.assert_not_called()
    assert result is True


def test_explicit_main_window_still_wins_over_owner():
    main, owner = Mock(), Mock()
    main.quit_application.return_value = True
    settings = SimpleNamespace(_main_window=main, owner=owner, busy=True,
                               _confirm=Mock(), close=Mock(), status=Mock())
    assert DetailedSettingsWindow.quit_application(settings) is True
    main.quit_application.assert_called_once_with()
    owner.quit_application.assert_not_called()