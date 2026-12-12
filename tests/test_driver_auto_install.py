import copy
import json
from types import SimpleNamespace

import pytest

from optimus import workflow
from optimus.automation import CURRENT_SETUP_VERSION
from optimus.automated_system import validate_driver_apply_approval
from optimus.saved_updates_ui import approved_update_scopes
from optimus.workflow import DEFAULTS, Preferences


def _all_drivers(**extra):
    value = dict(copy.deepcopy(DEFAULTS), setup_version=CURRENT_SETUP_VERSION, driver_updates_enabled=True,
                 driver_policy='install_all', driver_changes_approved=True, driver_update_agreements_accepted=True)
    value.update(extra)
    return value


def test_install_all_is_a_valid_saved_policy_without_device_lists():
    result = Preferences.validate(_all_drivers())
    assert result['driver_policy'] == 'install_all'


def test_install_all_still_requires_agreements():
    with pytest.raises(ValueError):
        Preferences.validate(_all_drivers(driver_update_agreements_accepted=False))


def test_install_all_offers_pass_the_native_boundary_check():
    record = {'approvalMode': 'all', 'id': '6a1f0d2e-3b4c-4d5e-8f90-112233445566', 'revision': 1,
              'title': 'Fixture Audio driver'}
    validate_driver_apply_approval(record, _all_drivers())
    with pytest.raises(ValueError):
        validate_driver_apply_approval(record, _all_drivers(driver_policy='review'))


def test_install_all_counts_as_an_approved_update_scope():
    settings = Preferences.validate(_all_drivers())
    backend = SimpleNamespace(system='win32', preferences=lambda: copy.deepcopy(settings))
    assert approved_update_scopes(backend)[1] is True


def test_existing_windows_settings_turn_on_driver_auto_install_once(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow.sys, 'platform', 'win32')
    saved = dict(copy.deepcopy(DEFAULTS), setup_version=CURRENT_SETUP_VERSION)
    (tmp_path / 'preferences.json').write_text(json.dumps(saved), encoding='utf-8')
    loaded = Preferences(tmp_path).load()
    assert loaded['driver_policy'] == 'install_all' and loaded['driver_updates_enabled'] is True
    assert loaded['driver_auto_install_added'] is True
    # A later choice to turn it off is kept.
    saved.update(driver_auto_install_added=True, driver_updates_enabled=False)
    (tmp_path / 'preferences.json').write_text(json.dumps(saved), encoding='utf-8')
    assert Preferences(tmp_path).load()['driver_updates_enabled'] is False


def test_macos_settings_are_not_changed(tmp_path, monkeypatch):
    monkeypatch.setattr(workflow.sys, 'platform', 'darwin')
    saved = dict(copy.deepcopy(DEFAULTS), setup_version=CURRENT_SETUP_VERSION)
    (tmp_path / 'preferences.json').write_text(json.dumps(saved), encoding='utf-8')
    assert Preferences(tmp_path).load()['driver_policy'] == 'review'


def test_full_preset_alone_never_approves_driver_installs(monkeypatch):
    monkeypatch.setattr(workflow.sys, 'platform', 'win32')
    settings = workflow.full_optimization_settings()
    assert settings['driver_policy'] == 'review' and not settings['driver_changes_approved']
