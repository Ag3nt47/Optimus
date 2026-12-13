"""Force-close the signed-in user's other apps before a maintenance run.

When ``close_other_apps_enabled`` is on, Optimus closes every app the
signed-in user is running (Chrome, Steam, chat apps, launchers, sign-in apps
and so on) at the start of an active cleanup, so caches and files are not in
use while they are cleaned.

What is never closed:

* Optimus itself, the process that started it (a terminal, launcher or
  PyInstaller bootloader) and every process Optimus started.
* Angerona (AngeronaSuite), matched by executable, name or command line,
  together with the processes it started.
* Operating-system components: on Windows anything under the Windows folder
  (Explorer, the taskbar, input, audio and driver helpers) and every process
  owned by another account (services, SYSTEM, Defender's engine); on macOS
  anything under /System, /usr, /bin, /sbin, /Library/Apple and the Finder,
  Dock and login window, plus processes of other accounts (root daemons).
* Security software (Microsoft Defender / Windows Security and common
  third-party antivirus and endpoint agents), hardware driver helpers and
  input methods.
* Windows App remote access (protected everywhere in Optimus).

Each process is rechecked (PID, start time and executable) right before it is
ended. Apps are asked to quit first and are killed if they are still running a
few seconds later. A private receipt is written to ``<data>/closed-apps`` so
Change History shows what was closed. Linux is not supported: desktop shells
there run from the same folders as ordinary apps.
"""
from __future__ import annotations

from datetime import datetime, timezone
import ntpath
import os
from pathlib import Path
import posixpath
import sys
import uuid
from typing import Any, Callable, Iterable

import psutil

RECEIPT_FOLDER = 'closed-apps'
STAGE_TITLE = 'Close other running apps'
GRACE_SECONDS = 4.0
KILL_WAIT_SECONDS = 3.0

# Apps that must keep running, matched case-insensitively against the
# executable name, its path or (for script hosts) the command line.
KEEP_NAMES = ('angerona',)

# Security software: Microsoft Defender / Windows Security and common
# third-party antivirus or endpoint agents. Matched against the full path.
SECURITY_MARKERS = (
    'windows defender', 'microsoft defender', 'windows security', 'securityhealth', 'msmpeng', 'mpdefendercoreservice',
    'nissrv', 'smartscreen', 'microsoft.sechealthui', 'malwarebytes', 'norton', 'symantec', 'mcafee', 'avast',
    '\\avg\\', 'avg antivirus', 'bitdefender', 'kaspersky', '\\eset\\', 'eset endpoint', 'eset cyber', 'sophos', 'crowdstrike', 'sentinelone', 'webroot', 'trend micro',
    'trendmicro', 'f-secure', 'panda security', 'avira', 'clamav', 'clamxav', 'intego', 'little snitch',
    'lulu.app', 'blockblock', 'knockknock', 'oversight', 'objective-see', 'jamf', 'microsoft intune',
    'companyportal', 'company portal', 'zscaler', 'cisco secure client', 'cisco anyconnect', 'globalprotect', 'paloalto',
)

# Hardware drivers, input methods and accessibility helpers: closing them can
# break the keyboard, touchpad, audio, display or screen reader.
DRIVER_MARKERS = (
    '\\nvidia corporation\\', '\\amd\\', '\\ati technologies\\', '\\intel\\', '\\realtek\\', '\\synaptics\\',
    '\\elantech\\', '\\elan\\', '\\dolby\\', '\\waves\\', '\\conexant\\', '\\alps\\', '\\driverstore\\',
    '/library/input methods/', '/library/privilegedhelpertools/', '/library/audio/', '/library/extensions/',
    '/library/systemextensions/', '/library/driverextensions/', 'karabiner', 'nvda', 'jaws',
)

WINDOWS_SYSTEM_NAMES = frozenset((
    'explorer.exe', 'dwm.exe', 'csrss.exe', 'winlogon.exe', 'wininit.exe', 'lsass.exe', 'services.exe',
    'smss.exe', 'svchost.exe', 'sihost.exe', 'ctfmon.exe', 'taskhostw.exe', 'fontdrvhost.exe', 'conhost.exe',
    'runtimebroker.exe', 'dllhost.exe', 'searchhost.exe', 'searchapp.exe', 'startmenuexperiencehost.exe',
    'shellexperiencehost.exe', 'textinputhost.exe', 'applicationframehost.exe', 'lockapp.exe', 'audiodg.exe',
    'securityhealthsystray.exe', 'securityhealthservice.exe', 'msmpeng.exe', 'nissrv.exe', 'smartscreen.exe',
    'userinit.exe', 'logonui.exe', 'systemsettings.exe', 'widgets.exe', 'openconsole.exe', 'windowsterminal.exe',
))

MAC_SYSTEM_ROOTS = ('/system/', '/usr/', '/bin/', '/sbin/', '/library/apple/', '/private/var/', '/cores/')
MAC_SYSTEM_NAMES = frozenset((
    'finder', 'dock', 'loginwindow', 'windowserver', 'systemuiserver', 'controlcenter', 'notificationcenter',
    'spotlight', 'launchd', 'terminal', 'iterm2', 'coreservicesuiagent', 'universalaccessd', 'voiceover',
))
_SCRIPT_HOSTS = frozenset(('python', 'python3', 'python.exe', 'pythonw.exe', 'py.exe', 'node', 'node.exe',
                           'powershell.exe', 'pwsh.exe', 'pwsh', 'cmd.exe', 'sh', 'bash', 'zsh', 'wscript.exe',
                           'cscript.exe', 'electron', 'electron.exe'))


def supported(platform: str | None = None) -> bool:
    platform = sys.platform if platform is None else platform
    return platform == 'win32' or platform == 'darwin'


def _safe(action: Callable[[], Any], default: Any = None) -> Any:
    try:
        return action()
    except (psutil.Error, OSError, AttributeError, ValueError):
        return default


def _lower_path(path: str, platform: str) -> str:
    text = str(path or '')
    if platform == 'win32':
        return ntpath.normcase(ntpath.normpath(text)) if text else ''
    return posixpath.normpath(text).casefold() if text else ''


def _windows_root() -> str:
    root = os.environ.get('SystemRoot') or os.environ.get('WINDIR') or 'C:\\Windows'
    return ntpath.normcase(ntpath.normpath(root)) + '\\'


def protection_reason(name: str, exe: str, cmdline: Iterable[str] = (), *, platform: str | None = None) -> str | None:
    """Why a process must keep running, or ``None`` when it may be closed."""
    platform = sys.platform if platform is None else platform
    lowered_name = str(name or '').casefold()
    path = _lower_path(exe, platform)
    command = ' '.join(str(part) for part in (cmdline or ())).casefold()
    if any(marker in lowered_name or marker in path for marker in KEEP_NAMES):
        return 'Angerona is kept running.'
    if lowered_name in _SCRIPT_HOSTS or not path:
        if any(marker in command for marker in KEEP_NAMES):
            return 'Angerona is kept running.'
    if any(marker in path or marker in lowered_name for marker in SECURITY_MARKERS):
        return 'Security software is kept running.'
    spaced = path.replace('/', '\\') if platform == 'win32' else path
    if any(marker in spaced for marker in DRIVER_MARKERS):
        return 'Hardware, input or accessibility helper is kept running.'
    if platform == 'win32':
        from .app_removal_protection import is_windows_app_path
        if is_windows_app_path(exe):
            return 'Windows App remote access is protected.'
        if lowered_name in WINDOWS_SYSTEM_NAMES:
            return 'Windows component is kept running.'
        if not path:
            return 'Executable location unknown; left running.'
        if path.startswith(_windows_root()) or '\\windowsapps\\microsoftwindows.' in path:
            return 'Windows component is kept running.'
    elif platform == 'darwin':
        if lowered_name in MAC_SYSTEM_NAMES:
            return 'macOS component is kept running.'
        if not path:
            return 'Executable location unknown; left running.'
        if path.startswith(MAC_SYSTEM_ROOTS):
            return 'macOS component is kept running.'
    else:
        return 'Closing apps is supported on Windows and macOS only.'
    return None


def _optimus_reason(name: str, exe: str, cmdline: Iterable[str], own_exe: str, platform: str) -> str | None:
    """Keep Optimus's other processes (tray, updater, helpers)."""
    lowered = str(name or '').casefold()
    if lowered in _SCRIPT_HOSTS or lowered.startswith('python'):
        command = ' '.join(str(part) for part in (cmdline or ())).casefold()
        return 'Another Optimus process.' if 'optimus' in command else None
    if 'optimus' in lowered:
        return 'Another Optimus process.'
    return 'Another Optimus process.' if own_exe and _lower_path(exe, platform) == own_exe else None


def _process_tree_ids(processes: dict[int, Any], roots: set[int]) -> set[int]:
    """``roots`` plus every descendant, from a pid -> parent-pid map."""
    children: dict[int, list[int]] = {}
    for pid, ppid in processes.items():
        if ppid is not None:
            children.setdefault(ppid, []).append(pid)
    result, stack = set(), list(roots)
    while stack:
        pid = stack.pop()
        if pid in result:
            continue
        result.add(pid)
        stack.extend(children.get(pid, ()))
    return result


def _ancestors(parents: dict[int, Any], pid: int) -> set[int]:
    result = set()
    current = parents.get(pid)
    while current and current not in result:
        result.add(current)
        current = parents.get(current)
    return result


def plan(*, process_iter: Callable[..., Iterable[Any]] = psutil.process_iter, own_pid: int | None = None,
         platform: str | None = None, username: str | None = None) -> dict[str, Any]:
    """List the apps that would be closed. Changes nothing."""
    platform = sys.platform if platform is None else platform
    own_pid = os.getpid() if own_pid is None else own_pid
    rows, parents = [], {}
    for process in process_iter():
        pid = _safe(lambda: int(process.pid))
        if pid is None:
            continue
        parents[pid] = _safe(process.ppid)
        rows.append((pid, process))
    if username is None:
        username = _safe(lambda: psutil.Process(own_pid).username(), '') or ''
        if not username:
            username = next((_safe(p.username, '') for pid, p in rows if pid == own_pid), '') or ''
    own_exe = ''
    for pid, process in rows:
        if pid == own_pid:
            own_exe = _lower_path(_safe(process.exe, '') or '', platform)
    protected = _process_tree_ids(parents, {own_pid}) | _ancestors(parents, own_pid)
    keep_roots, candidates, kept = set(), [], []
    details = {}
    for pid, process in rows:
        name = _safe(process.name, '') or ''
        exe = _safe(process.exe, '') or ''
        cmdline = _safe(process.cmdline, []) or []
        owner = _safe(process.username, '') or ''
        details[pid] = (process, name, exe, cmdline, owner)
        if protection_reason(name, exe, cmdline, platform=platform) == 'Angerona is kept running.':
            keep_roots.add(pid)
    angerona = _process_tree_ids(parents, keep_roots)
    for pid, (process, name, exe, cmdline, owner) in details.items():
        if pid in (0, 4) or pid in protected:
            continue
        if not username or not owner or owner.casefold() != username.casefold():
            continue  # Services, SYSTEM/root daemons and other accounts.
        reason = 'Angerona is kept running.' if pid in angerona else protection_reason(name, exe, cmdline, platform=platform)
        if reason is None:
            reason = _optimus_reason(name, exe, cmdline, own_exe, platform)
        row = {'pid': pid, 'name': name, 'exe': exe, 'create_time': _safe(lambda: float(process.create_time())),
               'memory_rss': int(getattr(_safe(process.memory_info), 'rss', 0) or 0)}
        if reason is None:
            candidates.append(row)
        else:
            kept.append(dict(row, reason=reason))
    candidates.sort(key=lambda row: (row['name'].casefold(), row['pid']))
    return {'platform': platform, 'username': username, 'close': candidates, 'kept': kept}


def _matches(process: Any, row: dict[str, Any], platform: str) -> bool:
    created = _safe(lambda: float(process.create_time()))
    if row.get('create_time') is None or created is None or abs(created - float(row['create_time'])) > 0.01:
        return False
    return _lower_path(_safe(process.exe, '') or '', platform) == _lower_path(row['exe'], platform)


def close_other_apps(data_dir: str | os.PathLike[str] | None = None, *, cancel_event: Any = None,
                     progress_callback: Callable[[dict[str, Any]], Any] | None = None,
                     process_iter: Callable[..., Iterable[Any]] = psutil.process_iter,
                     process_factory: Callable[[int], Any] = psutil.Process,
                     wait_procs: Callable[..., Any] = psutil.wait_procs,
                     own_pid: int | None = None, platform: str | None = None,
                     username: str | None = None) -> dict[str, Any]:
    """Force-close the user's other apps; return per-app outcomes."""
    platform = sys.platform if platform is None else platform
    if not supported(platform):
        return {'status': 'unsupported', 'skipped': True, 'items': [],
                'note': 'Closing other apps is available on Windows and macOS only; nothing was closed.'}
    found = plan(process_iter=process_iter, own_pid=own_pid, platform=platform, username=username)
    rows, items, live = found['close'], [], []
    total = len(rows)
    for index, row in enumerate(rows, start=1):
        outcome = {key: row[key] for key in ('pid', 'name', 'exe', 'memory_rss')}
        if cancel_event is not None and cancel_event.is_set():
            items.append(dict(outcome, status='not_changed', detail='Cancelled before this app.'))
            continue
        if progress_callback is not None:
            progress_callback({'current': index - 1, 'total': total, 'description': 'Closing ' + (row['name'] or str(row['pid']))})
        try:
            process = process_factory(int(row['pid']))
            if not _matches(process, row, platform):
                items.append(dict(outcome, status='not_changed', detail='The app already closed (PID reused).'))
                continue
            process.terminate()
            live.append((process, outcome))
        except psutil.NoSuchProcess:
            items.append(dict(outcome, status='not_changed', detail='Already closed.'))
        except (psutil.Error, OSError, ValueError) as error:
            items.append(dict(outcome, status='failed', detail=str(error)[:180] or 'Access denied.'))
    if live:
        _, alive = wait_procs([process for process, _ in live], timeout=GRACE_SECONDS)
        alive_ids = {id(process) for process in alive}
        for process in alive:
            try:
                process.kill()
            except psutil.NoSuchProcess:
                pass
            except (psutil.Error, OSError):
                continue
        _, still = wait_procs(list(alive), timeout=KILL_WAIT_SECONDS) if alive else ([], [])
        still_ids = {id(process) for process in still}
        for process, outcome in live:
            if id(process) in still_ids:
                items.append(dict(outcome, status='failed', detail='Still running after a force close.'))
            elif id(process) in alive_ids:
                items.append(dict(outcome, status='stopped', detail='Force closed.'))
            else:
                items.append(dict(outcome, status='stopped', detail='Closed.'))
    if progress_callback is not None and total:
        progress_callback({'current': total, 'total': total, 'description': 'Closed other running apps'})
    closed = [row for row in items if row['status'] == 'stopped']
    failed = [row for row in items if row['status'] == 'failed']
    result = {'status': 'partial' if failed else 'completed', 'items': items, 'closed_count': len(closed),
              'failed_items': len(failed), 'kept': [{key: row[key] for key in ('name', 'reason')} for row in found['kept']][:200],
              'cancelled': cancel_event is not None and cancel_event.is_set(),
              'note': (f'Closed {len(closed)} app process(es). Angerona, Optimus, security software and '
                       'system components were left running. Closed apps reopen at next sign-in if they start automatically.')}
    if data_dir is not None and items:
        result['receipt_id'] = record_receipt(data_dir, items)['id']
    return result


def record_receipt(data_dir: str | os.PathLike[str], items: list[dict[str, Any]]) -> dict[str, Any]:
    from .speed_enhancements import _private_json
    receipt = {
        'id': uuid.uuid4().hex, 'schema': 1, 'kind': 'Closed apps before cleanup', 'source': 'optimus',
        'created_at': datetime.now(timezone.utc).isoformat(),
        'status': 'completed' if all(row.get('status') != 'failed' for row in items) else 'partial',
        'items': [{key: row.get(key) for key in ('name', 'pid', 'memory_rss', 'status', 'detail')} for row in items][:2000],
    }
    _private_json(Path(data_dir) / RECEIPT_FOLDER / (receipt['id'] + '.json'), receipt)
    return receipt
