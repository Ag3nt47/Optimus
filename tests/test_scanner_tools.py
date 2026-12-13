"""Scanner tools update/run only while the virus/spyware scan is on."""
import copy
import json
from unittest.mock import Mock

from optimus import scanner_tools
from optimus.native_backend import parse_malware_scan
from optimus.native_settings import full_native_settings
from optimus.workflow import DEFAULTS, Preferences, full_optimization_settings


def test_scan_is_off_by_default_everywhere():
    assert DEFAULTS['spyware_scan_enabled'] is False
    assert full_optimization_settings()['spyware_scan_enabled'] is False
    assert full_native_settings()['spyware_scan_enabled'] is False


def test_nothing_is_downloaded_when_scanning_is_off():
    backend = Mock()
    result = scanner_tools.update_scanner_tools(backend, {'spyware_scan_enabled': False})
    assert result['skipped'] is True
    backend.zero_breach_update.assert_not_called()
    assert scanner_tools.scan_with_tools(backend, {'spyware_scan_enabled': False})['skipped'] is True
    backend.zero_breach_scan.assert_not_called()


def test_scanner_tools_update_and_scan_when_on():
    backend = Mock()
    backend.zero_breach_update.return_value = {'status': 'updated', 'version': 'v1.2.3'}
    backend.zero_breach_scan.return_value = {'status': 'matches_found'}
    updated = scanner_tools.update_scanner_tools(backend, {'spyware_scan_enabled': True})
    assert updated['status'] == 'completed' and 'Zero Breach' in updated['note']
    scanned = scanner_tools.scan_with_tools(backend, {'spyware_scan_enabled': True})
    assert scanned['requiresReview'] is True and scanned['failed_items'] == 0


def test_failed_update_is_counted_not_raised():
    backend = Mock()
    backend.zero_breach_update.side_effect = OSError('offline')
    result = scanner_tools.update_scanner_tools(backend, {'spyware_scan_enabled': True})
    assert result['failed_items'] == 1 and result['status'] == 'completed_with_errors'


def test_mac_scan_output_is_summarized():
    text = ('  [ok]    Gatekeeper is on\n  [found] x.plist starts a program from an unusual place: /tmp/a\n'
            '  [warn]  Unsigned app: /Applications/A.app\n')
    result = parse_malware_scan(text, 1)
    assert result['status'] == 'threats_found' and result['threats'] and result['warnings']
    assert parse_malware_scan('  [ok] fine\n', 0)['status'] == 'clean'
    assert parse_malware_scan('', 2, 'boom')['failed_items'] == 1


def test_apply_all_fixes_is_turned_on_once_for_older_settings(tmp_path):
    store = Preferences(tmp_path)
    older = copy.deepcopy(DEFAULTS)
    older.pop('apply_all_fixes_added')
    store.path.write_text(json.dumps(older), encoding='utf-8')
    loaded = store.load()
    assert loaded['apply_all_fixes_without_review'] is True and loaded['apply_all_fixes_added'] is True
    # A later opt-out is kept.
    store.save(dict(loaded, apply_all_fixes_without_review=False))
    assert store.load()['apply_all_fixes_without_review'] is False
