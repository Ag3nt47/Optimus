"""Session receipts for completed startup update work, never installer inputs.

Only the same backend and unchanged validated choices can reuse a receipt. The
original result stays nested so its old offers and resource counts cannot be
mistaken for work performed by the current maintenance run.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import math
import threading
import time

TTL_SECONDS = 15 * 60
MAX_BYTES = 2 * 1024 * 1024
_CREATION = threading.RLock()
_JOBS = frozenset(('apps', 'drivers'))
_GOOD_STATUSES = frozenset(('completed', 'applied', 'success', 'succeeded', 'verified', 'installed'))
_BAD_FLAGS = frozenset(('cancelled', 'canceled', 'skipped', 'user_skipped', 'skip_requested',
    'uncertain', 'running', 'may_continue', 'scan_may_continue', 'requiresReview',
    'requires_review', 'navigation_cancelled', 'restartNeeded', 'rebootRequired',
    'restart_required', 'reboot_required', 'restartRequired', 'application_restart_required',
    'installation_blocked', 'shared_barrier'))
_EMPTY_FIELDS = frozenset(('error', 'errors', 'warnings', 'deferred', 'deferred_ids',
    'held_ids', 'automatic_update_holds', 'failed_items', 'failed_count', 'skipped_items',
    'skipped_count', 'requires_review_items', 'review_count', 'scan_failed_items',
    'navigation_cancelled_items', 'held_count', 'deferred_count'))


def _json(value):
    """Reject unbounded or non-JSON producer state rather than caching it."""
    try:
        encoded = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
        return encoded if len(encoded.encode('utf-8')) <= MAX_BYTES else None
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        return None


def _complete_driver_coverage(coverage):
    if (type(coverage) is not dict or coverage.get('inventoryComplete') is not True
            or coverage.get('updateScanComplete') is not True
            or coverage.get('inventoryErrors') != [] or type(coverage.get('devices')) is not list
            or type(coverage.get('summary')) is not dict):
        return False
    summary, devices = coverage['summary'], coverage['devices']
    if (type(summary.get('devices')) is not int or summary['devices'] != len(devices)
            or any(type(summary.get(field)) is not int or summary[field] != 0
                   for field in ('deviceProblems', 'missingDriver', 'driverMetadataMissing', 'scanIncomplete'))):
        return False
    for row in devices:
        if (type(row) is not dict or row.get('status') not in ('no_offer', 'offered')
                or row.get('hasProblem') is not False or row.get('missingDriver') is not False
                or row.get('driverMetadataMissing') is not False
                or type(row.get('problemCode')) is not int or row['problemCode'] != 0
                or type(row.get('updateOffers')) is not list
                or bool(row['updateOffers']) != (row['status'] == 'offered')):
            return False
    return all(type(summary.get(field)) is int and summary[field] == expected
               for field, expected in (
                   ('noOffer', sum(row['status'] == 'no_offer' for row in devices)),
                   ('offered', sum(row['status'] == 'offered' for row in devices))))


def _benign_payload_cleanup(part):
    if (type(part.get('schema')) is not int or part['schema'] != 1
            or any(type(part.get(field)) is not int or part[field] != 0
                   for field in ('removed_files', 'removed_bytes'))):
        return False
    if part.get('status') == 'disabled':
        return part.get('requested_enabled') is False
    return (part.get('status') == 'provider_managed' and part.get('supported') is False
            and part.get('ownership') == 'provider_managed')


def _satisfied_presence(part):
    from .software_app_rules import rule_identity
    try:
        rule_identity(part.get('id'), part.get('source'))
    except ValueError:
        return False
    outcome = part.get('result')
    return (part.get('status') == 'already_satisfied'
            and part.get('presence') in ('keep_installed', 'keep_uninstalled')
            and type(outcome) is dict and outcome.get('installer_started') is False
            and outcome.get('outcomeKnown') is True and outcome.get('running') is False
            and ('installer_started' not in part or part['installer_started'] is False))


def _successful_tree(value, *, job):
    pending = [(value, ())]
    nodes = 0
    while pending:
        part, path = pending.pop()
        nodes += 1
        if nodes > 50000 or len(path) > 20:
            return False
        if type(part) is dict:
            for field, item in part.items():
                if type(field) is not str:
                    return False
                if field == 'status' and (type(item) is not str or item not in _GOOD_STATUSES):
                    coverage_status = (job == 'drivers'
                        and path == ('result', 'scan', 'coverage', 'devices', '*')
                        and type(item) is str and item in ('no_offer', 'offered'))
                    cleanup_status = (path == ('result', 'items', '*', 'result', 'payload_cleanup')
                                      and _benign_payload_cleanup(part))
                    presence_status = (job == 'apps' and path == ('result', 'app_presence', 'items', '*')
                                       and _satisfied_presence(part))
                    if not coverage_status and not cleanup_status and not presence_status:
                        return False
                if field in _BAD_FLAGS and item is not False and item is not None:
                    return False
                if field in _EMPTY_FIELDS and item not in (None, False, 0, '', [], {}):
                    return False
                if field in ('outcomeKnown', 'complete', 'completion_verified', 'verified', 'success') and item is not True:
                    return False
                pending.append((item, path + (field,)))
        elif type(part) is list:
            pending.extend((item, path + ('*',)) for item in part)
        elif type(part) not in (str, int, float, bool, type(None)):
            return False
    return True


def _reusable(key, entry):
    if (key not in _JOBS or type(entry) is not dict or entry.get('job') != key
            or entry.get('status') != 'completed' or entry.get('skip_requested')
            or type(entry.get('result')) is not dict):
        return False
    result = entry['result']
    items = result.get('items', [])
    if type(items) is not list or type(result.get('failed_items')) is not int:
        return False
    scan = result.get('scan')
    if type(scan) is not dict:
        return False
    if key == 'drivers' and 'coverage' in scan and not _complete_driver_coverage(scan['coverage']):
        return False
    if not _successful_tree(entry, job=key):
        return False
    if key == 'apps':
        from .update_scan_evidence import app_scan_evidence
        evidence = app_scan_evidence(scan)
        reported = result.get('app_scan')
    else:
        from .driver_coverage import driver_scan_evidence
        evidence = driver_scan_evidence(scan)
        reported = result.get('driver_scan')
    if (evidence.get('complete') is not True or type(reported) is not dict
            or reported.get('complete') is not True or reported.get('status') != 'completed'):
        return False
    offers = scan.get('updates', scan.get('packages'))
    if 'items' not in result and (result.get('review_only') is not True or offers):
        return False
    if result.get('review_only') is True and offers:
        return False
    for item in items:
        if type(item) is not dict or item.get('status') not in ('completed', 'applied'):
            return False
        outcome = item.get('result')
        if (type(outcome) is not dict or outcome.get('outcomeKnown') is not True
                or outcome.get('running') is not False or outcome.get('installer_started') is not True):
            return False
        if key == 'apps':
            if outcome.get('verified') is not True or type(outcome.get('exitCode')) is not int or outcome['exitCode'] != 0:
                return False
        elif any(type(outcome.get(field)) is not int or outcome[field] != expected
                 for field, expected in (('resultCode', 2), ('hresult', 0),
                                         ('aggregateResultCode', 2), ('aggregateHresult', 0))):
            return False
    # Fail closed unless every offered identity has one successful receipt.
    # A selected subset may legitimately leave unapproved offers untouched, but
    # that narrower pass cannot suppress a later complete update check.
    if len(offers) != len(items):
        return False

    def identity(row):
        if type(row) is not dict:
            return None
        identifier = row.get('id', row.get('package_id'))
        if type(identifier) is not str or not identifier:
            return None
        if key == 'apps':
            return identifier.casefold()
        revision = row.get('revision')
        return (identifier.casefold(), revision) if type(revision) is int else None

    offered = [identity(row) for row in offers]
    completed = [identity(row if key == 'apps' else row.get('binding')) for row in items]
    return (None not in offered and None not in completed
            and len(set(offered)) == len(offered) and len(set(completed)) == len(completed)
            and set(offered) == set(completed))


class StartupJobReuse:
    def __init__(self, *, clock=time.monotonic):
        self.clock = clock
        self._lock = threading.RLock()
        self._entries = {}

    def invalidate(self, key=None):
        with self._lock:
            if key is None:
                self._entries.clear()
            else:
                self._entries.pop(key, None)

    def record(self, key, configuration, entry):
        with self._lock:
            self._entries.pop(key, None)
            fingerprint = _json(configuration) if type(configuration) is dict else None
            if fingerprint is None or _json(entry) is None or not _reusable(key, entry):
                return False
            captured = self.clock()
            if type(captured) not in (int, float) or not math.isfinite(captured):
                return False
            self._entries[key] = (fingerprint, captured,
                datetime.now(timezone.utc).isoformat(timespec='seconds'), copy.deepcopy(entry))
            return True

    def get(self, key, configuration):
        with self._lock:
            receipt = self._entries.get(key)
            if receipt is None:
                return None
            fingerprint, captured, completed_at, entry = receipt
            now = self.clock()
            if (type(now) not in (int, float) or not math.isfinite(now)
                    or not 0 <= now - captured < TTL_SECONDS
                    or type(configuration) is not dict or _json(configuration) != fingerprint):
                self._entries.pop(key, None)
                return None
            result = {'status': 'reused', 'startup_reused': True, 'read_only': True,
                    'review_only': True, 'items': [], 'failed_items': 0, 'skipped_items': 0,
                    'installer_started': False, 'outcomeKnown': True, 'running': False,
                    'deleted_bytes': 0, 'deleted_count': 0, 'completed_count': 0,
                    'startup_source': {'job': key, 'scope': 'Current Optimus session',
                                       'completed_at': completed_at,
                                       'age_seconds': round(now - captured, 3),
                                       'maximum_age_seconds': TTL_SECONDS},
                    'startup_result': copy.deepcopy(entry['result']),
                    'note': 'Reused the completed startup check with the same saved choices. '
                            'No new scan or installation ran in this maintenance stage.'}
            evidence_key = 'app_scan' if key == 'apps' else 'driver_scan'
            result[evidence_key] = copy.deepcopy(entry['result'][evidence_key])
            return result


def service(backend, *, create=False):
    with _CREATION:
        value = getattr(backend, '_startup_job_reuse', None)
        if value is None and create:
            value = StartupJobReuse()
            backend._startup_job_reuse = value
        return value
