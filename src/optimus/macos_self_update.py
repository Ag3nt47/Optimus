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
import shutil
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
  [ "$i" -ge 43200 ] && exit 1
done
backup="$target.previous-update"
rm -rf "$backup"
mv "$target" "$backup" || exit 1
if /usr/bin/ditto "$new" "$target"; then
  rm -rf "$backup"
else
  rm -rf "$target"; mv "$backup" "$target"
fi
/usr/bin/xattr -dr com.apple.quarantine "$target" 2>/dev/null
/usr/bin/open "$target"
rm -rf "$folder"
'''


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
