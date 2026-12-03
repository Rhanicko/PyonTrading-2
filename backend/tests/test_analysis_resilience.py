"""Failures must not strand research jobs or make invalid evidence look ready."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import sqlite3
import time

import pytest


def await_archive(service, job):
    deadline = time.monotonic()+5
    while time.monotonic() < deadline:
        status = service.archive_job_status(job["job_id"], "Broker-A", "XAUUSD")
        if status["job_state"] != "RUNNING":
            return status
        time.sleep(.01)
    pytest.fail("Archive job did not resolve within the bounded test window")


def test_archive_creation_storage_failure_does_not_leave_unscheduled_running_job(tmp_path, monkeypatch):
    from app.services import shadow_research as module
    service = module.ShadowValidationService(tmp_path / "job.db")
    original = module.record_experiment
    def unavailable(*args, **kwargs):
        raise sqlite3.OperationalError("injected temporary storage outage")
    monkeypatch.setattr(module, "record_experiment", unavailable)
    with pytest.raises(sqlite3.OperationalError):
        service.start_archive_job("Broker-A", "XAUUSD", limit=1, extra_cost_points=10)
    monkeypatch.setattr(module, "record_experiment", original)
    try:
        retry = service.start_archive_job("Broker-A", "XAUUSD", limit=1, extra_cost_points=10)
        assert await_archive(service, retry)["job_state"] == "COMPLETE"
    finally:
        service.close()


def test_archive_executor_rejection_is_failed_and_retry_can_schedule_real_work(tmp_path):
    from app.services.shadow_research import ShadowValidationService
    service = ShadowValidationService(tmp_path / "executor.db")
    executor = ThreadPoolExecutor(max_workers=1)
    executor.shutdown(wait=True)
    service._executor = executor
    with pytest.raises(RuntimeError):
        service.start_archive_job("Broker-A", "XAUUSD", limit=1, extra_cost_points=10)
    try:
        retry = service.start_archive_job("Broker-A", "XAUUSD", limit=1, extra_cost_points=10)
        assert await_archive(service, retry)["job_state"] == "COMPLETE"
    finally:
        service.close()


@pytest.mark.parametrize("known", ["not-a-timestamp", "2026-11-16T12:00:00", "2026-11-16T15:00:00+00:00"])
def test_invalid_or_future_official_actual_timing_is_rejected_without_crashing_news(known):
    from app.services.news_confirmation import eligible_official
    from app.schemas.market import CalendarEvent
    now = datetime(2026, 11, 16, 14, tzinfo=UTC)
    event = CalendarEvent(title="Initial Jobless Claims", currency="USD", impact="High",
        event_time_utc=now-timedelta(hours=1), event_time_manila=now-timedelta(hours=1), source_url="https://example.test/calendar")
    official = {"state": "PUBLISHED_REFERENCE", "actual": 200000, "known_at_utc": known, "retrieved_at_utc": now.isoformat()}
    assert eligible_official(official, event, now) is False
