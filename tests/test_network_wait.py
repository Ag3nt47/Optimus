import threading

from optimus import network_wait
from optimus.parallel_updates import NATIVE_SOFTWARE, ParallelAppUpdates


MAS_OFFLINE = ('mas could not read package metadata: Error: Error Domain=NSURLErrorDomain Code=-1009 '
               '"The Internet connection appears to be offline."')


def test_offline_text_is_recognised():
    assert network_wait.looks_offline(MAS_OFFLINE)
    assert network_wait.looks_offline('winget failed: 0x80072EE7 server name could not be resolved')
    assert not network_wait.looks_offline('Package hash mismatch')
    assert not network_wait.looks_offline('')


def test_offline_result_requires_incomplete_search_without_installer():
    offline = {'installer_started': False, 'app_scan': {'complete': False, 'errors': [{'error': MAS_OFFLINE}]}}
    assert network_wait.result_looks_offline(offline)
    assert not network_wait.result_looks_offline(dict(offline, installer_started=True))
    assert not network_wait.result_looks_offline({'app_scan': {'complete': True, 'errors': [{'error': MAS_OFFLINE}]}})
    assert not network_wait.result_looks_offline(dict(offline, outcomeKnown=False))


def test_wait_returns_false_when_cancelled(monkeypatch):
    monkeypatch.setattr(network_wait, 'online', lambda timeout=3.0: False)
    cancel = threading.Event()
    cancel.set()
    assert network_wait.wait_for_network(cancel, seconds=30) is False


class _Mux:
    def __init__(self):
        self.events = []

    def background(self, status, state=None):
        self.events.append((status, state))


def _job(operation):
    job = ParallelAppUpdates.__new__(ParallelAppUpdates)
    job.title = NATIVE_SOFTWARE
    job.operation = operation
    job.record = {'installer_prepared': False}
    job.mux = _Mux()
    job.item_progress = lambda state: None
    job.cancel_event = threading.Event()
    return job


def test_search_retries_after_offline_error(monkeypatch):
    calls = []

    def operation(worker, item):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError(MAS_OFFLINE)
        return {'items': [], 'app_scan': {'complete': True}}

    job = _job(operation)
    assert job._search_with_network_retry(object()) == {'items': [], 'app_scan': {'complete': True}}
    assert len(calls) == 2


def test_search_does_not_retry_other_errors():
    calls = []

    def operation(worker, item):
        calls.append(1)
        raise RuntimeError('Package hash mismatch')

    job = _job(operation)
    try:
        job._search_with_network_retry(object())
    except RuntimeError as error:
        assert 'hash' in str(error)
    assert len(calls) == 1


def test_search_does_not_retry_after_installer_was_prepared():
    calls = []

    def operation(worker, item):
        calls.append(1)
        job.record['installer_prepared'] = True
        raise RuntimeError(MAS_OFFLINE)

    job = _job(operation)
    try:
        job._search_with_network_retry(object())
    except RuntimeError:
        pass
    assert len(calls) == 1


def test_offline_result_is_retried_then_returned_after_limit():
    offline = {'installer_started': False, 'app_scan': {'complete': False, 'errors': [{'error': MAS_OFFLINE}]}}
    calls = []

    def operation(worker, item):
        calls.append(1)
        return dict(offline)

    job = _job(operation)
    assert job._search_with_network_retry(object()) == offline
    assert len(calls) == network_wait.RETRIES + 1
