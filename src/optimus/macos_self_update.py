"""Automatic Optimus self-update for the macOS app bundle.

The release, asset and checksum checks are the same ones the Windows updater
uses: the exact public GitHub release is re-read, the asset digest and size
must match GitHub's digest, and SHA256SUMS.txt must agree. The verified
Optimus.app is extracted next to the data folder, and a small detached helper
waits for this process to exit, swaps the bundle (keeping the old one until
the copy succeeds) and opens the new version.
"""
from __future__ import annotations

import os
from pathlib import Path
import plistlib
import platform
import shutil
import struct
import subprocess
import sys
import uuid

_HELPER = r'''#!/bin/sh
pid="$1"; target="$2"; new="$3"; folder="$4"
# Wait (up to a day) for that Optimus to quit; if it could not quit right
# away, the verified update is applied whenever it is closed later.
i=0
while kill -0 "$pid" 2>/dev/null; do
  sleep 2; i=$((i+1))
  if [ "$i" -ge 43200 ]; then
    rm -rf "$folder"
    exit 1
  fi
done
backup="$target.previous-update"
rm -rf "$backup"
if ! mv "$target" "$backup"; then
  rm -rf "$folder"
  exit 1
fi
if /usr/bin/ditto "$new" "$target"; then
  /usr/bin/xattr -dr com.apple.quarantine "$target" 2>/dev/null
  if /usr/bin/open "$target"; then
    rm -rf "$backup"
    rm -rf "$folder"
    exit 0
  fi
fi
rm -rf "$target"
if mv "$backup" "$target"; then
  /usr/bin/xattr -dr com.apple.quarantine "$target" 2>/dev/null
  /usr/bin/open "$target"
fi
rm -rf "$folder"
exit 1
'''


_CPU = {0x01000007: 'x86_64', 0x0100000C: 'arm64'}


def host_architecture(runner=None, machine=None):
    """The Mac's real CPU, even when this process runs translated."""
    runner = runner or subprocess.run
    try:
        probe = runner(['/usr/sbin/sysctl', '-n', 'hw.optional.arm64'], capture_output=True, text=True, timeout=10)
        if probe.returncode == 0 and probe.stdout.strip() == '1':
            return 'arm64'
    except (OSError, subprocess.SubprocessError):
        pass
    value = (machine or platform.machine()).casefold()
    return 'arm64' if value in ('arm64', 'aarch64') else 'x86_64' if value in ('x86_64', 'amd64') else value


def executable_slices(path):
    """Map each architecture in a Mach-O executable to its minimum macOS (major, minor)."""
    with open(path, 'rb') as stream:
        data = stream.read(8 << 20)
    def thin(offset):
        head = data[offset:offset + 32]
        if len(head) < 32 or struct.unpack('<I', head[:4])[0] != 0xFEEDFACF:
            raise ValueError('The update executable is not a 64-bit Mach-O program.')
        cpu, count = struct.unpack('<I', head[4:8])[0], struct.unpack('<I', head[16:20])[0]
        position, minimum = offset + 32, (10, 0)
        for _ in range(min(count, 512)):
            command, size = struct.unpack('<II', data[position:position + 8])
            if command == 0x32:  # LC_BUILD_VERSION
                value = struct.unpack('<I', data[position + 12:position + 16])[0]
                minimum = (value >> 16, (value >> 8) & 0xFF)
            elif command == 0x24:  # LC_VERSION_MIN_MACOSX
                value = struct.unpack('<I', data[position + 8:position + 12])[0]
                minimum = (value >> 16, (value >> 8) & 0xFF)
            if size < 8:
                break
            position += size
        return _CPU.get(cpu, hex(cpu)), minimum
    if len(data) >= 8 and struct.unpack('>I', data[:4])[0] in (0xCAFEBABE, 0xCAFEBABF):
        wide = struct.unpack('>I', data[:4])[0] == 0xCAFEBABF
        count, entry = struct.unpack('>I', data[4:8])[0], 32 if wide else 20
        result = {}
        for index in range(min(count, 8)):
            row = data[8 + entry * index:8 + entry * (index + 1)]
            offset = struct.unpack('>Q', row[8:16])[0] if wide else struct.unpack('>I', row[8:12])[0]
            name, minimum = thin(offset)
            result[name] = minimum
        return result
    name, minimum = thin(0)
    return {name: minimum}


def check_runs_here(executable, *, architecture=None, macos_version=None):
    """Refuse an update this Mac cannot open, before the installed copy is touched."""
    architecture = architecture or host_architecture()
    slices = executable_slices(executable)
    if architecture not in slices:
        built = ', '.join(sorted(slices)) or 'unknown'
        raise ValueError(f'The downloaded update is built for {built}, but this Mac uses {architecture}. '
                         'It was not installed; your current Optimus is unchanged.')
    raw = macos_version if macos_version is not None else platform.mac_ver()[0]
    try:
        here = tuple(int(part) for part in (raw.split('.') + ['0'])[:2])
    except ValueError:
        return
    needed = slices[architecture]
    if here < needed:
        raise ValueError(f'The downloaded update needs macOS {needed[0]}.{needed[1]} or newer; this Mac runs {raw}. '
                         'It was not installed; your current Optimus is unchanged.')


def current_bundle(executable=None):
    """The running Optimus.app, or None for a source/unbundled session."""
    path = Path(executable or sys.executable).resolve()
    if path.parent.name == 'MacOS' and path.parent.parent.name == 'Contents' and path.parents[2].suffix == '.app':
        return path.parents[2]
    return None


def supported(system=None, executable=None, frozen=None):
    if (system or sys.platform) != 'darwin':
        return False
    if not (getattr(sys, 'frozen', False) if frozen is None else frozen):
        return False
    if any(os.environ.get(name) for name in ('OPTIMUS_SOURCE_WORKSPACE', 'OPTIMUS_ORIGINAL_SOURCE')):
        return False
    bundle = current_bundle(executable)
    return bundle is not None and os.access(bundle.parent, os.W_OK)


def stage_and_dispatch(updater, offer, *, cancel_event=None, progress_callback=None, spawn=None):
    """Download and verify the release, then start the bundle-swap helper."""
    from .self_update import API, _check, _checksums, _hash_file, _read, asset_name, release_offer, _RESERVE
    if not supported(updater.system):
        raise ValueError('Automatic update needs the installed Optimus.app.')
    if not isinstance(offer, dict) or type(offer.get('release_id')) is not int or offer['release_id'] <= 0:
        raise ValueError('An exact previously checked public release identity is required.')
    transport = updater._transport()
    expected = release_offer(transport.get_json(API + '/releases/' + str(offer['release_id']), cancel_event=cancel_event),
                             updater.current_version, asset_name(updater.system, updater.machine))
    if expected is None or expected != offer:
        raise ValueError('The release changed after it was checked.')
    folder = updater.directory / ('macos-' + uuid.uuid4().hex)
    folder.mkdir(parents=True, mode=0o700)
    try:
        if shutil.disk_usage(folder).free < offer['asset']['size'] * 3 + _RESERVE // 4:
            raise OSError('Not enough free disk space to update Optimus.')
        for asset in (offer['checksums'], offer['asset']):
            transport.download(asset, folder / asset['name'], cancel_event=cancel_event, progress_callback=progress_callback)
            if _hash_file(folder / asset['name'], maximum=asset['size'], event=cancel_event) != {
                    'size': asset['size'], 'sha256': asset['sha256']}:
                raise ValueError('The downloaded update failed its digest check.')
        if _checksums(_read(folder / 'SHA256SUMS.txt', 65536))[offer['asset']['name']] != offer['asset']['sha256']:
            raise ValueError('GitHub digest and SHA256SUMS disagree.')
        _check(cancel_event)
        if callable(progress_callback):
            progress_callback({'phase': 'Extract', 'description': 'Unpacking the verified Optimus update.'})
        payload = folder / 'payload'
        payload.mkdir(mode=0o700)
        subprocess.run(['/usr/bin/ditto', '-x', '-k', str(folder / offer['asset']['name']), str(payload)],
                       check=True, capture_output=True, timeout=600)
        new = payload / 'Optimus.app'
        executable = new / 'Contents' / 'MacOS' / 'Optimus'
        if new.is_symlink() or not executable.is_file() or not os.access(executable, os.X_OK):
            raise ValueError('The update archive does not contain a runnable Optimus.app.')
        with (new / 'Contents' / 'Info.plist').open('rb') as stream:
            version = plistlib.load(stream).get('CFBundleShortVersionString')
        if version != offer['version']:
            raise ValueError('The update archive version differs from the release.')
        check_runs_here(executable)
        (folder / offer['asset']['name']).unlink(missing_ok=True)
        helper = folder / 'apply-update.sh'
        helper.write_text(_HELPER, encoding='utf-8')
        helper.chmod(0o700)
        bundle = current_bundle()
        command = ['/bin/sh', str(helper), str(os.getpid()), str(bundle), str(new), str(folder)]
        if spawn is not None:
            spawn(command)
        else:
            subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True)
        return {'status': 'dispatched', 'started': True, 'version': offer['version']}
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
