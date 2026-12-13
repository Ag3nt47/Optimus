import struct
import subprocess

import pytest

from optimus import macos_self_update as m

X86, ARM = 0x01000007, 0x0100000C


def thin(cpu, major, minor):
    build = struct.pack('<IIIIII', 0x32, 24, 1, (major << 16) | (minor << 8), 0, 0)
    head = struct.pack('<IIIIIIII', 0xFEEDFACF, cpu, 3, 2, 1, len(build), 0, 0)
    return head + build


def fat(*slices):
    body, rows, offset = b'', [], 8 + 20 * len(slices)
    offset = (offset + 4095) // 4096 * 4096
    for cpu, data in slices:
        rows.append(struct.pack('>IIIII', cpu, 3, offset + len(body), len(data), 12))
        body += data + b'\0' * (-len(data) % 4096)
    head = struct.pack('>II', 0xCAFEBABE, len(slices)) + b''.join(rows)
    return head + b'\0' * (offset - len(head)) + body


def test_reads_thin_and_universal_executables(tmp_path):
    (tmp_path / 'a').write_bytes(thin(ARM, 11, 0))
    (tmp_path / 'u').write_bytes(fat((X86, thin(X86, 10, 13)), (ARM, thin(ARM, 11, 0))))
    assert m.executable_slices(tmp_path / 'a') == {'arm64': (11, 0)}
    assert m.executable_slices(tmp_path / 'u') == {'x86_64': (10, 13), 'arm64': (11, 0)}


def test_apple_silicon_build_is_refused_on_an_intel_mac(tmp_path):
    exe = tmp_path / 'Optimus'; exe.write_bytes(thin(ARM, 11, 0))
    with pytest.raises(ValueError, match='built for arm64, but this Mac uses x86_64'):
        m.check_runs_here(exe, architecture='x86_64', macos_version='13.7.8')


def test_build_needing_newer_macos_is_refused(tmp_path):
    exe = tmp_path / 'Optimus'; exe.write_bytes(thin(X86, 15, 0))
    with pytest.raises(ValueError, match='needs macOS 15.0 or newer; this Mac runs 13.7.8'):
        m.check_runs_here(exe, architecture='x86_64', macos_version='13.7.8')
    m.check_runs_here(exe, architecture='x86_64', macos_version='15.1')


def test_matching_intel_build_is_accepted(tmp_path):
    exe = tmp_path / 'Optimus'; exe.write_bytes(thin(X86, 10, 13))
    m.check_runs_here(exe, architecture='x86_64', macos_version='13.7.8')


def test_non_macho_payload_is_refused(tmp_path):
    exe = tmp_path / 'Optimus'; exe.write_bytes(b'#!/bin/sh\n')
    with pytest.raises(ValueError, match='not a 64-bit Mach-O'):
        m.check_runs_here(exe, architecture='x86_64', macos_version='13.0')


def test_host_architecture_uses_the_real_cpu():
    def runner(output, code=0):
        return lambda *a, **k: subprocess.CompletedProcess(a, code, output, '')
    assert m.host_architecture(runner('1\n'), machine='x86_64') == 'arm64'
    assert m.host_architecture(runner('0\n'), machine='x86_64') == 'x86_64'
    assert m.host_architecture(runner('', 1), machine='x86_64') == 'x86_64'
    def missing(*a, **k):
        raise OSError('no sysctl')
    assert m.host_architecture(missing, machine='arm64') == 'arm64'
