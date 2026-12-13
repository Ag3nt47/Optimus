"""Closing other apps before cleanup uses fake processes only; nothing real is ended."""
from types import SimpleNamespace

import psutil

from optimus import app_closer


class FakeProcess:
    def __init__(self, pid, ppid, name, exe, user='me', cmdline=(), stubborn=False):
        self.pid, self._ppid, self._name, self._exe, self._user = pid, ppid, name, exe, user
        self._cmdline, self.stubborn = list(cmdline), stubborn
        self.terminated = self.killed = False

    def ppid(self): return self._ppid
    def name(self): return self._name
    def exe(self): return self._exe
    def username(self): return self._user
    def cmdline(self): return self._cmdline
    def create_time(self): return 1000.0 + self.pid
    def memory_info(self): return SimpleNamespace(rss=10 * 1024 * 1024)
    def terminate(self): self.terminated = True
    def kill(self): self.killed = True


def windows_processes():
    return [
        FakeProcess(1, 0, 'explorer.exe', r'C:\Windows\explorer.exe'),
        FakeProcess(10, 1, 'Optimus.exe', r'C:\Apps\Optimus\Optimus.exe'),          # parent bootloader
        FakeProcess(11, 10, 'Optimus.exe', r'C:\Apps\Optimus\Optimus.exe'),         # this process
        FakeProcess(12, 11, 'powershell.exe', r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'),
        FakeProcess(20, 1, 'chrome.exe', r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
        FakeProcess(21, 20, 'chrome.exe', r'C:\Program Files\Google\Chrome\Application\chrome.exe'),
        FakeProcess(30, 1, 'steam.exe', r'C:\Program Files (x86)\Steam\steam.exe', stubborn=True),
        FakeProcess(40, 1, 'Angerona.exe', r'C:\Apps\AngeronaSuite\Angerona.exe'),
        FakeProcess(41, 40, 'helper.exe', r'C:\Apps\Other\helper.exe'),            # started by Angerona
        FakeProcess(42, 1, 'pythonw.exe', r'C:\Python313\pythonw.exe', cmdline=['pythonw.exe', r'C:\Tools\angerona_suite.py']),
        FakeProcess(50, 1, 'MsMpEng.exe', r'C:\ProgramData\Microsoft\Windows Defender\Platform\MsMpEng.exe', user='SYSTEM'),
        FakeProcess(51, 1, 'SecurityHealthSystray.exe', r'C:\Windows\System32\SecurityHealthSystray.exe'),
        FakeProcess(52, 1, 'mbam.exe', r'C:\Program Files\Malwarebytes\Anti-Malware\mbam.exe'),
        FakeProcess(60, 1, 'RtkAudUService64.exe', r'C:\Windows\System32\DriverStore\FileRepository\x\RtkAudUService64.exe'),
        FakeProcess(70, 1, 'Discord.exe', r'C:\Users\me\AppData\Local\Discord\app-1\Discord.exe'),
        FakeProcess(80, 1, 'svchost.exe', r'C:\Windows\System32\svchost.exe', user='NETWORK SERVICE'),
        FakeProcess(90, 1, 'other.exe', r'C:\Program Files\Other\other.exe', user='someone-else'),
    ]


def test_plan_closes_only_ordinary_apps_on_windows():
    found = app_closer.plan(process_iter=windows_processes, own_pid=11, platform='win32', username='me')
    assert sorted(row['pid'] for row in found['close']) == [20, 21, 30, 70]
    kept = {row['pid']: row['reason'] for row in found['kept']}
    for pid in (40, 41, 42):
        assert kept[pid] == 'Angerona is kept running.'
    assert 'Security' in kept[52] and 'Security' in kept[51] and 'Windows' in kept[60] or 'Hardware' in kept[60]
    assert 90 not in kept and 50 not in kept  # Other accounts are never considered.


def test_close_terminates_then_force_kills_and_writes_receipt(tmp_path):
    processes = {p.pid: p for p in windows_processes()}

    def wait_procs(items, timeout):
        alive = [p for p in items if p.stubborn and not p.killed]
        return [p for p in items if p not in alive], alive

    result = app_closer.close_other_apps(tmp_path, process_iter=lambda: list(processes.values()),
                                         process_factory=processes.__getitem__, wait_procs=wait_procs,
                                         own_pid=11, platform='win32', username='me')
    assert result['closed_count'] == 4 and result['failed_items'] == 0
    assert processes[30].killed and processes[20].terminated and not processes[20].killed
    assert not any(processes[pid].terminated for pid in (1, 10, 11, 12, 40, 41, 42, 51, 52, 60))
    assert (tmp_path / 'closed-apps' / (result['receipt_id'] + '.json')).is_file()


def test_reused_pid_is_not_closed(tmp_path):
    processes = {p.pid: p for p in windows_processes()}
    replacement = FakeProcess(70, 1, 'Discord.exe', r'C:\Users\me\AppData\Local\Discord\app-1\Discord.exe')
    replacement.create_time = lambda: 5.0
    factory = lambda pid: replacement if pid == 70 else processes[pid]  # noqa: E731
    result = app_closer.close_other_apps(None, process_iter=lambda: list(processes.values()), process_factory=factory,
                                         wait_procs=lambda items, timeout: (items, []),
                                         own_pid=11, platform='win32', username='me')
    assert not replacement.terminated
    assert {row['pid']: row['status'] for row in result['items']}[70] == 'not_changed'


def test_macos_keeps_system_and_angerona():
    processes = [
        FakeProcess(1, 0, 'launchd', '/sbin/launchd', user='root'),
        FakeProcess(5, 1, 'Finder', '/System/Library/CoreServices/Finder.app/Contents/MacOS/Finder'),
        FakeProcess(6, 1, 'Dock', '/System/Library/CoreServices/Dock.app/Contents/MacOS/Dock'),
        FakeProcess(10, 1, 'Optimus', '/Applications/Optimus.app/Contents/MacOS/Optimus'),
        FakeProcess(20, 1, 'Google Chrome', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),
        FakeProcess(21, 1, 'steam_osx', '/Users/me/Library/Application Support/Steam/Steam.AppBundle/Steam/Contents/MacOS/steam_osx'),
        FakeProcess(30, 1, 'Angerona', '/Applications/Angerona.app/Contents/MacOS/Angerona'),
        FakeProcess(40, 1, 'Malwarebytes', '/Applications/Malwarebytes.app/Contents/MacOS/Malwarebytes'),
        FakeProcess(50, 1, 'cfprefsd', '/usr/sbin/cfprefsd'),
    ]
    found = app_closer.plan(process_iter=lambda: processes, own_pid=10, platform='darwin', username='me')
    assert sorted(row['pid'] for row in found['close']) == [20, 21]


def test_linux_is_unsupported_and_closes_nothing():
    result = app_closer.close_other_apps(None, process_iter=lambda: [], platform='linux')
    assert result['status'] == 'unsupported' and result['items'] == []


def test_access_denied_is_reported_not_raised():
    processes = {p.pid: p for p in windows_processes()}

    def denied(): raise psutil.AccessDenied(70)
    processes[70].terminate = denied
    result = app_closer.close_other_apps(None, process_iter=lambda: list(processes.values()),
                                         process_factory=processes.__getitem__,
                                         wait_procs=lambda items, timeout: (items, []),
                                         own_pid=11, platform='win32', username='me')
    assert {row['pid']: row['status'] for row in result['items']}[70] == 'failed'
    assert result['status'] == 'partial'
