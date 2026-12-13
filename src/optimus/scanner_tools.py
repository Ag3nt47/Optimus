"""Keep the optional malware-scanner tools current, only while scanning is on.

Optimus's virus/spyware scan is off by default; most people already run their
own security software, and the scan is a backup for those who do not. When
``spyware_scan_enabled`` is on, the update step checks GitHub for each tool
below and downloads/installs a newer release (each tool verifies its own
download against the published SHA-256 before replacing anything), and the
scan step runs the installed tools after the main scan. When scanning is off
nothing is checked, downloaded or run.
"""
from __future__ import annotations

from typing import Any, Callable

UPDATE_STAGE = 'Update scanner tools from GitHub'
SCAN_STAGE = 'Run scanner tools'
SETTING = 'spyware_scan_enabled'

# (key, display name). The backend exposes ``<key>_update`` and ``<key>_scan``.
TOOLS: tuple[tuple[str, str], ...] = (
    ('zero_breach', 'Zero Breach Toolkit'),
)
_UPDATE_FAILED = frozenset(('check_failed', 'update_failed'))
_SCAN_FAILED = frozenset(('error',))


def enabled(settings: Any) -> bool:
    return isinstance(settings, dict) and settings.get(SETTING) is True


def _off() -> dict[str, Any]:
    return {'status': 'skipped', 'skipped': True, 'failed_items': 0, 'tools': [],
            'note': 'Virus/spyware scanning is off, so no scanner tools were checked or downloaded.'}


def _call(backend: Any, name: str, cancel_event: Any, progress_callback: Callable | None) -> Any:
    operation = getattr(backend, name)
    from .item_progress import accepts_progress_callback
    kwargs: dict[str, Any] = {'cancel_event': cancel_event}
    if progress_callback is not None and accepts_progress_callback(operation):
        kwargs['progress_callback'] = progress_callback
    return operation(**kwargs)


def update_scanner_tools(backend: Any, settings: Any, *, cancel_event: Any = None,
                         progress_callback: Callable | None = None) -> dict[str, Any]:
    """Check GitHub for newer scanner tools and install them (scanning on only)."""
    if not enabled(settings):
        return _off()
    rows, failed = [], 0
    for index, (key, label) in enumerate(TOOLS):
        if cancel_event is not None and cancel_event.is_set():
            rows.append({'tool': key, 'name': label, 'status': 'not_changed', 'detail': 'Cancelled.'})
            continue
        if progress_callback is not None:
            progress_callback({'current': index, 'total': len(TOOLS), 'description': 'Checking GitHub for ' + label})
        if not callable(getattr(backend, key + '_update', None)):
            rows.append({'tool': key, 'name': label, 'status': 'unsupported'})
            continue
        try:
            result = _call(backend, key + '_update', cancel_event, progress_callback)
        except Exception as error:  # A tool update never blocks maintenance.
            result = {'status': 'update_failed', 'detail': str(error)[:300]}
        status = result.get('status') if isinstance(result, dict) else 'update_failed'
        failed += status in _UPDATE_FAILED
        rows.append({'tool': key, 'name': label, 'status': status, 'result': result})
    updated = [row['name'] for row in rows if row['status'] == 'updated']
    return {'status': 'completed_with_errors' if failed else 'completed', 'failed_items': failed, 'tools': rows,
            'note': ('Installed newer releases: ' + ', '.join(updated) + '.' if updated
                     else 'Scanner tools are up to date.' if not failed
                     else 'Some scanner tools could not be checked or updated; the installed copies are unchanged.')}


def scan_with_tools(backend: Any, settings: Any, *, cancel_event: Any = None,
                    progress_callback: Callable | None = None) -> dict[str, Any]:
    """Run every installed scanner tool (scanning on only). Report only."""
    if not enabled(settings):
        return _off()
    rows, failed, matches = [], 0, 0
    for key, label in TOOLS:
        if cancel_event is not None and cancel_event.is_set():
            rows.append({'tool': key, 'name': label, 'status': 'not_changed', 'detail': 'Cancelled.'})
            continue
        if not callable(getattr(backend, key + '_scan', None)):
            rows.append({'tool': key, 'name': label, 'status': 'unsupported'})
            continue
        try:
            result = _call(backend, key + '_scan', cancel_event, progress_callback)
        except Exception as error:
            result = {'status': 'error', 'detail': str(error)[:300]}
        status = result.get('status') if isinstance(result, dict) else 'error'
        failed += status in _SCAN_FAILED
        matches += status == 'matches_found'
        rows.append({'tool': key, 'name': label, 'status': status, 'result': result})
    value = {'status': 'completed_with_errors' if failed else 'completed', 'failed_items': failed, 'tools': rows,
             'note': (f'{matches} scanner tool(s) reported matches; review their reports. Nothing was removed.' if matches
                      else 'Scanner tools found no known indicators (not a guarantee of a clean computer).')}
    if matches:
        value['requiresReview'] = True
    return value
