"""Fresh user checks and exact app mutations replace earlier startup evidence."""
from types import SimpleNamespace

import pytest

from optimus.app_presence import WindowsAppPresence
from optimus.backend import Backend
from optimus.startup_job_reuse import service
from test_app_presence import IDENTITY, apply, backend, settings
from test_startup_job_reuse import configuration, entry


def seed(instance):
    cache = service(instance, create=True)
    choices = configuration()
    for key in ('apps', 'drivers'):
        assert cache.record(key, choices, entry(key))
    return cache, choices


@pytest.mark.parametrize('operation,key', [
    ('updates_scan', 'apps'), ('updates_scan_cancellable', 'apps'),
    ('_driver_updates_scan_raw', 'drivers'), ('driver_updates_scan', 'drivers'),
    ('driver_coverage', 'drivers'),
])
@pytest.mark.parametrize('failure', [False, True])
def test_fresh_scan_invalidates_its_older_startup_result_before_and_after_provider(operation, key, failure):
    instance = Backend.__new__(Backend)
    cache, choices = seed(instance)
    other = 'drivers' if key == 'apps' else 'apps'

    def fresh(*args, **kwargs):
        if args and args[0] == 'driver_device_inventory':
            return {'complete': True, 'devices': [], 'errors': []}
        assert cache.get(key, choices) is None
        assert cache.get(other, choices) is not None
        # Another observer cannot leave an old receipt behind while a fresh
        # provider is running, including when that provider subsequently fails.
        assert cache.record(key, choices, entry(key))
        if failure:
            raise RuntimeError('fixture scan failed')
        return {'source': 'winget', 'structured': True, 'exitCode': 0,
                'resultCode': 2, 'updates': []}

    instance.maintenance = SimpleNamespace(updates_scan=fresh)
    instance.bridge = SimpleNamespace(request=fresh)
    if failure and key == 'apps':
        with pytest.raises(RuntimeError, match='fixture scan failed'):
            getattr(instance, operation)()
    else:
        getattr(instance, operation)()
    assert cache.get(key, choices) is None
    assert cache.get(other, choices) is not None


@pytest.mark.parametrize('mode', ['direct', 'saved_rule'])
@pytest.mark.parametrize('action', ['install', 'uninstall'])
@pytest.mark.parametrize('failure', [False, True])
def test_presence_mutation_invalidates_startup_results_even_after_native_failure(backend, mode, action, failure):
    cache, choices = seed(backend)
    if action == 'uninstall':
        backend.maintenance.installed[IDENTITY] = '1.0'
    if failure:
        backend.maintenance.error = RuntimeError('fixture native failure')
    observed = []

    def native_launch(arguments):
        if arguments[1] not in ('install', 'uninstall'):
            return
        observed.append(arguments[1])
        assert cache.get('apps', choices) is None
        assert cache.get('drivers', choices) is None
        # Exercise finally, including unknown native completion.
        for key in ('apps', 'drivers'):
            assert cache.record(key, choices, entry(key))

    backend.maintenance.on_command = native_launch
    if mode == 'direct':
        provider = WindowsAppPresence(backend)
        provider.execute(provider.inspect(IDENTITY), action)
    else:
        apply(backend, settings(desired='keep_installed' if action == 'install' else 'keep_uninstalled'))
    assert observed == [action]
    assert cache.get('apps', choices) is None
    assert cache.get('drivers', choices) is None


def test_presence_read_only_inspection_and_satisfied_rule_preserve_startup_receipts(backend):
    backend.maintenance.installed[IDENTITY] = '2.0'
    cache, choices = seed(backend)
    WindowsAppPresence(backend).inspect(IDENTITY)
    apply(backend)
    assert not backend.maintenance.actions
    assert cache.get('apps', choices) is not None
    assert cache.get('drivers', choices) is not None
