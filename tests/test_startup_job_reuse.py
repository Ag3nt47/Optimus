"""Completed startup receipts stay local, bounded, and separate from new work."""
import copy
from types import SimpleNamespace

import pytest

from optimus.driver_coverage import driver_scan_evidence
from optimus.startup_job_reuse import StartupJobReuse, TTL_SECONDS, service
from optimus.update_scan_evidence import app_scan_evidence
from optimus.workflow import DEFAULTS, Preferences


def configuration(**changes):
    return Preferences.validate(dict(copy.deepcopy(DEFAULTS), **changes))


def entry(key='apps', *, installed=False):
    if key == 'apps':
        offers = [{'id': 'Fixture.App', 'source': 'winget', 'version': '1.0', 'available': '2.0'}] if installed else []
        scan = {'source': 'winget', 'structured': True, 'exitCode': 0, 'updates': offers}
        evidence = {'app_scan': app_scan_evidence(scan)}
        outcome = {'exitCode': 0, 'verified': True, 'installer_started': True,
                   'outcomeKnown': True, 'running': False, 'downloaded_bytes': 321}
        status = 'completed'
    else:
        offers = [{'id': '00000000-0000-0000-0000-000000000001', 'revision': 1,
            'title': 'Fixture display driver', 'hardwareId': r'PCI\VEN_1234&DEV_5678',
            'provider': 'Fixture provider', 'driverClass': 'Display',
            'driverDate': '2026-10-01T00:00:00Z', 'canRequestUserInput': False,
            'rebootBehavior': 2, 'eulaAccepted': False}] if installed else []
        scan = {'resultCode': 2, 'updates': offers}
        evidence = {'driver_scan': driver_scan_evidence(scan)}
        outcome = {'resultCode': 2, 'hresult': 0, 'aggregateResultCode': 2,
                   'aggregateHresult': 0, 'installer_started': True,
                   'outcomeKnown': True, 'running': False}
        status = 'applied'
    row = {'status': status, 'result': outcome}
    if installed:
        row.update({'id': offers[0]['id']} if key == 'apps' else {'binding': copy.deepcopy(offers[0])})
    return {'job': key, 'status': 'completed', 'result': dict(evidence, scan=scan,
        items=[row] if installed else [],
        failed_items=0, skipped_items=0, review_only=not installed)}


@pytest.mark.parametrize('key', ['apps', 'drivers'])
@pytest.mark.parametrize('installed', [False, True])
def test_completed_receipt_reuses_same_settings_without_repeating_current_work(key, installed):
    now = [100.0]
    cache = StartupJobReuse(clock=lambda: now[0])
    original, settings = entry(key, installed=installed), configuration()
    assert cache.record(key, settings, original)
    now[0] += 3
    result = cache.get(key, copy.deepcopy(settings))
    assert result['startup_reused'] is True and result['status'] == 'reused'
    assert result['startup_result'] == original['result']
    assert result['startup_source']['age_seconds'] == 3
    assert result['items'] == [] and 'scan' not in result
    assert result['installer_started'] is False and result['running'] is False
    assert result['deleted_bytes'] == result['deleted_count'] == result['completed_count'] == 0
    evidence = 'app_scan' if key == 'apps' else 'driver_scan'
    assert result[evidence] == original['result'][evidence]


def test_settings_changes_expire_receipt_and_do_not_resurrect_when_changed_back():
    cache, settings = StartupJobReuse(), configuration()
    assert cache.record('apps', settings, entry())
    assert cache.get('apps', configuration(cleanup_age_days=14)) is None
    assert cache.get('apps', settings) is None


@pytest.mark.parametrize('age', [-1, TTL_SECONDS, TTL_SECONDS + 1, float('nan')])
def test_expired_or_reversed_clock_never_reuses_prior_receipt(age):
    now = [1000.0]
    cache, settings = StartupJobReuse(clock=lambda: now[0]), configuration()
    assert cache.record('apps', settings, entry())
    now[0] += age
    assert cache.get('apps', settings) is None


def test_producer_and_caller_cannot_mutate_saved_evidence_or_choices():
    cache, settings, original = StartupJobReuse(), configuration(), entry()
    expected = copy.deepcopy(original['result'])
    assert cache.record('apps', settings, original)
    original['result']['scan']['updates'].append({'id': 'Changed'})
    first = cache.get('apps', settings)
    first['startup_result']['scan']['updates'].append({'id': 'Changed again'})
    first['app_scan']['summary'] = 'Changed summary'
    assert cache.get('apps', settings)['startup_result'] == expected
    assert cache.get('apps', settings)['app_scan']['summary'] == expected['app_scan']['summary']


@pytest.mark.parametrize('change', [
    {'status': 'failed'}, {'status': 'skipped'}, {'skip_requested': True},
    {'status': 'needs_review'}, {'result': {}}, {'result': None},
])
def test_later_unsuccessful_entry_removes_previous_success(change):
    cache, settings = StartupJobReuse(), configuration()
    assert cache.record('apps', settings, entry())
    assert not cache.record('apps', settings, dict(entry(), **change))
    assert cache.get('apps', settings) is None


@pytest.mark.parametrize('key', ['apps', 'drivers'])
@pytest.mark.parametrize('change', [
    {'cancelled': True}, {'skipped': True}, {'uncertain': True}, {'outcomeKnown': False},
    {'running': True}, {'requiresReview': True}, {'failed_items': 1}, {'deferred_ids': ['Fixture.App']},
    {'deferred': [{'id': 'Fixture.App'}]}, {'held_count': 1}, {'skipped_items': 1},
    {'restartNeeded': True}, {'reboot_required': True}, {'restartRequired': True},
    {'application_restart_required': True}, {'errors': ['Incomplete']}, {'warnings': ['Partial']},
])
def test_partial_cancelled_held_or_unresolved_result_is_not_reusable(key, change):
    original = entry(key)
    original['result'].update(change)
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
def test_review_mode_with_available_offers_remains_outstanding(key):
    original = entry(key, installed=True)
    original['result'].update(review_only=True, items=[])
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
def test_missing_or_forged_complete_scan_evidence_is_not_reusable(key):
    original = entry(key)
    original['result']['scan'].clear()
    assert not StartupJobReuse().record(key, configuration(), original)
    original = entry(key)
    del original['result']['app_scan' if key == 'apps' else 'driver_scan']
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
@pytest.mark.parametrize('change', [
    {'running': True}, {'outcomeKnown': False}, {'verified': False},
    {'requiresReview': True}, {'status': 'partial'}, {'status': []},
])
def test_nested_installer_result_must_be_complete_and_known(key, change):
    original = entry(key, installed=True)
    original['result']['items'][0]['result'].update(change)
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
@pytest.mark.parametrize('flag', ['reboot_required', 'restartRequired', 'application_restart_required'])
def test_nested_restart_requirements_prevent_reuse(key, flag):
    original = entry(key, installed=True)
    original['result']['items'][0]['result'][flag] = True
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
def test_partial_offer_processing_cannot_claim_completed_update_check(key):
    original = entry(key, installed=True)
    additional = copy.deepcopy(original['result']['scan']['updates'][0])
    additional['id'] = ('Fixture.Other' if key == 'apps'
                        else '00000000-0000-0000-0000-000000000002')
    original['result']['scan']['updates'].append(additional)
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
@pytest.mark.parametrize('mismatch', ['missing', 'different', 'duplicate'])
def test_completed_items_must_cover_distinct_exact_offered_identities(key, mismatch):
    original = entry(key, installed=True)
    row = original['result']['items'][0]
    binding = row if key == 'apps' else row['binding']
    if mismatch == 'missing':
        del binding['id']
    elif mismatch == 'different':
        binding['id'] = 'Fixture.Other' if key == 'apps' else '00000000-0000-0000-0000-000000000002'
    else:
        additional = copy.deepcopy(original['result']['scan']['updates'][0])
        additional['id'] = ('Fixture.Other' if key == 'apps'
                            else '00000000-0000-0000-0000-000000000002')
        original['result']['scan']['updates'].append(additional)
        original['result']['items'].append(copy.deepcopy(row))
    assert not StartupJobReuse().record(key, configuration(), original)


def test_changed_driver_revision_cannot_stand_in_for_original_offer():
    original = entry('drivers', installed=True)
    original['result']['items'][0]['binding']['revision'] += 1
    assert not StartupJobReuse().record('drivers', configuration(), original)


def test_only_supported_jobs_and_bounded_json_results_are_cached():
    cache, settings = StartupJobReuse(), configuration()
    for key in ('defender', 'zero_breach', 'trackers'):
        assert not cache.record(key, settings, entry(key))
    original = entry()
    original['result']['unserializable'] = object()
    assert not cache.record('apps', settings, original)
    original['result']['unserializable'] = 'x' * (2 * 1024 * 1024)
    assert not cache.record('apps', settings, original)


def test_invalidation_can_target_one_job_or_clear_all():
    cache, settings = StartupJobReuse(), configuration()
    for key in ('apps', 'drivers'):
        assert cache.record(key, settings, entry(key))
    cache.invalidate('apps')
    assert cache.get('apps', settings) is None
    assert cache.get('drivers', settings) is not None
    cache.invalidate()
    assert cache.get('drivers', settings) is None


def test_service_is_local_to_backend_and_does_not_read_disk():
    first, second = SimpleNamespace(), SimpleNamespace()
    assert service(first) is None
    created = service(first, create=True)
    assert service(first, create=True) is created
    assert created.record('apps', configuration(), entry())
    assert service(second) is None
    assert service(second, create=True).get('apps', configuration()) is None


def test_real_software_review_producer_empty_scan_without_items_is_reusable(tmp_path):
    from optimus.automated_software import run_software
    from test_workflow import MockBackend

    backend = MockBackend(tmp_path)
    backend.update_scan = {'source': 'winget', 'structured': True, 'exitCode': 0, 'updates': []}
    settings = configuration(software_updates_enabled=True, software_update_policy='review')
    result = run_software(backend, settings)
    assert result['review_only'] is True and 'items' not in result
    cache = StartupJobReuse()
    assert cache.record('apps', settings, {'job': 'apps', 'status': 'completed', 'result': result})
    assert cache.get('apps', settings)['startup_result'] == result
    assert not any(call[0] == 'update_app_unattended' for call in backend.calls)


@pytest.mark.parametrize('review_only', [False, None])
def test_missing_items_is_accepted_only_for_complete_empty_review_scan(review_only):
    original = entry()
    del original['result']['items']
    original['result']['review_only'] = review_only
    assert not StartupJobReuse().record('apps', configuration(), original)


def test_missing_items_cannot_hide_outstanding_review_offers():
    original = entry(installed=True)
    del original['result']['items']
    original['result']['review_only'] = True
    assert not StartupJobReuse().record('apps', configuration(), original)


def covered_driver_entry(tmp_path):
    from optimus.automated_system import run_drivers
    from optimus.driver_coverage import build_driver_coverage
    from test_driver_coverage import device
    from test_workflow import MockBackend

    backend = MockBackend(tmp_path)
    scan = {'resultCode': 2, 'updates': []}
    scan['coverage'] = build_driver_coverage({'complete': True, 'devices': [device()], 'errors': []}, scan)
    backend.driver_result = scan
    settings = configuration(driver_updates_enabled=True, driver_policy='review')
    result = run_drivers(backend, settings)
    return settings, {'job': 'drivers', 'status': 'completed', 'result': result}


def test_real_driver_review_with_complete_no_offer_device_coverage_is_reusable(tmp_path):
    settings, original = covered_driver_entry(tmp_path)
    assert original['result']['scan']['coverage']['devices'][0]['status'] == 'no_offer'
    cache = StartupJobReuse()
    assert cache.record('drivers', settings, original)
    assert cache.get('drivers', settings)['startup_result'] == original['result']


@pytest.mark.parametrize('change', [
    {'inventoryComplete': False}, {'updateScanComplete': False},
    {'inventoryErrors': [{'error': 'Incomplete inventory'}]},
])
def test_driver_coverage_incompleteness_cannot_be_accepted_as_benign_metadata(tmp_path, change):
    settings, original = covered_driver_entry(tmp_path)
    original['result']['scan']['coverage'].update(change)
    assert not StartupJobReuse().record('drivers', settings, original)


@pytest.mark.parametrize('change', [
    {'hasProblem': True}, {'missingDriver': True}, {'driverMetadataMissing': True},
    {'status': 'device_problem'}, {'status': 'scan_incomplete'}, {'status': 'skipped'},
    {'problemCode': 28}, {'status': 'no_offer', 'updateOffers': [{}]},
    {'errors': ['Device inventory error']}, {'cancelled': True},
])
def test_driver_coverage_status_exception_preserves_problem_and_failure_checks(tmp_path, change):
    settings, original = covered_driver_entry(tmp_path)
    original['result']['scan']['coverage']['devices'][0].update(change)
    assert not StartupJobReuse().record('drivers', settings, original)


@pytest.mark.parametrize('status', ['disabled', 'provider_managed'])
def test_actual_optional_payload_cleanup_receipts_allow_verified_app_install(status):
    from optimus.update_payload_lifecycle import retained_receipt

    original = entry(installed=True)
    cleanup = retained_receipt('winget', status != 'disabled', 'Fixture retained provider cache', status=status)
    original['result']['items'][0]['result']['payload_cleanup'] = cleanup
    assert StartupJobReuse().record('apps', configuration(), original)


@pytest.mark.parametrize('change', [
    {'status': 'partial'}, {'status': 'cancelled'}, {'status': 'skipped'},
    {'errors': ['Cleanup was incomplete']}, {'complete': False},
    {'removed_files': 1}, {'removed_bytes': 1}, {'uncertain': True},
])
def test_optional_cleanup_status_exception_cannot_hide_failure_or_mutation(change):
    from optimus.update_payload_lifecycle import retained_receipt

    original = entry(installed=True)
    cleanup = retained_receipt('winget', False, 'Fixture disabled cleanup', status='disabled')
    cleanup.update(change)
    original['result']['items'][0]['result']['payload_cleanup'] = cleanup
    assert not StartupJobReuse().record('apps', configuration(), original)


def test_benign_diagnostic_statuses_outside_their_known_context_still_fail_closed():
    original = entry()
    original['result']['unexpected'] = {'status': 'no_offer'}
    assert not StartupJobReuse().record('apps', configuration(), original)
    original['result']['unexpected'] = {'status': 'disabled', 'schema': 1,
                                      'requested_enabled': False, 'removed_files': 0, 'removed_bytes': 0}
    assert not StartupJobReuse().record('apps', configuration(), original)


def satisfied_presence_row():
    return {'id': 'Fixture.Reader', 'source': 'winget', 'presence': 'keep_installed',
            'status': 'already_satisfied', 'result': {
                'installer_started': False, 'outcomeKnown': True, 'running': False}}


@pytest.mark.parametrize('presence', ['keep_installed', 'keep_uninstalled'])
def test_verified_no_mutation_satisfied_presence_is_reusable(presence):
    original = entry()
    row = satisfied_presence_row()
    row['presence'] = presence
    original['result']['app_presence'] = {'items': [row], 'failed_items': 0,
        'installer_started': False, 'outcomeKnown': True, 'running': False}
    assert StartupJobReuse().record('apps', configuration(), original)


@pytest.mark.parametrize('change', [
    {'id': ''}, {'id': '../Fixture.Reader'}, {'source': 'unknown'}, {'source': 'brew'},
    {'presence': 'keep_current'}, {'status': 'skipped'}, {'status': 'deferred'},
    {'status': 'failed'}, {'requiresReview': True}, {'installer_started': True},
    {'result': {}}, {'result': None}, {'errors': ['Incomplete']},
])
def test_satisfied_presence_exception_requires_exact_row_and_known_no_mutation(change):
    original = entry()
    row = dict(satisfied_presence_row(), **change)
    original['result']['app_presence'] = {'items': [row]}
    assert not StartupJobReuse().record('apps', configuration(), original)


@pytest.mark.parametrize('change', [
    {'installer_started': True}, {'outcomeKnown': False}, {'running': True},
    {'cancelled': True}, {'skipped': True}, {'requiresReview': True}, {'uncertain': True},
    {'status': 'partial'}, {'errors': ['Incomplete']}, {'success': False},
])
def test_satisfied_presence_contradictory_nested_receipt_is_never_reused(change):
    original = entry()
    row = satisfied_presence_row()
    row['result'].update(change)
    original['result']['app_presence'] = {'items': [row]}
    assert not StartupJobReuse().record('apps', configuration(), original)


def test_already_satisfied_status_outside_presence_receipt_remains_rejected():
    original = entry()
    original['result']['unexpected'] = satisfied_presence_row()
    assert not StartupJobReuse().record('apps', configuration(), original)
    original = entry('drivers')
    original['result']['app_presence'] = {'items': [satisfied_presence_row()]}
    assert not StartupJobReuse().record('drivers', configuration(), original)


@pytest.mark.parametrize('key', ['apps', 'drivers'])
def test_explicit_unsuccessful_receipt_is_rejected_even_with_success_exit_code(key):
    original = entry(key, installed=True)
    original['result']['items'][0]['result']['success'] = False
    assert not StartupJobReuse().record(key, configuration(), original)


@pytest.mark.parametrize('desired', ['keep_installed', 'keep_uninstalled'])
def test_real_software_producer_with_already_satisfied_presence_reuses_without_installer(tmp_path, desired):
    from unittest.mock import Mock

    from optimus.automated_software import run_software
    from test_app_presence import FixtureMaintenance, IDENTITY, settings as presence_settings

    saved = configuration(**presence_settings(desired=desired))
    maintenance = FixtureMaintenance()
    if desired == 'keep_installed':
        maintenance.installed[IDENTITY] = '1.0'
    backend = SimpleNamespace(data_dir=tmp_path, system='win32',
        workflow=SimpleNamespace(active=True), maintenance=maintenance,
        preferences=lambda: copy.deepcopy(saved),
        updates_scan=Mock(return_value={'source': 'winget', 'structured': True, 'exitCode': 0, 'updates': []}))
    result = run_software(backend, saved)
    assert result['app_presence']['items'][0]['status'] == 'already_satisfied'
    assert not maintenance.actions
    assert StartupJobReuse().record('apps', saved, {'job': 'apps', 'status': 'completed', 'result': result})
