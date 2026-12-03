import importlib.util
from pathlib import Path
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location("pyon_realtime_audit", Path(__file__).resolve().parents[2] / "scripts/audit-realtime.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_audit_polls_archive_jobs_instead_of_reporting_a_pending_job_as_results(monkeypatch):
    fetcher = Mock(side_effect=[
        {"status": 200, "payload": {"job_state": "RUNNING", "job_id": "job-1"}},
        {"status": 200, "payload": {"job_state": "COMPLETE", "completed_candles": 32000}},
    ])
    monkeypatch.setattr(audit, "fetch", fetcher)
    monkeypatch.setattr(audit.time, "sleep", lambda seconds: None)
    result = audit.validate_archive("http://127.0.0.1:8765")
    assert result["payload"]["completed_candles"] == 32000
    assert fetcher.call_count == 2
    assert fetcher.call_args_list[1].args[1] == "/api/backtests/validate/job-1"


def test_audit_archive_polling_has_a_total_wait_bound(monkeypatch):
    monkeypatch.setattr(audit, "fetch", lambda *args, **kwargs: {"status": 200, "payload": {"job_state": "RUNNING", "job_id": "job-1"}})
    result = audit.validate_archive("http://127.0.0.1:8765", wait_seconds=0)
    assert result["status"] == "ERROR"
    assert result["error"] == "ARCHIVE_JOB_AUDIT_TIMEOUT"


def test_audit_rejects_pending_archive_without_a_job_identifier(monkeypatch):
    monkeypatch.setattr(audit, "fetch", lambda *args, **kwargs: {"status": 200, "payload": {"job_state": "RUNNING"}})
    assert audit.validate_archive("http://127.0.0.1:8765")["error"] == "ARCHIVE_JOB_RESPONSE_INVALID"
