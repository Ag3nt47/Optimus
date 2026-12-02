"""Startup-to-maintenance reuse uses fixture providers, never live installers."""
import copy
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from optimus import startup_jobs
from optimus.run_review_inventory import invalidate_on_mutation
from optimus.startup_job_reuse import service
from optimus.verification import OutcomeVerification
from optimus.workflow import Preferences
from test_workflow import MockBackend, workflow_module


def configuration(**changes):
    settings = copy.deepcopy(workflow_module.DEFAULTS)
    settings.update({key: False for key in workflow_module.WINDOWS_REMOVAL_KEYS})
    settings.update({key: False for key in settings if key.startswith('privacy_')})
    settings.update(startup_jobs_enabled=True, cleanup_enabled=False, browser_cache_enabled=False,
        driver_updates_enabled=True, software_updates_enabled=True,
        spyware_scan_enabled=False, zero_breach_enabled=False,
        tracker_blocking_enabled=False, craft_updates_enabled=False)
    settings.update(changes)
    return Preferences.validate(settings)


def completed_startup(backend, config):
    backend.update_scan = {'source': 'winget', 'structured': True, 'exitCode': 0, 'updates': []}
    result = startup_jobs.run_startup_jobs(backend, config,
        lease_factory=lambda _: SimpleNamespace(release=lambda: None))
    assert result['status'] == 'completed'
    assert service(backend).get('apps', config) is not None
    assert service(backend).get('drivers', config) is not None
    backend.calls.clear()
    return result


@pytest.mark.parametrize('parallel', [False, True])
def test_startup_success_is_reused_without_a_second_provider_or_installer(tmp_path, parallel):
    backend = MockBackend(tmp_path)
    config = configuration(parallel_app_updates_enabled=parallel)
    startup = completed_startup(backend, config)
    events = []
    with patch('optimus.parallel_updates.record_installer_outcome') as record:
        report = workflow_module.Workflow(backend).run(config, events.append)
    assert record.call_count == 0
    assert not any(call[0] in ('updates_scan', 'driver_updates_scan', 'update_app_unattended')
                   for call in backend.calls)
    reused = [stage for stage in report['stages'] if stage.get('result', {}).get('startup_reused')]
    assert len(reused) == 2
    for stage in reused:
        assert stage['status'] == 'completed'
        assert stage['result']['items'] == []
        assert stage['result']['installer_started'] is False
        key = 'apps' if stage['title'] == 'Review or update configured software' else 'drivers'
        original = next(job['result'] for job in startup['jobs'] if job['job'] == key)
        assert stage['result']['startup_result'] == original
        assert 'worker_log_path' not in stage
    assert len([event for event in events if event.get('startup_reused')]) == 2
    assert not report['worker_resource_totals']


@pytest.mark.parametrize('parallel', [False, True])
def test_a_change_after_planning_forces_fresh_discovery(tmp_path, parallel):
    backend = MockBackend(tmp_path)
    config = configuration(parallel_app_updates_enabled=parallel)
    completed_startup(backend, config)
    backend.audit_callback = lambda: service(backend).invalidate()
    report = workflow_module.Workflow(backend).run(config, lambda _: None)
    assert any(call[0] == 'updates_scan' for call in backend.calls)
    assert any(call[0] == 'driver_updates_scan' for call in backend.calls)
    assert not any(stage.get('result', {}).get('startup_reused') for stage in report['stages'])


@pytest.mark.parametrize('status', ['failed', 'cancelled', 'skipped'])
def test_new_unsuccessful_startup_pass_cannot_reuse_earlier_success(tmp_path, status):
    backend = MockBackend(tmp_path)
    config = configuration()
    completed_startup(backend, config)
    startup_jobs.run_startup_jobs(backend, config,
        lease_factory=lambda _: SimpleNamespace(release=lambda: None),
        job_runner=lambda *args: {'status': status, 'failed_items': int(status == 'failed')})
    assert service(backend).get('apps', config) is None
    assert service(backend).get('drivers', config) is None


def test_mutation_invalidates_startup_receipts_even_when_it_fails(tmp_path):
    backend = MockBackend(tmp_path)
    config = configuration()
    completed_startup(backend, config)

    @invalidate_on_mutation
    def change(_backend):
        assert service(_backend).get('apps', config) is None
        raise RuntimeError('fixture mutation failed')

    with pytest.raises(RuntimeError, match='fixture mutation'):
        change(backend)
    assert service(backend).get('apps', config) is None


def test_reused_result_is_historical_evidence_in_final_verification(tmp_path):
    backend = MockBackend(tmp_path)
    config = configuration()
    completed_startup(backend, config)
    verifier = OutcomeVerification(tmp_path)
    checks = []
    verifier._stage({'title': 'Review or update configured software',
                     'result': copy.deepcopy(service(backend).get('apps', config))}, {}, checks)
    assert len(checks) == 1
    assert checks[0]['status'] == 'not_applicable'
    assert checks[0]['kind'] == 'startup_result_reuse'
