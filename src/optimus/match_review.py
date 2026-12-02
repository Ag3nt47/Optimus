"""Read-only match review and local investigations; provider remedies stay separate."""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess
from typing import Any

from .filesystem import _ordinary_data_path

MAX_REPORT_BYTES = 8 * 1024 * 1024
MAX_FINDINGS = 2000
MAX_HASH_BYTES = 512 * 1024 * 1024


def file_candidate(value: Any) -> str | None:
    if not isinstance(value, str) or not value or "\x00" in value:
        return None
    # No remote shares, device namespaces, alternate streams or command parsing.
    if value.startswith(("\\\\", "//")) or "://" in value:
        return None
    path = Path(value)
    if not path.is_absolute() or ":" in str(path)[2:]:
        return None
    return str(path)


def _candidate(raw):
    for name in ("path", "file_path", "file", "artifact", "location"):
        path = file_candidate(raw.get(name))
        if path:
            return path
    return None


def _finding(provider, module, assessment, raw, report_path=None):
    location = str(raw.get("location") or raw.get("path") or "")[:4000]
    indicator = str(raw.get("indicator") or "")[:2000]
    encoded = json.dumps([provider, module, assessment, raw], sort_keys=True, default=str)
    return {
        "id": hashlib.sha256(encoded.encode()).hexdigest()[:24],
        "provider": provider, "module": str(module),
        "assessment": assessment,
        "title": str(raw.get("name") or raw.get("what") or raw.get("title")
                     or raw.get("detail") or indicator or "Reported observation")[:1000],
        "indicator": indicator, "location": location, "file_path": _candidate(raw),
        "report_path": str(report_path) if report_path else None,
        "evidence": dict(raw),
    }


def zero_breach_findings(report, report_path=None):
    """Keep IOC matches, withdrawn references and non-IOC leads distinct."""
    if not isinstance(report, dict) or not isinstance(report.get("modules"), dict):
        raise ValueError("This Zero Breach report does not expose supported module evidence.")
    rows, seen = [], set()
    inspected = 0
    def add(module, assessment, raw):
        nonlocal inspected
        if inspected >= MAX_FINDINGS:
            return False
        inspected += 1
        if isinstance(raw, dict):
            row = _finding("Zero Breach", module, assessment, raw, report_path)
            if row["id"] not in seen:
                seen.add(row["id"])
                rows.append(row)
        return True
    for module, result in report["modules"].items():
        if not isinstance(result, dict):
            continue
        for raw in result.get("hits", []) if isinstance(result.get("hits"), list) else []:
            assessment = "Withdrawn reference" if isinstance(raw, dict) and raw.get("withdrawn_only") is True else "Indicator match"
            if not add(module, assessment, raw):
                return rows
        for raw in result.get("leads", []) if isinstance(result.get("leads"), list) else []:
            if not add(module, "Investigation lead", raw):
                return rows
    for raw in report.get("doors", []) if isinstance(report.get("doors"), list) else []:
        if not add(raw.get("module", "configuration") if isinstance(raw, dict) else "configuration",
                   "Configuration observation", raw):
            return rows
    return rows


def defender_findings(report):
    threats = report.get("threats") if isinstance(report, dict) else None
    if not isinstance(threats, dict):
        return []
    rows = []
    for raw in threats.get("items", [])[:MAX_FINDINGS] if isinstance(threats.get("items"), list) else []:
        if (not isinstance(raw, dict) or type(raw.get("id")) is not int
                or not 0 <= raw["id"] <= 2 ** 63 - 1 or type(raw.get("active")) is not bool):
            continue
        evidence = dict(raw)
        evidence["retained_detections"] = [
            dict(item) for item in threats.get("detections", [])
            if isinstance(item, dict) and item.get("threat_id") == raw["id"]
        ] if isinstance(threats.get("detections"), list) else []
        rows.append(_finding("Microsoft Defender", "threat inventory",
                            "Active Defender detection" if raw["active"] else "Retained Defender history",
                            evidence))
    return rows[:MAX_FINDINGS]


def _norm(path):
    return os.path.normcase(os.path.normpath(str(path)))


def _identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)


class MatchReviewService:
    """No mutation methods: supported remedies are opened in the existing review."""
    def __init__(self, backend, *, runner=subprocess.run, process_api=None):
        self.backend = backend
        self.runner = runner
        self.process_api = process_api

    def _owned_report(self, value):
        candidate = file_candidate(value)
        if not candidate:
            raise ValueError("No saved Zero Breach JSON report is available.")
        root = Path(os.path.abspath(Path(self.backend.data_dir) / "zero-breach" / "reports"))
        _ordinary_data_path(root)
        path = Path(candidate)
        if not path.is_relative_to(root) or path.suffix.lower() != ".json":
            raise ValueError("The saved report is outside the Zero Breach report folder.")
        logical_info = _ordinary_data_path(path, file=True)
        if logical_info is None:
            raise ValueError("The saved Zero Breach report is no longer available.")
        path = path.resolve(strict=True)
        _ordinary_data_path(path, file=True)
        if _identity(logical_info) != _identity(path.stat()):
            raise ValueError("The report changed while resolving its location.")
        physically_within = any(os.path.samefile(parent, root) for parent in path.parents)
        if not physically_within or path.suffix.lower() != ".json" or not path.is_file():
            raise ValueError("The saved report is outside the Zero Breach report folder.")
        if path.stat().st_size > MAX_REPORT_BYTES:
            raise ValueError("The saved report is too large for this bounded review.")
        return path

    def _report_bytes(self, value):
        path = self._owned_report(value)
        before = _ordinary_data_path(path, file=True)
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            if before is None or _identity(opened) != _identity(before):
                raise ValueError("The report changed before it could be read.")
            body = stream.read(MAX_REPORT_BYTES + 1)
            after = os.fstat(stream.fileno())
        current = _ordinary_data_path(path, file=True)
        if (len(body) > MAX_REPORT_BYTES or current is None
                or _identity(opened) != _identity(after) or _identity(after) != _identity(current)):
            raise ValueError("The report changed or exceeded its limit while being read.")
        return path, body

    def current_security(self):
        if getattr(self.backend, "system", None) in ("linux", "darwin"):
            raise RuntimeError("Microsoft Defender inventory and remedies are Windows-only.")
        function = getattr(self.backend, "security_status", None)
        if not callable(function):
            raise RuntimeError("The current Defender inventory is unavailable on this backend.")
        result = function()
        if not isinstance(result, dict):
            raise ValueError("Windows returned no usable security inventory.")
        return result

    def load(self):
        findings, notes = [], []
        zero = getattr(self.backend, "zero_breach_status", None)
        try:
            if not callable(zero):
                raise ValueError("Zero Breach reports are unavailable on this backend.")
            state = zero()
            last = state.get("last_scan") if isinstance(state, dict) else None
            path, body = self._report_bytes(last.get("json") if isinstance(last, dict) else None)
            report = json.loads(body.decode("utf-8-sig"))
            report_rows = zero_breach_findings(report, path)
            report_hash = hashlib.sha256(body).hexdigest()
            for row in report_rows:
                row["report_sha256"] = report_hash
            findings.extend(report_rows)
            verdict = report.get("verdict") if isinstance(report.get("verdict"), dict) else {}
            notes.append("Zero Breach: " + str(verdict.get("status") or last.get("status") or "saved evidence")
                         + ". Indicator matches and leads do not establish an infection.")
            raw_count = sum(len(result.get(key, [])) for result in report["modules"].values()
                            if isinstance(result, dict) for key in ("hits", "leads")
                            if isinstance(result.get(key), list))
            raw_count += len(report.get("doors", [])) if isinstance(report.get("doors"), list) else 0
            if raw_count >= MAX_FINDINGS:
                notes.append("Showing a bounded list; open the original report for all observations.")
        except (OSError, ValueError, TypeError, RecursionError) as error:
            notes.append("Zero Breach evidence unavailable: " + str(error))
        try:
            security = self.current_security()
            # Retain current Defender evidence even when the IOC report is very large.
            findings = defender_findings(security) + findings
            threats = security.get("threats", {})
            if not isinstance(threats, dict) or threats.get("complete") is not True:
                notes.append("Defender inventory is incomplete; unavailable evidence is not zero threats.")
            else:
                notes.append("Defender active detections: " + str(threats.get("active_count", "unknown"))
                             + ". Retained history may predate the latest scan.")
        except Exception as error:
            notes.append("Defender evidence unavailable: " + str(error))
        if len(findings) > MAX_FINDINGS:
            notes.append("The review list is bounded; open the source report for additional observations.")
        return {"findings": findings[:MAX_FINDINGS], "notes": notes}

    def report_location(self, finding):
        path, body = self._report_bytes(finding.get("report_path"))
        if hashlib.sha256(body).hexdigest() != finding.get("report_sha256"):
            raise ValueError("The original report changed. Refresh the evidence before opening it.")
        return str(path)

    def file_location(self, finding):
        candidate = file_candidate(finding.get("file_path"))
        if not candidate:
            raise ValueError("This observation has no ordinary local file path.")
        path = Path(candidate).resolve(strict=True)
        if not path.is_file():
            raise ValueError("The reported file is no longer available.")
        return str(path.parent)

    def file_evidence(self, finding, cancel_event=None):
        candidate = file_candidate(finding.get("file_path"))
        if not candidate:
            raise ValueError("This observation has no ordinary local file path.")
        path = Path(candidate).resolve(strict=True)
        if not path.is_file():
            raise ValueError("The reported location is not an existing file.")
        with path.open("rb") as stream:
            before = os.fstat(stream.fileno())
            if before.st_size > MAX_HASH_BYTES:
                raise ValueError("The file exceeds the 512 MiB interactive hashing limit.")
            digest = hashlib.sha256()
            read_bytes = 0
            while block := stream.read(min(1024 * 1024, MAX_HASH_BYTES - read_bytes + 1)):
                read_bytes += len(block)
                if read_bytes > MAX_HASH_BYTES:
                    raise ValueError("The file grew beyond the interactive hashing limit.")
                if cancel_event is not None and cancel_event.is_set():
                    raise RuntimeError("File investigation cancelled.")
                digest.update(block)
            after = os.fstat(stream.fileno())
        identity = lambda item: (item.st_dev, item.st_ino, item.st_size, item.st_mtime_ns)
        if identity(before) != identity(after) or identity(after) != identity(path.stat()):
            raise ValueError("The file changed while it was being read. Refresh and investigate again.")
        evidence = {"path": str(path), "size": before.st_size, "sha256": digest.hexdigest(),
                    "note": "A hash identifies these bytes; it is not a malware verdict."}
        if os.name == "nt" and path.suffix.lower() in (".exe", ".dll", ".sys", ".msi", ".ps1"):
            script = (
                "$utf8=[System.Text.UTF8Encoding]::new($false);"
                "[Console]::InputEncoding=$utf8;[Console]::OutputEncoding=$utf8;"
                "$p=(ConvertFrom-Json ([Console]::In.ReadToEnd())).path;"
                "$s=Get-AuthenticodeSignature -LiteralPath $p -ErrorAction Stop;"
                "$f=Get-Item -LiteralPath $p -ErrorAction Stop;"
                "[pscustomobject]@{status=[string]$s.Status;"
                "signer=if($s.SignerCertificate){[string]$s.SignerCertificate.Subject}else{''};"
                "company=[string]$f.VersionInfo.CompanyName;product=[string]$f.VersionInfo.ProductName;"
                "version=[string]$f.VersionInfo.FileVersion}|ConvertTo-Json -Compress"
            )
            try:
                result = self.runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                                     input=json.dumps({"path": str(path)}), text=True, encoding="utf-8", capture_output=True,
                                     timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if result.returncode != 0:
                    raise ValueError("Windows could not verify the signature.")
                evidence["authenticode"] = json.loads(result.stdout)
            except Exception as error:
                evidence["signature_unavailable"] = str(error)
            if identity(path.stat()) != identity(after):
                raise ValueError("The file changed during signature inspection. Refresh before using this evidence.")
        return evidence

    def related_activity(self, finding):
        candidate = file_candidate(finding.get("file_path"))
        if not candidate:
            raise ValueError("This observation has no executable path to compare.")
        processes = getattr(self.backend, "processes", None)
        startup = getattr(self.backend, "startup_list", None)
        if not callable(processes) or not callable(startup):
            raise RuntimeError("Process and startup inventories are unavailable on this backend.")
        rows = processes()
        if not isinstance(rows, list):
            raise ValueError("The process inventory was not returned as a list.")
        matches = [row for row in rows if isinstance(row, dict)
                   and _norm(row.get("exe") or row.get("Path") or "") == _norm(candidate)]
        details = []
        for row in matches[:5]:
            function = getattr(self.backend, "process_details", None)
            details.append(function(row) if callable(function) else dict(row))
        starts = startup()
        if not isinstance(starts, list):
            raise ValueError("The startup inventory was not returned as a list.")
        # Match only an explicit executable path or an exact quoted command's first argument.
        related = []
        for row in starts:
            if not isinstance(row, dict):
                continue
            command = str(row.get("Command") or row.get("command") or "")
            executable = command.split('"', 2)[1] if command.startswith('"') and '"' in command[1:] else command.split(" ", 1)[0]
            target = row.get("Path") or row.get("path") or executable
            if target and _norm(target) == _norm(candidate):
                related.append(dict(row))
        return {"processes": details, "startup_entries": related,
                "note": "Exact path matches only. Current activity is separate evidence, not proof of spyware."}

    def connections(self, finding):
        address = str(ipaddress.ip_address(finding.get("indicator", "")))
        if self.process_api is None:
            import psutil
            api = psutil
        else:
            api = self.process_api
        matches = []
        for connection in api.net_connections(kind="inet"):
            remote = connection.raddr
            if not remote or str(ipaddress.ip_address(remote.ip)) != address:
                continue
            matches.append({"pid": connection.pid, "remote_ip": remote.ip, "remote_port": remote.port,
                            "local_ip": connection.laddr.ip, "local_port": connection.laddr.port,
                            "status": connection.status})
            if len(matches) >= 1000:
                break
        return {"connections": matches,
                "note": "Current endpoints matching this IP only; shared infrastructure does not establish malicious activity."}
