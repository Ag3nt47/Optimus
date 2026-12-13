import pytest


@pytest.fixture(autouse=True)
def _no_real_network_wait(monkeypatch):
    """Update searches must not probe or wait for the real network in tests."""
    from optimus import network_wait
    monkeypatch.setattr(network_wait, 'WAIT_SECONDS', 0)


@pytest.fixture(autouse=True)
def _never_close_real_apps(request, monkeypatch):
    """Workflow tests must never force close the real processes of the machine
    running them (CI runner, pytest workers, the developer's apps). Only the
    app-closer's own tests, which use fake processes, reach the real function."""
    if request.module.__name__.rsplit('.', 1)[-1] == 'test_app_closer':
        return
    from optimus import app_closer
    monkeypatch.setattr(app_closer, 'close_other_apps', lambda *args, **kwargs: {
        'status': 'skipped', 'skipped': True, 'items': [], 'closed_count': 0, 'failed_items': 0,
        'note': 'Test stub: no real apps are closed in tests.'})


@pytest.fixture(autouse=True)
def _no_update_exit_watchdog(monkeypatch):
    """The Mac update handoff ends a stalled process after two minutes; tests
    must never start that timer in the test runner."""
    from types import SimpleNamespace
    from optimus import self_update_ui
    started = []
    monkeypatch.setattr(self_update_ui, '_exit_if_shutdown_hangs',
                        lambda *args, **kwargs: started.append(True) or SimpleNamespace(cancel=lambda: None))
    return started
