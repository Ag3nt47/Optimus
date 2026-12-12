import pytest


@pytest.fixture(autouse=True)
def _no_real_network_wait(monkeypatch):
    """Update searches must not probe or wait for the real network in tests."""
    from optimus import network_wait
    monkeypatch.setattr(network_wait, 'WAIT_SECONDS', 0)
