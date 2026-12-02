"""Match review never treats IOC evidence as permission to mutate a live item."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import subprocess

import pytest

from optimus.match_review import MatchReviewService, defender_findings, file_candidate, zero_breach_findings


def zero_report(path=None):
    row = {"indicator": "sample.invalid", "location": str(path or "Browser history"),
           "detail": "Fixture domain reference", "tier": "delivery", "confidence": "reported",
           "kind": "domain", "evidence": "referenced", "source": "fixture IOC set",
           "observed": "2026-12-02T00:00:00Z", "artifact": "Fixture history record",
           "provenance": {"source": "fixture"}, "context_cautions": ["Shared infrastructure is not proof of infection."]}
    return {"modules": {"browser": {"hits": [row, dict(row, indicator="withdrawn.invalid", withdrawn_only=True)],
                                   "leads": [{"what": "Fixture lead", "location": "Example"}]}},
            "doors": [{"title": "Fixture setting", "module": "doors", "fix": "Never execute report text"}],
            "verdict": {"status": "review"}}


def defender_report():
    return {"threats": {"complete": True, "active_count": 1,
                       "items": [{"id": 17, "name": "Fixture active detection", "active": True},
                                 {"id": 18, "name": "Fixture retained history", "active": False}],
                       "detections": [{"threat_id": 18, "status": "quarantined"}]},
            "recommendations": []}


@pytest.fixture
def service(tmp_path):
    reports = tmp_path / "zero-breach" / "reports"
    reports.mkdir(parents=True)
    path = reports / "fixture.json"
    path.write_text(json.dumps(zero_report()), encoding="utf-8")
    backend = SimpleNamespace(
        data_dir=tmp_path,
        zero_breach_status=lambda: {"last_scan": {"json": str(path), "status": "matches_found"}},
        security_status=defender_report,
        processes=lambda: [], startup_list=lambda: [],
    )
    return MatchReviewService(backend)


def test_preserves_provider_and_evidence_classifications(service):
    result = service.load()
    assert {row["assessment"] for row in result["findings"]} == {
        "Indicator match", "Withdrawn reference", "Investigation lead",
        "Configuration observation", "Active Defender detection", "Retained Defender history"}
    zero = next(row for row in result["findings"] if row["assessment"] == "Indicator match")
    assert zero["evidence"]["tier"] == "delivery"
    assert zero["evidence"]["confidence"] == "reported"
    assert zero["evidence"]["evidence"] == "referenced"
    assert zero["evidence"]["context_cautions"]
    assert zero["assessment"] != "Active Defender detection"
    assert all(not row["file_path"] for row in result["findings"])
    assert next(row for row in result["findings"] if row["assessment"] == "Retained Defender history")["evidence"]["retained_detections"]


def test_rejects_remote_device_stream_and_relative_file_candidates():
    for value in (None, "relative.exe", r"\\server\share\file.exe", r"\\.\PhysicalDrive0",
                  "https://sample.invalid/file.exe", "C:/file.exe:stream", "a\x00b"):
        assert file_candidate(value) is None


def test_report_cannot_escape_its_owned_folder(service, tmp_path):
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps(zero_report()))
    for value in (str(outside), r"\\server\share\report.json"):
        with pytest.raises(ValueError):
            service._owned_report(value)


def test_missing_or_malformed_evidence_is_not_a_clean_result(service):
    service.backend.zero_breach_status = lambda: {"last_scan": {}}
    service.backend.security_status = lambda: {"threats": {"complete": False}}
    result = service.load()
    assert result["findings"] == []
    assert any("unavailable" in note for note in result["notes"])
    assert any("not zero threats" in note for note in result["notes"])


def test_current_defender_rows_survive_a_bounded_ioc_list(service, monkeypatch):
    import optimus.match_review as review
    monkeypatch.setattr(review, "MAX_FINDINGS", 3)
    result = service.load()
    assert len(result["findings"]) == 3
    assert sum(row["provider"] == "Microsoft Defender" for row in result["findings"]) == 2
    assert any("bounded" in note for note in result["notes"])


def test_file_hash_reads_bytes_without_launching_or_changing_them(service, tmp_path):
    path = tmp_path / "sample.txt"
    path.write_bytes(b"disposable fixture")
    before = path.read_bytes()
    result = service.file_evidence({"file_path": str(path)})
    assert result["sha256"] == hashlib.sha256(before).hexdigest()
    assert path.read_bytes() == before
    assert service.file_location({"file_path": str(path)}) == str(tmp_path)


@pytest.mark.skipif(__import__("os").name != "nt", reason="Windows Authenticode provider")
def test_signature_uses_a_fixed_script_and_json_path_input(service, tmp_path):
    path = tmp_path / "quote'$(not-a-command).exe"
    path.write_bytes(b"MZ fixture")
    calls = []
    def runner(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0, json.dumps({"status": "NotSigned", "company": "Fixture"}))
    service.runner = runner
    result = service.file_evidence({"file_path": str(path)})
    assert result["authenticode"]["status"] == "NotSigned"
    command, kwargs = calls[0]
    assert str(path) not in command[-1]
    assert json.loads(kwargs["input"]) == {"path": str(path)}
    assert kwargs["timeout"] == 20
    assert path.read_bytes() == b"MZ fixture"


@pytest.mark.skipif(__import__("os").name != "nt", reason="Windows Authenticode provider")
def test_changing_file_during_signature_read_rejects_stale_hash(service, tmp_path):
    path = tmp_path / "sample.exe"
    path.write_bytes(b"MZ before")
    def runner(command, **kwargs):
        path.write_bytes(b"MZ changed fixture")
        return subprocess.CompletedProcess(command, 0, '{"status":"NotSigned"}')
    service.runner = runner
    with pytest.raises(ValueError, match="changed"):
        service.file_evidence({"file_path": str(path)})


def test_related_activity_uses_exact_paths_and_keeps_process_identity(service, tmp_path):
    path = tmp_path / "sample.exe"
    record = {"pid": 123, "exe": str(path), "create_time": 42.0}
    service.backend.processes = lambda: [record, {"pid": 124, "exe": str(path) + ".bak"}]
    service.backend.process_details = lambda value: dict(value, network_connection_count=2)
    service.backend.startup_list = lambda: [
        {"name": "exact", "Command": '"' + str(path) + '" --fixture'},
        {"name": "other", "Command": '"' + str(path) + '.bak"'},
    ]
    result = service.related_activity({"file_path": str(path)})
    assert result["processes"] == [dict(record, network_connection_count=2)]
    assert [row["name"] for row in result["startup_entries"]] == ["exact"]


def test_connection_investigation_is_exact_ip_and_read_only(service):
    address = lambda ip, port: SimpleNamespace(ip=ip, port=port)
    rows = [SimpleNamespace(pid=1, raddr=address("192.0.2.1", 443),
                            laddr=address("127.0.0.1", 1234), status="ESTABLISHED"),
            SimpleNamespace(pid=2, raddr=address("192.0.2.10", 443),
                            laddr=address("127.0.0.1", 1235), status="ESTABLISHED")]
    service.process_api = SimpleNamespace(net_connections=lambda **kwargs: rows)
    result = service.connections({"indicator": "192.0.2.1"})
    assert [row["pid"] for row in result["connections"]] == [1]


def test_malformed_defender_records_do_not_become_active_detections():
    rows = defender_findings({"threats": {"items": [
        {"id": -1, "active": True}, {"id": True, "active": True},
        {"id": 17, "active": "yes"}, {"id": 18, "active": False},
    ]}})
    assert len(rows) == 1 and rows[0]["assessment"] == "Retained Defender history"


def test_report_instructions_are_evidence_not_actions():
    rows = zero_breach_findings(zero_report())
    assert any(row["evidence"].get("fix") == "Never execute report text" for row in rows)
    assert not any("command" in row for row in rows)



def test_row_work_is_bounded_even_for_many_duplicate_hits(monkeypatch):
    import optimus.match_review as review
    original = review._finding
    calls = []
    monkeypatch.setattr(review, "MAX_FINDINGS", 7)
    def counted(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(review, "_finding", counted)
    rows = review.zero_breach_findings({"modules": {"fixture": {"hits": [{}] * 100000}}})
    assert len(rows) == 1
    assert len(calls) == 7


def test_deep_report_failure_keeps_defender_evidence_available(service):
    path = Path(service.backend.zero_breach_status()["last_scan"]["json"])
    path.write_text('{"modules":' + "[" * 1100 + "0" + "]" * 1100 + "}")
    result = service.load()
    assert len(result["findings"]) == 2
    assert all(row["provider"] == "Microsoft Defender" for row in result["findings"])
    assert any("Zero Breach evidence unavailable" in note for note in result["notes"])


def test_open_report_is_bound_to_the_loaded_bytes(service):
    row = next(row for row in service.load()["findings"] if row["provider"] == "Zero Breach")
    assert service.report_location(row) == row["report_path"]
    Path(row["report_path"]).write_text("{}")
    with pytest.raises(ValueError, match="report changed"):
        service.report_location(row)


def test_hardlinked_report_is_not_followed(service, tmp_path):
    import os
    source = tmp_path / "other.json"
    source.write_text(json.dumps(zero_report()))
    link = tmp_path / "zero-breach" / "reports" / "linked.json"
    try:
        os.link(source, link)
    except OSError:
        pytest.skip("Hardlinks unavailable on this fixture volume")
    service.backend.zero_breach_status = lambda: {"last_scan": {"json": str(link)}}
    result = service.load()
    assert all(row["provider"] == "Microsoft Defender" for row in result["findings"])
    assert any("hardlinks" in note for note in result["notes"])


def test_report_handle_swap_is_rejected_before_reading_replacement(service, tmp_path, monkeypatch):
    target = Path(service.backend.zero_breach_status()["last_scan"]["json"])
    other = tmp_path / "other.json"
    other.write_text('{"fixture":"must not be read"}')
    original = Path.open
    reads = []
    class Swapped:
        def __enter__(self):
            self.stream = original(other, "rb")
            return self
        def __exit__(self, *args):
            self.stream.close()
        def fileno(self):
            return self.stream.fileno()
        def read(self, *args):
            reads.append(1)
            raise AssertionError("Replacement report bytes must not be read")
    monkeypatch.setattr(Path, "open", lambda path, *a, **kw: Swapped() if path == target and a == ("rb",) else original(path, *a, **kw))
    result = service.load()
    assert reads == []
    assert all(row["provider"] == "Microsoft Defender" for row in result["findings"])
    assert any("changed" in note for note in result["notes"])


def test_growing_file_cannot_overrun_the_hashing_limit(service, tmp_path, monkeypatch):
    import os
    import optimus.match_review as review
    path = tmp_path / "growing.txt"
    path.write_bytes(b"x")
    original = Path.open
    calls = []
    class Growing:
        def __enter__(self):
            self.stream = original(path, "rb")
            return self
        def __exit__(self, *args):
            self.stream.close()
        def fileno(self):
            return self.stream.fileno()
        def read(self, *args):
            calls.append(1)
            assert len(calls) <= 2, "Hash reader exceeded its bounded work"
            handle = os.open(path, os.O_WRONLY | os.O_APPEND | getattr(os, "O_BINARY", 0))
            try:
                os.write(handle, b"abcdefgh")
            finally:
                os.close(handle)
            return self.stream.read(*args)
    monkeypatch.setattr(review, "MAX_HASH_BYTES", 16)
    monkeypatch.setattr(Path, "open", lambda value, *a, **kw: Growing() if value == path and a == ("rb",) else original(value, *a, **kw))
    with pytest.raises(ValueError, match="grew beyond"):
        service.file_evidence({"file_path": str(path)})
    assert len(calls) == 2


def test_non_windows_backend_is_not_queried_for_defender_remedies(service):
    service.backend.system = "darwin"
    service.backend.security_status = lambda: pytest.fail("Native OS checks must not be passed as Defender evidence")
    with pytest.raises(RuntimeError, match="Windows-only"):
        service.current_security()
    result = service.load()
    assert all(row["provider"] == "Zero Breach" for row in result["findings"])
    assert any("Windows-only" in note for note in result["notes"])
