"""Install, verify and run the optional Optimus macOS support package.

On a Mac, Optimus installs the pinned support package (when it is missing or
older than the revision pinned in ``scripts/Get-Optimus-macOS-Support.command``)
and then runs its read-only checks in the background after every launch.

Nothing here runs a script that was not verified: every installed file is
checked against the manifest whose SHA-256 the download command pinned, right
before a script from the package is started. Scripts run as the signed-in
user, never with administrator rights.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

COMMAND_RELATIVE = Path('scripts') / 'Get-Optimus-macOS-Support.command'
AGENT_LABEL = 'io.github.ag3nt47.optimus.macos-support'
_MANIFEST_LINE = re.compile(
    r'(?P<digest>[0-9a-f]{64}) (?P<size>[0-9]{1,7}) (?P<mode>644|755) '
    r'(?P<path>(?:scripts|docs)/[A-Za-z0-9][A-Za-z0-9._-]{0,120}|README\.md|LICENSE)')
_SHELL_ENV = {'PATH': '/usr/bin:/bin:/usr/sbin:/sbin', 'LC_ALL': 'C', 'OPTIMUS_SUPPORT_NO_PAUSE': '1'}


class SupportPackageError(RuntimeError):
    """The support package is missing, unverified or failed to run."""


def support_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / 'Library' / 'Application Support' / 'Optimus' / 'macos-support'


def command_path(source_root) -> Path | None:
    if source_root is None:
        return None
    path = Path(source_root) / COMMAND_RELATIVE
    return path if path.is_file() and not path.is_symlink() else None


def pinned(command: Path) -> dict:
    """The VERSION and MANIFEST_SHA256 the download command pins."""
    text = command.read_text(encoding='utf-8')
    values = {}
    for name in ('VERSION', 'MANIFEST_SHA256', 'COMMIT'):
        match = re.search(rf'^{name}=(\S+)$', text, re.M)
        if match:
            values[name.lower()] = match.group(1)
    return values


def _installed_record(directory: Path) -> dict:
    try:
        lines = (directory / 'installed.txt').read_text(encoding='utf-8').splitlines()
    except OSError:
        return {}
    return dict(line.split('=', 1) for line in lines if '=' in line)


def status(source_root=None, *, home: Path | None = None) -> dict:
    directory = support_dir(home)
    record = _installed_record(directory)
    scripts = directory / 'current' / 'scripts'
    installed = bool(record) and scripts.is_dir()
    value = {'installed': installed, 'version': record.get('version', ''), 'directory': str(directory),
             'scripts': str(scripts), 'matches_pin': None, 'pinned_version': '',
             'schedule': (directory.parents[2] / 'LaunchAgents' / f'{AGENT_LABEL}.plist').is_file()}
    command = command_path(source_root)
    if command is not None:
        pin = pinned(command)
        value['pinned_version'] = pin.get('version', '')
        value['matches_pin'] = installed and record.get('manifest_sha256') == pin.get('manifest_sha256')
    return value


def ensure_installed(source_root, *, home: Path | None = None, timeout: float = 300) -> dict:
    """Install or update the package to the pinned revision. Returns status()."""
    current = status(source_root, home=home)
    if current['installed'] and current['matches_pin'] is not False:
        return dict(current, action='none')
    command = command_path(source_root)
    if command is None:
        if current['installed']:
            return dict(current, action='none')
        raise SupportPackageError('The macOS support download command is not included in this copy of Optimus.')
    env = dict(_SHELL_ENV, HOME=str(home or Path.home()), TMPDIR=os.environ.get('TMPDIR', '/tmp'))
    result = subprocess.run(['/bin/sh', str(command), '--yes'], stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, env=env, timeout=timeout, check=False)
    after = status(source_root, home=home)
    if result.returncode != 0 or not after['installed']:
        detail = (result.stderr or result.stdout or '').strip().splitlines()
        raise SupportPackageError(detail[-1] if detail else 'The macOS support package could not be installed.')
    return dict(after, action='updated' if current['installed'] else 'installed')


def verify_installed(*, home: Path | None = None) -> int:
    """Check every installed file against the pinned manifest. Returns the file count."""
    directory = support_dir(home)
    record = _installed_record(directory)
    manifest = directory / 'manifest.txt'
    try:
        raw = manifest.read_bytes()
    except OSError as error:
        raise SupportPackageError('The support package has no verified manifest; reinstall it.') from error
    if hashlib.sha256(raw).hexdigest() != record.get('manifest_sha256'):
        raise SupportPackageError('The support package manifest does not match its install record.')
    root = (directory / 'current').resolve()
    if not root.is_relative_to(directory.resolve() / 'packs'):
        raise SupportPackageError('The support package folder is not where Optimus installed it.')
    count = 0
    for line in raw.decode('utf-8').splitlines()[1:]:
        match = _MANIFEST_LINE.fullmatch(line)
        if not match:
            raise SupportPackageError('The support package manifest has an unsafe entry.')
        path = root / match['path']
        if path.is_symlink() or not path.is_file():
            raise SupportPackageError(f"{match['path']} is missing from the support package.")
        data = path.read_bytes()
        if len(data) != int(match['size']) or hashlib.sha256(data).hexdigest() != match['digest']:
            raise SupportPackageError(f"{match['path']} was changed after it was installed; reinstall the package.")
        count += 1
    if not count:
        raise SupportPackageError('The support package manifest lists no files.')
    return count


def run_script(name: str, *args: str, home: Path | None = None, timeout: float = 1800) -> subprocess.CompletedProcess:
    """Run one verified script from the installed package."""
    if not re.fullmatch(r'[a-z0-9-]+\.sh', name) or name == 'lib.sh':
        raise SupportPackageError(f'Not a support package script: {name}')
    verify_installed(home=home)
    script = support_dir(home) / 'current' / 'scripts' / name
    if not script.is_file():
        raise SupportPackageError(f'{name} is not part of the installed support package.')
    env = dict(_SHELL_ENV, HOME=str(home or Path.home()), TMPDIR=os.environ.get('TMPDIR', '/tmp'))
    return subprocess.run(['/bin/sh', str(script), *args], stdin=subprocess.DEVNULL, capture_output=True,
                          text=True, env=env, timeout=timeout, check=False)


def read_summary(path: Path) -> dict:
    value = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(value, dict) or value.get('schema') != 1:
        raise SupportPackageError('The Mac check summary is not in a supported format.')
    return value


def latest_summary(*, home: Path | None = None) -> dict | None:
    try:
        return read_summary(support_dir(home) / 'reports' / 'latest' / 'summary.json')
    except (OSError, ValueError, SupportPackageError):
        return None


def run_checks(*, clean: bool = False, home: Path | None = None, timeout: float = 1800) -> dict:
    """Run optimus-autorun.sh and return its summary.json."""
    args = ['--quiet', '--no-notify'] + (['--clean'] if clean else [])
    result = run_script('optimus-autorun.sh', *args, home=home, timeout=timeout)
    if result.returncode == 3:
        raise SupportPackageError('Mac checks are already running.')
    lines = [line for line in result.stdout.splitlines() if line.endswith('summary.json')]
    if result.returncode != 0 or not lines:
        detail = (result.stderr or '').strip().splitlines()
        raise SupportPackageError(detail[-1] if detail else 'The Mac checks did not finish.')
    summary_path = Path(lines[-1])
    if not summary_path.resolve().is_relative_to((support_dir(home) / 'reports').resolve()):
        raise SupportPackageError('The Mac check summary is outside the support package folder.')
    return read_summary(summary_path)


def startup(source_root, *, auto_install: bool = True, home: Path | None = None) -> dict:
    """What Optimus does after launch on a Mac: install/update, then check."""
    if sys.platform != 'darwin' and home is None:
        return {'status': 'unsupported'}
    try:
        state = ensure_installed(source_root, home=home) if auto_install else status(source_root, home=home)
    except (OSError, subprocess.SubprocessError, SupportPackageError) as error:
        return {'status': 'install_failed', 'error': str(error), **status(source_root, home=home)}
    if not state['installed']:
        return {'status': 'not_installed', **state}
    try:
        summary = run_checks(home=home)
    except (OSError, subprocess.SubprocessError, SupportPackageError) as error:
        return {'status': 'checks_failed', 'error': str(error), **state}
    return {'status': 'ok', 'summary': summary, **state}


def describe_kib(kib) -> str:
    value = max(0, int(kib or 0)) * 1024
    for unit, size in (('TB', 1e12), ('GB', 1e9), ('MB', 1e6), ('KB', 1e3)):
        if value >= size:
            return f'{value / size:.1f} {unit}' if unit != 'KB' else f'{value / size:.0f} KB'
    return f'{value} B'


def notice(result: dict) -> tuple[str, str]:
    """(badge text, detail) for the bottom-right notice in the Optimus window."""
    version = result.get('version') or result.get('pinned_version') or ''
    label = f'macOS support package {version} installed'.replace('  ', ' ')
    state = result.get('status')
    if state == 'ok':
        summary = result.get('summary') or {}
        warnings = int(summary.get('warnings') or 0)
        detail = (f"Mac checks: {warnings} warning{'s' if warnings != 1 else ''} · "
                  f"{describe_kib(summary.get('reclaimable_kib'))} can be cleaned")
        return label, detail
    if state == 'checks_failed':
        return label, 'Mac checks did not finish: ' + str(result.get('error', ''))
    if state == 'install_failed':
        if result.get('installed'):
            return label, 'Update not installed: ' + str(result.get('error', ''))
        return 'macOS support package not installed', str(result.get('error', ''))
    if state == 'running':
        return (label if result.get('installed') else 'Installing macOS support package…'), 'Running Mac checks…'
    if state == 'not_installed':
        return 'macOS support package not installed', 'Automatic installation is off.'
    return '', ''
