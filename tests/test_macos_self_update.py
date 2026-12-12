from pathlib import Path

from optimus import macos_self_update


def test_bundle_detection():
    assert macos_self_update.current_bundle('/Users/x/Applications/Optimus.app/Contents/MacOS/Optimus') == \
        Path('/Users/x/Applications/Optimus.app').resolve()
    assert macos_self_update.current_bundle('/usr/bin/python3') is None


def test_unsupported_outside_a_frozen_mac_bundle():
    assert not macos_self_update.supported(system='win32', frozen=True)
    assert not macos_self_update.supported(system='darwin', frozen=False)
    assert not macos_self_update.supported(system='darwin', frozen=True, executable='/usr/bin/python3')
