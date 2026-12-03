from copy import deepcopy
from datetime import UTC, datetime, timedelta

from app.schemas.market import Candle


def test_archive_reader_excludes_forming_and_future_bars():
    from app.services.historical_replay import ArchiveReader
    at = datetime(2026, 1, 2, 12, tzinfo=UTC)
    bars = [Candle(open_time_utc=at+timedelta(minutes=5*i), open=100, high=102, low=99,
                   close=101, tick_volume=10, completed=i != 0) for i in range(-4, 3)]
    reader = ArchiveReader({"M5": bars}, symbol="XAUUSD", as_of=at)
    _, _, found = reader.candles("XAUUSD", "M5", 10)
    assert [b.open_time_utc for b in found] == [at-timedelta(minutes=m) for m in (20, 15, 10, 5)]
    assert reader.candles("OTHER", "M5", 10)[2] == []


def test_broad_replay_does_not_invent_historical_quote_calendar_or_publication(tmp_path):
    from app.services.historical_replay import replay_archive
    from test_research_service import fresh_multi_timeframe_candles
    windows = fresh_multi_timeframe_candles()
    archive = windows
    now = max(b.open_time_utc for b in archive["M5"])+timedelta(hours=5)
    report = replay_archive(archive, [], symbol="XAUUSD", now=now, limit=3, extra_cost_points=10)
    assert report["evaluated"] == 3
    assert report["full_policy_eligible"] == 0
    assert report["historical_quote_missing"] == 3
    assert report["historical_calendar_missing"] == 3
    assert report["state"] == "PARTIAL_HISTORICAL_COVERAGE"
    assert report["net_profit"] is None
    assert report["promotion"] == "NOT_APPROVED"
    assert sum(c["evaluated"] for c in report["cohorts"]) == 3
    changed = deepcopy(archive)
    future = Candle(open_time_utc=now+timedelta(days=1), open=1, high=9000, low=1,
                    close=8999, tick_volume=100, completed=True)
    changed["M5"].append(future)
    assert replay_archive(changed, [], symbol="XAUUSD", now=now, limit=3, extra_cost_points=10) == report


def test_frozen_full_policy_replay_preserves_parity_and_does_not_replace_inputs(tmp_path):
    from app.services.historical_replay import replay_archive
    from test_intelligence_lab import recorded
    inputs, response = recorded(tmp_path)
    row = {"record_id": "frozen", "inputs": inputs, "response": response.model_dump(mode="json"),
           "observed_at_utc": inputs["observed_at_utc"], "published": False}
    now = datetime.fromisoformat(inputs["observed_at_utc"])+timedelta(hours=5)
    result = replay_archive({}, [row], symbol="XAUUSD", now=now, limit=3, extra_cost_points=10)
    assert result["frozen_replays"] == {"matched": 1, "mismatched": 0, "unreplayable": 0}
    assert result["evaluated"] == 0
    assert result["full_policy_horizons"][1]["horizon_minutes"] == 60


def test_archive_jobs_coalesce_progress_and_recover_completed_result(tmp_path, monkeypatch):
    from threading import Event
    from app.services.shadow_research import ShadowValidationService
    from app.storage.database import initialize_database
    from app.services import historical_replay
    import time
    path = tmp_path / "jobs.db"
    initialize_database(path)
    entered, release = Event(), Event()
    def replay(*args, on_progress, **kwargs):
        on_progress("HISTORICAL_COORDINATOR", 1, 3)
        entered.set()
        assert release.wait(5)
        return {"evaluated": 3}
    monkeypatch.setattr(historical_replay, "replay_archive", replay)
    service = ShadowValidationService(path)
    try:
        job = service.start_archive_job("Broker-A", "XAUUSD", limit=3, extra_cost_points=10)
        assert entered.wait(2)
        assert service.start_archive_job("Broker-A", "XAUUSD", limit=3, extra_cost_points=10)["job_id"] == job["job_id"]
        import pytest
        with pytest.raises(RuntimeError, match="DIFFERENT_PARAMETERS"):
            service.start_archive_job("Broker-A", "XAUUSD", limit=3, extra_cost_points=20)
        status = service.archive_job_status(job["job_id"], "Broker-A", "XAUUSD")
        assert status["progress"]["completed"] == 1
        assert service.archive_job_status(job["job_id"], "Other", "XAUUSD") is None
        release.set()
        for _ in range(200):
            status = service.archive_job_status(job["job_id"], "Broker-A", "XAUUSD")
            if status["job_state"] != "RUNNING":
                break
            time.sleep(.01)
        assert status["job_state"] == "COMPLETE"
        restored = ShadowValidationService(path).archive_job_status(job["job_id"], "Broker-A", "XAUUSD")
        assert restored["job_state"] == "COMPLETE"
        assert restored["result"]["evaluated"] == 3
    finally:
        release.set()
        service.close()


def test_archive_jobs_preserve_failure_and_interruption_after_restart(tmp_path):
    from app.services.shadow_research import ShadowValidationService
    from app.storage.intelligence import record_experiment
    from app.storage.database import initialize_database
    path = tmp_path / "jobs.db"
    initialize_database(path)
    service = ShadowValidationService(path)
    record_experiment(path, broker="Broker-A", symbol="XAUUSD", kind="ARCHIVE_REPLAY_JOB_CREATED", payload={"job_id": "interrupted"})
    assert service.archive_job_status("interrupted", "Broker-A", "XAUUSD")["job_state"] == "INTERRUPTED_SERVER_RESTART"
    record_experiment(path, broker="Broker-A", symbol="XAUUSD", kind="ARCHIVE_REPLAY_JOB_FAILURE", payload={"job_id": "failed", "error_type": "ValueError"})
    status = service.archive_job_status("failed", "Broker-A", "XAUUSD")
    assert status["job_state"] == "FAILED"
    assert status["error"] == "ValueError"
