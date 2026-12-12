"""Wait briefly for an internet connection before and between update searches.

At sign-in Optimus can start before Wi-Fi or Ethernet is ready. An update
search that runs then fails with "offline" and previously stopped at a manual
review. These helpers recognise connection failures and wait for the network
so the search can simply run again. They never install or approve anything.
"""
from __future__ import annotations

import socket
import time

# Lower-case fragments seen in offline/DNS/connection failures from mas,
# winget, Windows Update, PowerShell and Python.
_OFFLINE_MARKERS = (
    'internet connection appears to be offline', 'nsurlerrordomain code=-1009', 'no network route',
    'nsurlerrordomain code=-1001', 'nsurlerrordomain code=-1004', 'nsurlerrordomain code=-1005',
    'nsurlerrordomain code=-1003', 'nsurlerrordomain code=-1009', 'nsurlerrordomain code=-1020',
    'network is unreachable', 'network is down', 'no route to host', 'could not resolve host',
    'name or service not known', 'nodename nor servname', 'temporary failure in name resolution',
    'getaddrinfo failed', 'connection refused', 'connection reset', 'connection timed out',
    'timed out', 'no internet', 'not connected to the internet', 'unable to connect to the remote server',
    'the remote name could not be resolved', 'internetopenurl failed', 'winhttp',
    '0x80072ee7', '0x80072efd', '0x80072ee2', '0x80072f8f', '0x8024402c', '0x80244022', '0x8024401c',
    '0x8a15000f', '0x8a150044', 'urlopen error',
)
_PROBES = (('www.apple.com', 443), ('www.microsoft.com', 443), ('github.com', 443))

# Tests set this to 0 so no real network is probed or waited for.
WAIT_SECONDS = 90
RETRIES = 2


def looks_offline(text) -> bool:
    value = str(text or '').casefold()
    return bool(value) and any(marker in value for marker in _OFFLINE_MARKERS)


def result_looks_offline(result) -> bool:
    """A finished search that found nothing because the connection failed."""
    if not isinstance(result, dict) or result.get('installer_started') is True:
        return False
    if result.get('outcomeKnown') is False or result.get('uncertain') is True:
        return False
    texts = [result.get('error'), result.get('stop_reason')]
    for key in ('app_scan', 'driver_scan'):
        evidence = result.get(key)
        if isinstance(evidence, dict):
            if evidence.get('complete') is True:
                return False
            texts.append(evidence.get('summary'))
            for row in evidence.get('errors') or []:
                if isinstance(row, dict):
                    texts.append(row.get('error'))
    return any(looks_offline(text) for text in texts)


def online(timeout=3.0) -> bool:
    for host, port in _PROBES:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except OSError:
            continue
    return False


def wait_for_network(cancel_event=None, *, seconds=None, on_wait=None) -> bool:
    """Return True once online, False on timeout or cancel. Never raises."""
    limit = WAIT_SECONDS if seconds is None else seconds
    if limit <= 0:
        return True
    deadline = time.monotonic() + limit
    announced = False
    while True:
        if cancel_event is not None and cancel_event.is_set():
            return False
        try:
            if online():
                return True
        except Exception:
            return True  # A broken probe must not block the real search.
        if not announced and callable(on_wait):
            announced = True
            try:
                on_wait()
            except Exception:
                pass
        if time.monotonic() >= deadline:
            return False
        if cancel_event is not None and hasattr(cancel_event, 'wait'):
            cancel_event.wait(5)
        else:
            time.sleep(5)
