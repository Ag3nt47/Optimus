"""Optimus installs, verifies and runs the macOS support package after launch."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from optimus import macos_support

ROOT = Path(__file__).resolve().parents[1]
posix_only = pytest.mark.skipif(os.name == 'nt', reason='POSIX shell scripts')

AUTORUN = r'''#!/bin/sh
# Fake runner: records its arguments and writes a summary like the real one.
set -eu
REPORTS="$HOME/Library/Application Support/Optimus/macos-support/reports"
RUN="$REPORTS/20260101-000000-1"
mkdir -p "$RUN"
printf '%s\n' "$*" > "$REPORTS/args.txt"
printf '{"schema":1,"warnings":2,"failed_checks":0,"reclaimable_kib":1536000,"message":"2 warning(s)","report_dir":"%s","checks":[]}\n' "$RUN" > "$RUN/summary.json"
ln -sfn 20260101-000000-1 "$REPORTS/latest"
printf '%s\n' "$RUN/summary.json"
'''


def _install_fake_pack(home: Path, files: dict[str, bytes] | None = None, version='1.1.0') -> str:
    files = files or {'scripts/optimus-autorun.sh': AUTORUN.encode(), 'scripts/lib.sh': b'# lib\n', 'README.md': b'readme\n'}
    support = macos_support.support_dir(home)
    pack = support / 'packs' / f'{version}-abc'
    lines = [f'# optimus-macos-support {version}']
    for path, data in sorted(files.items()):
        target = pack / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        mode = '755' if path.endswith('.sh') and path != 'scripts/lib.sh' else '644'
        target.chmod(int(mode, 8))
        lines.append(f'{hashlib.sha256(data).hexdigest()} {len(data)} {mode} {path}')
    manifest = ('\n'.join(lines) + '\n').encode()
    (support / 'manifest.txt').write_bytes(manifest)
    (support / 'current').symlink_to(Path('packs') / pack.name)
    digest = hashlib.sha256(manifest).hexdigest()
    (support / 'installed.txt').write_text(f'version={version}\nmanifest_sha256={digest}\n', encoding='utf-8')
    return digest


def _source_root(tmp_path: Path, digest: str, version='1.1.0') -> Path:
    source = tmp_path / 'source'
    command = source / macos_support.COMMAND_RELATIVE
    command.parent.mkdir(parents=True)
    text = (ROOT / macos_support.COMMAND_RELATIVE).read_text(encoding='utf-8')
    lines = []
    for line in text.splitlines():
        if line.startswith('MANIFEST_SHA256='):
            line = f'MANIFEST_SHA256={digest}'
        elif line.startswith('VERSION='):
            line = f'VERSION={version}'
        lines.append(line)
    command.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return source


def test_real_command_pins_the_package_optimus_runs() -> None:
    pin = macos_support.pinned(ROOT / macos_support.COMMAND_RELATIVE)
    assert pin['version'] == '1.2.0'
    assert len(pin['manifest_sha256']) == 64 and len(pin['commit']) == 40
    text = (ROOT / macos_support.COMMAND_RELATIVE).read_text(encoding='utf-8')
    # The verified manifest is kept only after every file has verified.
    assert text.index('verify "$STAGE/$path"') < text.index('cp -- "$WORK/manifest" "$SUPPORT/manifest.txt"')


def test_status_reports_missing_package(tmp_path) -> None:
    value = macos_support.status(None, home=tmp_path)
    assert value['installed'] is False and value['matches_pin'] is None
    assert macos_support.notice({'status': 'not_installed', **value})[0] == 'macOS support package not installed'


@posix_only
def test_startup_verifies_then_runs_checks_without_notifications(tmp_path) -> None:
    home = tmp_path / 'home'
    digest = _install_fake_pack(home)
    source = _source_root(tmp_path, digest)
    result = macos_support.startup(source, home=home)
    assert result['status'] == 'ok', result
    assert result['action'] == 'none' and result['matches_pin'] is True
    assert result['summary']['warnings'] == 2
    args = (macos_support.support_dir(home) / 'reports/args.txt').read_text().split()
    assert args == ['--quiet', '--no-notify']
    title, detail = macos_support.notice(result)
    assert title == 'macOS support package 1.1.0 installed'
    assert detail == 'Mac checks: 2 warnings · 1.6 GB can be cleaned'
    assert macos_support.latest_summary(home=home)['reclaimable_kib'] == 1536000


@posix_only
def test_tampered_file_is_never_run(tmp_path) -> None:
    home = tmp_path / 'home'
    digest = _install_fake_pack(home)
    script = macos_support.support_dir(home) / 'current/scripts/optimus-autorun.sh'
    script.write_text('#!/bin/sh\ntouch "$HOME/ran"\n', encoding='utf-8')
    result = macos_support.startup(_source_root(tmp_path, digest), home=home)
    assert result['status'] == 'checks_failed' and 'changed after it was installed' in result['error']
    assert not (home / 'ran').exists()


@posix_only
def test_out_of_date_package_triggers_pinned_install(tmp_path, monkeypatch) -> None:
    home = tmp_path / 'home'
    _install_fake_pack(home)
    source = _source_root(tmp_path, 'f' * 64)
    calls = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return SimpleNamespace(returncode=1, stdout='', stderr='Optimus macOS support: this package is for macOS.')

    monkeypatch.setattr(macos_support.subprocess, 'run', fake_run)
    result = macos_support.startup(source, home=home)
    assert calls and calls[0][1:] == [str(source / macos_support.COMMAND_RELATIVE), '--yes']
    assert result['status'] == 'install_failed' and result['installed'] is True
    title, detail = macos_support.notice(result)
    assert title.endswith('installed') and detail.startswith('Update not installed')


def test_only_package_scripts_can_be_run(tmp_path) -> None:
    for name in ('../evil.sh', 'lib.sh', 'x.py', '/bin/sh'):
        with pytest.raises(macos_support.SupportPackageError):
            macos_support.run_script(name, home=tmp_path)


def test_automatic_install_can_be_turned_off(tmp_path) -> None:
    result = macos_support.startup(None, auto_install=False, home=tmp_path)
    assert result['status'] == 'not_installed'


def test_app_starts_the_package_after_launch_on_macos() -> None:
    app = (ROOT / 'src/optimus/app.py').read_text(encoding='utf-8')
    assert "window.start_macos_support()" in app
    ui = (ROOT / 'src/optimus/ui.py').read_text(encoding='utf-8')
    assert 'MacSupportNotice(self, landing)' in ui and 'Qt.AlignRight | Qt.AlignBottom' in ui


def test_notice_widget_shows_installed_text(tmp_path, monkeypatch) -> None:
    pytest.importorskip('PySide6')
    monkeypatch.setenv('QT_QPA_PLATFORM', os.environ.get('QT_QPA_PLATFORM', 'offscreen'))
    from PySide6.QtWidgets import QApplication, QWidget
    from optimus.widgets.macos_support_notice import MacSupportNotice
    app = QApplication.instance() or QApplication([])
    host = QWidget()
    window = SimpleNamespace(appearance={}, preferences_path=tmp_path / 'ui-settings.json', tray=None,
                             backend=SimpleNamespace(source_root=lambda: None), busy=False)
    notice = MacSupportNotice(window, host)
    assert not notice.isVisibleTo(host)
    notice.show_result({'status': 'ok', 'installed': True, 'version': '1.1.0', 'schedule': False,
                        'summary': {'warnings': 0, 'reclaimable_kib': 2048}})
    assert notice.isVisibleTo(host)
    assert notice.text().startswith('✓ macOS support package 1.1.0 installed')
    assert 'Mac checks: 0 warnings' in notice.text() and notice.deep_clean.isEnabled()
    notice.automatic.setChecked(False)
    assert json.loads((tmp_path / 'ui-settings.json').read_text())['macos_support_auto'] is False
    assert notice.start(install=True) is False  # automatic install off, nothing installed
    assert 'not installed' in notice.text()
    host.deleteLater()
    app.processEvents()
