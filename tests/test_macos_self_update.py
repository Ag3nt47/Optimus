import os
from pathlib import Path
import subprocess

import pytest

from optimus import macos_self_update


def test_bundle_detection():
    assert macos_self_update.current_bundle('/Users/x/Applications/Optimus.app/Contents/MacOS/Optimus') == \
        Path('/Users/x/Applications/Optimus.app').resolve()
    assert macos_self_update.current_bundle('/usr/bin/python3') is None


def test_unsupported_outside_a_frozen_mac_bundle():
    assert not macos_self_update.supported(system='win32', frozen=True)
    assert not macos_self_update.supported(system='darwin', frozen=False)
    assert not macos_self_update.supported(system='darwin', frozen=True, executable='/usr/bin/python3')


def _bundle(path, version):
    contents = path / 'Contents'
    contents.mkdir(parents=True)
    (contents / 'version').write_text(version, encoding='utf-8')
    return path


def _helper_fixture(tmp_path, *, copy_succeeds=True, fail_open_version=''):
    if os.name == 'nt':
        pytest.skip('The macOS updater helper fixture requires POSIX /bin/sh.')
    commands = tmp_path / 'commands'
    commands.mkdir()
    ditto = commands / 'ditto'
    ditto.write_text('#!/bin/sh\n' + ('cp -R "$1" "$2"\n' if copy_succeeds else 'exit 1\n'), encoding='utf-8')
    ditto.chmod(0o700)
    opener = commands / 'open'
    opener.write_text(
        '#!/bin/sh\n'
        'version="$(cat "$1/Contents/version")"\n'
        'printf "%s\\n" "$version" >> "$OPEN_LOG"\n'
        '[ "$version" = "$FAIL_OPEN_VERSION" ] && exit 1\n'
        'exit 0\n', encoding='utf-8')
    opener.chmod(0o700)
    folder = tmp_path / 'staging'
    new = _bundle(folder / 'payload' / 'Optimus.app', 'new')
    target = _bundle(tmp_path / 'installed' / 'Optimus.app', 'old')
    script = folder / 'apply-update.sh'
    script.write_text(macos_self_update._HELPER.replace('/usr/bin/ditto', str(ditto))
                      .replace('/usr/bin/xattr', '/usr/bin/true')
                      .replace('/usr/bin/open', str(opener)), encoding='utf-8')
    script.chmod(0o700)
    log = tmp_path / 'open.log'
    environment = {**os.environ, 'OPEN_LOG': str(log), 'FAIL_OPEN_VERSION': fail_open_version}
    result = subprocess.run(['/bin/sh', str(script), '2147483647', str(target), str(new), str(folder)],
                            env=environment, capture_output=True, text=True, timeout=10)
    return result, target, Path(str(target) + '.previous-update'), folder, log


def test_helper_keeps_backup_until_replacement_relaunches(tmp_path):
    result, target, backup, folder, log = _helper_fixture(tmp_path)
    assert result.returncode == 0
    assert (target / 'Contents' / 'version').read_text(encoding='utf-8') == 'new'
    assert log.read_text(encoding='utf-8').splitlines() == ['new']
    assert not backup.exists() and not folder.exists()


def test_helper_restores_and_relaunches_old_bundle_when_copy_fails(tmp_path):
    result, target, backup, folder, log = _helper_fixture(tmp_path, copy_succeeds=False)
    assert result.returncode == 1
    assert (target / 'Contents' / 'version').read_text(encoding='utf-8') == 'old'
    assert log.read_text(encoding='utf-8').splitlines() == ['old']
    assert not backup.exists() and not folder.exists()


def test_helper_restores_and_relaunches_old_bundle_when_new_bundle_will_not_open(tmp_path):
    result, target, backup, folder, log = _helper_fixture(tmp_path, fail_open_version='new')
    assert result.returncode == 1
    assert (target / 'Contents' / 'version').read_text(encoding='utf-8') == 'old'
    assert log.read_text(encoding='utf-8').splitlines() == ['new', 'old']
    assert not backup.exists() and not folder.exists()
