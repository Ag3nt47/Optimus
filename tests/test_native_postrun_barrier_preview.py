"""Blocked follow-ups are explicit reviews, with no fabricated fresh searches."""
import copy
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from optimus.parallel_updates import update_completion_state
from optimus.post_run_fixes import CHANNELS, _prior_installer_barrier
from test_native_post_run_fixes import backend, package, parent, software_report, software_settings, assert_stop_bound_call


DRIVER = {'id': '00000000-0000-0000-0000-000000000001', 'revision': 1, 'title': 'Fixture driver'}


def all_update_settings():
    return software_settings(windows_security_updates_enabled=True,
        windows_security_updates_install_approved=True, windows_security_update_agreements_accepted=True,
        driver_updates_enabled=True, driver_policy='install_approved', driver_changes_approved=True,
        driver_update_agreements_accepted=True, driver_approved_updates=[DRIVER])


def source_report(settings, **software_changes):
    return parent(settings, security=['enable_firewall'],
        software=software_report(**software_changes),
        windows={'scan': {'updates': [{'id': 'Fixture.WindowsSecurity'}]}},
        drivers={'scan': {'updates': [DRIVER]}})


@pytest.mark.parametrize('old', [
    {'outcomeKnown': False, 'running': True},
    {'restartNeeded': True},
    {'installation_blocked': True, 'blocked_by_prior_installer': True,
     'stop_reason': 'Fixture previous driver installer remains unresolved.'},
])
def test_known_prior_barrier_preview_is_pure_manual_for_updates_and_keeps_independent_security(tmp_path, old):
    settings = all_update_settings()
    source = source_report(settings, **old)
    service = backend(tmp_path, settings, source)
    before = copy.deepcopy(source)
    shown = service.available_fixes(source, settings)
    assert [row['id'] for row in shown['actions']] == ['enable_firewall']
    manual = {row['id']: row for row in shown['manual_items']}
    assert set(manual) == set(CHANNELS)
    reason = _prior_installer_barrier(service, source)
    assert reason and all(row['reason'] == reason for row in manual.values())
    assert source == before and list(tmp_path.iterdir()) == []
    for name in ('preferences', 'security_status', 'audit', 'updates_scan', 'update_app_unattended',
                 'windows_security_updates', 'driver_updates_scan', 'apply_security_recommendation'):
        getattr(service, name).assert_not_called()


def test_execution_of_known_blocked_plan_applies_security_only_without_pretending_updates_were_attempted(tmp_path):
    settings = all_update_settings()
    source = source_report(settings, outcomeKnown=False, running=True)
    before = copy.deepcopy(source)
    service = backend(tmp_path, settings, source)
    result = service.apply_available_fixes(source, settings)
    assert_stop_bound_call(service, service.apply_security_recommendation, 'enable_firewall')
    assert result['counts']['completed'] == 1 and result['counts']['deferred'] == 0
    assert {row['id'] for row in result['manual_items']} == set(CHANNELS)
    assert not any(row.get('action_id') in CHANNELS for row in result['stages'])
    assert source == before
    for name in ('updates_scan', 'update_app_unattended', 'windows_security_updates', 'driver_updates_scan'):
        getattr(service, name).assert_not_called()
    assert result['final_verification']['counts']['needs_review'] >= 3


@pytest.mark.parametrize('channel', list(CHANNELS))
@pytest.mark.parametrize('fresh_restart', [True, None])
def test_fresh_restart_readiness_keeps_channel_specific_receipts_and_scan_labels(tmp_path, channel, fresh_restart):
    settings = all_update_settings()
    outcome = {'scan': {'updates': [package()]}, 'items': [], 'failed_items': 0}
    # Historical source coverage is evidence from the parent, never this run.
    scan_key = {'software_updates': 'app_scan', 'driver_updates': 'driver_scan'}.get(channel)
    if scan_key:
        outcome[scan_key] = {'schema': 1, 'complete': True, 'status': 'completed', 'offers_count': 777}
    source = parent(settings, **{
        {'software_updates': 'software', 'windows_security_updates': 'windows', 'driver_updates': 'drivers'}[channel]: outcome})
    service = backend(tmp_path, settings, source)
    shown = service.available_fixes(source, settings)
    assert [row['id'] for row in shown['actions']] == [channel]
    service.security_status.return_value['reboot_required'] = fresh_restart
    result = service.apply_available_fixes(source, settings)
    stage = next(row for row in result['stages'] if row.get('action_id') == channel)
    receipt = stage['result']
    if channel == 'software_updates' and fresh_restart is True:
        assert stage['action_status'] == 'completed' and result['counts']['deferred'] == 0
        service.updates_scan.assert_called_once()
        service.update_app_unattended.assert_called_once()
        service.windows_security_updates.assert_not_called()
        service.driver_updates_scan.assert_not_called()
        assert receipt['app_scan']['complete'] is True and receipt['app_scan']['offers_count'] == 1
        assert source['stages'][0]['result']['app_scan']['offers_count'] == 777
        saved = json.loads(Path(result['log_path']).read_text(encoding='utf-8'))
        assert next(row['result'] for row in saved['stages'] if row.get('action_id') == channel) == receipt
        return
    assert stage['action_status'] == 'deferred' and result['counts']['deferred'] == 1
    assert receipt['installer_started'] is False and receipt['outcomeKnown'] is True and receipt['running'] is False
    assert receipt['installation_blocked'] is True and receipt['blocked_by_prior_installer'] is False
    assert receipt['stop_reason'] == receipt['installation_block_reason'] == result['stop_reason']
    assert 'restart' in receipt['stop_reason'].lower() and receipt['items'] == []
    assert 'scan' not in receipt
    if scan_key:
        assert receipt[scan_key]['status'] == 'not_started' and receipt[scan_key]['complete'] is False
        state = update_completion_state(receipt)
        assert state['scan_label'] == 'Scan not started' and state['scan_status'] == 'not_started'
        assert state['installation_blocked'] is True
        assert '777' not in state['description']
    saved = json.loads(Path(result['log_path']).read_text(encoding='utf-8'))
    assert next(row['result'] for row in saved['stages'] if row.get('action_id') == channel) == receipt
    for name in ('updates_scan', 'update_app_unattended', 'windows_security_updates', 'driver_updates_scan'):
        getattr(service, name).assert_not_called()


def test_new_unknown_app_outcome_keeps_later_channels_unsearched_and_block_reason_saved(tmp_path):
    settings = all_update_settings()
    source = source_report(settings)
    service = backend(tmp_path, settings, source)
    service.update_app_unattended.return_value = {'exitCode': None,
        'installer_started': True, 'outcomeKnown': False, 'running': True}
    result = service.apply_available_fixes(source, settings)
    assert result['counts']['deferred'] == 2
    later = [row for row in result['stages'] if row.get('action_id') in ('windows_security_updates', 'driver_updates')]
    assert len(later) == 2
    for row in later:
        receipt = row['result']
        assert receipt['installation_blocked'] is True and receipt['installer_started'] is False
        assert receipt['outcomeKnown'] is True and receipt['running'] is False
        assert receipt['stop_reason'] == result['stop_reason'] and 'uncertain' in receipt['stop_reason'].lower()
        assert 'scan' not in receipt
    service.windows_security_updates.assert_not_called()
    service.driver_updates_scan.assert_not_called()


def app_batch_refusal(*, prior_completed=False):
    refusal = {'status': 'blocked', 'requiresReview': True, 'failure_scope': 'app_batch',
               'failureKind': 'manager_unavailable', 'installer_started': False,
               'outcomeKnown': True, 'running': False}
    items = [{'id': 'Fixture.One', 'status': 'failed', 'result': refusal}]
    if prior_completed:
        items.insert(0, {'id': 'Fixture.Before', 'status': 'completed', 'result': {
            'exitCode': 0, 'installer_started': True, 'outcomeKnown': True, 'running': False}})
    return software_report(items=items, failed_items=1, installer_started=prior_completed,
        outcomeKnown=True, running=False, stop_reason='The application manager became unavailable before launch.',
        deferred_ids=['Fixture.Untried'])


def test_prior_app_only_no_launch_defers_its_retry_but_not_unrelated_channels(tmp_path):
    settings = all_update_settings()
    source = source_report(settings, **app_batch_refusal())
    service = backend(tmp_path, settings, source)
    service.is_admin = Mock(return_value=True)
    preview = service.available_fixes(source, settings)
    assert _prior_installer_barrier(service, source) == ''
    assert {row['id'] for row in preview['actions']} == {'enable_firewall', 'windows_security_updates', 'driver_updates'}
    assert {row['id'] for row in preview['manual_items']} == {'software_updates'}
    result = service.apply_available_fixes(source, settings)
    assert result['counts']['deferred'] == 0
    service.updates_scan.assert_not_called()
    service.update_app_unattended.assert_not_called()
    service.windows_security_updates.assert_called_once()
    service.driver_updates_scan.assert_called_once()


def test_live_app_batch_preflight_failure_continues_after_known_prior_app_exit(tmp_path, monkeypatch):
    settings = all_update_settings()
    source = source_report(settings)
    service = backend(tmp_path, settings, source)
    service.is_admin = Mock(return_value=True)
    apps = Mock(return_value=app_batch_refusal(prior_completed=True))
    monkeypatch.setattr('optimus.automated_software.run_software', apps)
    result = service.apply_available_fixes(source, settings)
    apps.assert_called_once()
    assert result['counts']['failed'] == 1 and result['counts']['deferred'] == 0
    service.windows_security_updates.assert_called_once()
    service.driver_updates_scan.assert_called_once()


@pytest.mark.parametrize('contradiction', [
    {'running': True}, {'outcomeKnown': False}, {'restartNeeded': True},
    {'may_continue': True}, {'failureKind': 'security_policy'}, {'exitCode': 0x8A150109},
])
def test_nested_shared_or_unresolved_evidence_overrules_app_only_preflight_scope(tmp_path, contradiction):
    settings = all_update_settings()
    outcome = app_batch_refusal(prior_completed=True)
    outcome['items'][0]['result'].update(contradiction)
    source = source_report(settings, **outcome)
    service = backend(tmp_path, settings, source)
    assert _prior_installer_barrier(service, source)
    assert [row['id'] for row in service.available_fixes(source, settings)['actions']] == ['enable_firewall']


@pytest.mark.parametrize('current_restart', [False, True, None])
def test_old_windows_restart_snapshot_uses_fresh_execution_readiness(tmp_path, current_restart):
    settings = all_update_settings()
    source = source_report(settings)
    source['security_review'].update(reboot_required=True, recommendations=[])
    before = copy.deepcopy(source)
    service = backend(tmp_path, settings, source)
    service.is_admin = Mock(return_value=True)
    service.security_status.return_value['reboot_required'] = current_restart

    assert _prior_installer_barrier(service, source) == ''
    preview = service.available_fixes(source, settings)
    assert {row['id'] for row in preview['actions']} == set(CHANNELS)
    service.security_status.assert_not_called()
    assert source == before

    result = service.apply_available_fixes(source, settings)
    if current_restart in (False, True):
        service.updates_scan.assert_called_once()
        service.update_app_unattended.assert_called_once()
        assert not service.update_app_unattended.call_args.kwargs.get('compatibility_mode', False)
    if current_restart is False:
        service.windows_security_updates.assert_called_once()
        service.driver_updates_scan.assert_called_once()
        assert result['counts']['deferred'] == 0
    else:
        assert result['counts']['deferred'] == (2 if current_restart is True else 3)
        for name in (('windows_security_updates', 'driver_updates_scan') if current_restart is True else
                     ('updates_scan', 'update_app_unattended', 'windows_security_updates', 'driver_updates_scan')):
            getattr(service, name).assert_not_called()
        for row in result['stages']:
            if row.get('action_id') in CHANNELS and row['action_status'] == 'deferred':
                assert row['result']['installer_started'] is False
                assert row['result']['outcomeKnown'] is True
                assert row['result']['running'] is False
    assert source == before


def test_known_pending_restart_still_defers_forced_compatibility_apps(tmp_path):
    settings = all_update_settings()
    settings['update_compatibility_mode_enabled'] = True
    source = source_report(settings)
    service = backend(tmp_path, settings, source)
    service.security_status.return_value['reboot_required'] = True
    result = service.apply_available_fixes(source, settings)
    assert result['counts']['deferred'] == 3
    for name in ('updates_scan', 'update_app_unattended', 'windows_security_updates', 'driver_updates_scan'):
        getattr(service, name).assert_not_called()
    app = next(row for row in result['stages'] if row.get('action_id') == 'software_updates')
    assert 'forced compatibility' in app['result']['reason']


def test_known_pending_restart_keeps_windows_app_protected_and_preferences_unchanged(tmp_path):
    from optimus.app_removal_protection import WINDOWS_APP_FAMILY, WINDOWS_APP_NAME, WINDOWS_APP_STORE_ID
    settings = software_settings(software_update_policy='all_supported', software_update_all_approved=True)
    source = parent(settings, software=software_report())
    before = copy.deepcopy(settings)
    service = backend(tmp_path, settings, source)
    service.security_status.return_value['reboot_required'] = True
    service.updates_scan.return_value['updates'] = [package(), *[
        package(identity) for identity in ('Microsoft.WindowsApp', WINDOWS_APP_FAMILY, WINDOWS_APP_NAME, WINDOWS_APP_STORE_ID)]]
    result = service.apply_available_fixes(source, settings)
    service.update_app_unattended.assert_called_once()
    assert service.update_app_unattended.call_args.args == ('Fixture.One',)
    assert not service.update_app_unattended.call_args.kwargs.get('compatibility_mode', False)
    assert settings == before and service.preferences.return_value == before
    assert result['installer_readiness']['reboot_required'] is True
    assert result['counts']['completed'] == 1


@pytest.mark.parametrize('fresh_restart', [False, True, None])
def test_real_scan_only_wua_restart_observation_uses_fresh_channel_readiness(tmp_path, fresh_restart):
    from optimus.security_updates import SecurityUpdates
    from test_security_updates import scan
    settings = all_update_settings()
    runner = Mock(return_value=scan(reboot_required=True))
    observation = SecurityUpdates(tmp_path / 'scan-only', runner=runner).run(settings)
    assert observation['review_only'] is True and observation['items'] == [] and observation['failed_items'] == 0
    runner.assert_called_once()
    assert runner.call_args.args[0] == 'scan'
    source = parent(settings, software=software_report(), windows=observation, drivers={'scan': {'updates': [DRIVER]}})
    before = copy.deepcopy(source)
    service = backend(tmp_path, settings, source)
    service.is_admin = Mock(return_value=True)
    service.security_status.return_value['reboot_required'] = fresh_restart
    assert _prior_installer_barrier(service, source) == ''
    result = service.apply_available_fixes(source, settings)
    if fresh_restart is None:
        service.updates_scan.assert_not_called()
        service.update_app_unattended.assert_not_called()
    else:
        service.updates_scan.assert_called_once()
        service.update_app_unattended.assert_called_once()
    if fresh_restart is False:
        service.windows_security_updates.assert_called_once()
        service.driver_updates_scan.assert_called_once()
        assert result['counts']['deferred'] == 0
    else:
        service.windows_security_updates.assert_not_called()
        service.driver_updates_scan.assert_not_called()
        assert result['counts']['deferred'] == (2 if fresh_restart is True else 3)
    assert source == before


@pytest.mark.parametrize('changes', [
    {'review_only': False}, {'status': 'installing', 'current_update': DRIVER},
    {'installer_started': True}, {'outcomeKnown': False}, {'running': True},
    {'uncertain': True}, {'requiresReview': True}, {'failed_items': 1}, {'reboot_required': True},
    {'items': [{'id': 'Fixture.Update', 'result': {'reboot_required': True, 'outcomeKnown': True, 'running': False}}]},
])
def test_scan_observation_exception_cannot_hide_real_or_unknown_prior_installer(tmp_path, changes):
    from optimus.security_updates import SecurityUpdates
    from test_security_updates import scan
    settings = all_update_settings()
    observation = SecurityUpdates(tmp_path / 'scan-only', runner=Mock(return_value=scan(reboot_required=True))).run(settings)
    observation.update(copy.deepcopy(changes))
    source = parent(settings, software=software_report(), windows=observation)
    service = backend(tmp_path, settings, source)
    service.security_status.return_value['reboot_required'] = True
    assert _prior_installer_barrier(service, source)
    result = service.apply_available_fixes(source, settings)
    assert not any(stage.get('action_id') in CHANNELS for stage in result['stages'])
    service.updates_scan.assert_not_called()
    service.update_app_unattended.assert_not_called()


@pytest.mark.parametrize('outcome', [
    {'exitCode': 3010, 'restartNeeded': True, 'installer_started': True, 'outcomeKnown': True, 'running': False},
    {'exitCode': None, 'installer_started': True, 'outcomeKnown': False, 'running': True},
    {'exitCode': None, 'skipped': True, 'requiresReview': True, 'failure_scope': 'shared',
     'installer_started': False, 'outcomeKnown': True, 'running': False, 'note': 'Fixture installer is busy.'},
])
def test_pending_windows_restart_exception_cannot_clear_actual_app_installer_barriers(tmp_path, outcome):
    settings = all_update_settings()
    service = backend(tmp_path, settings, source_report(settings))
    service.security_status.return_value['reboot_required'] = True
    service.update_app_unattended.return_value = outcome
    result = service.apply_available_fixes(service.workflow.last_report, settings)
    service.update_app_unattended.assert_called_once()
    service.windows_security_updates.assert_not_called()
    service.driver_updates_scan.assert_not_called()
    assert result['counts']['deferred'] >= 2
    assert result.get('stop_reason')


def test_native_restart_snapshot_retains_existing_barrier(tmp_path):
    settings = all_update_settings()
    source = source_report(settings)
    source['security_review']['reboot_required'] = True
    service = backend(tmp_path, settings, source, native=True)
    assert 'pending restart' in _prior_installer_barrier(service, source).lower()
    service.security_status.assert_not_called()
