from copy import deepcopy
from datetime import UTC, datetime, timedelta
import sqlite3

from app.services.research import ResearchCoordinator
from test_research_service import FakeAdapter, FakeCalendar, fresh_multi_timeframe_candles


def recorded(tmp_path):
    capture = {}
    response = ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "source.db").snapshot("XAUUSD", capture=capture)
    return capture, response


def test_broker_scoped_append_only_records_and_replay(tmp_path):
    from app.storage.intelligence import read_decisions, record_decision
    from app.services.intelligence_lab import verify_replay

    path = tmp_path / "lab.db"
    capture, response = recorded(tmp_path)
    anchor = response.analysis_timeframes[0].source_timestamp_utc
    assert record_decision(path, broker="Broker-A", symbol="XAUUSD", anchor=anchor, inputs=capture, response=response)
    changed = response.model_copy(update={"market_state": "NO TRADE"})
    assert not record_decision(path, broker="Broker-A", symbol="XAUUSD", anchor=anchor, inputs=capture, response=changed)
    assert record_decision(path, broker="Broker-B", symbol="XAUUSD", anchor=anchor, inputs=capture, response=response)
    rows = read_decisions(path, broker="Broker-A", symbol="XAUUSD", limit=10, include_inputs=True)
    assert len(rows) == 1
    assert rows[0]["response"] == response.model_dump(mode="json")
    assert verify_replay(rows[0])["state"] == "MATCH"
    altered = deepcopy(rows[0])
    altered["response"]["market_state"] = "DATA UNAVAILABLE"
    assert verify_replay(altered)["state"] == "MISMATCH"
    assert read_decisions(path, broker="Unknown", symbol="XAUUSD", limit=10) == []


def test_blocker_funnel_does_not_treat_ablation_as_approval(tmp_path):
    from app.services.intelligence_lab import summarize_decisions

    _capture, response = recorded(tmp_path)
    payload = response.model_dump(mode="json")
    payload["strategy_ensemble"]["decision"] = "WATCH_SHORT"
    payload["live_research_watch"]["signal_proof"]["checks"] = [
        {"code": "QUALITY", "passed": False, "detail": "missing"},
        {"code": "TRIGGER", "passed": True, "detail": "confirmed"},
    ]
    result = summarize_decisions([{"response": payload, "published": False}])
    assert result["evaluated"] == 1
    assert result["candidates"] == 1
    assert result["eligible"] == 0
    assert result["published"] == 0
    assert result["blockers"] == [{"code": "QUALITY", "failed": 1, "sole_blocker": 1}]
    assert result["probability"] is None
    assert result["ablation_mode"] == "OFFLINE_AVAILABILITY_ONLY"


def test_forward_window_is_future_only_immutable_and_broker_scoped(tmp_path):
    import pytest
    from app.storage.intelligence import freeze_forward_window

    path = tmp_path / "window.db"
    now = datetime.now(UTC)
    with pytest.raises(ValueError, match="FUTURE"):
        freeze_forward_window(path, broker="A", symbol="XAUUSD", start=now - timedelta(days=1), end=now, now=now)
    window = freeze_forward_window(path, broker="A", symbol="XAUUSD", start=now + timedelta(days=1), end=now + timedelta(days=8), now=now)
    assert window["state"] == "FROZEN_FUTURE"
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT COUNT(*) FROM intelligence_forward_windows").fetchone()[0] == 1


def test_review_events_resume_once_and_never_cross_brokers(tmp_path):
    from app.storage.intelligence import record_decision, read_events
    path = tmp_path / "events.db"
    inputs, response = recorded(tmp_path)
    anchor = response.analysis_timeframes[0].source_timestamp_utc
    record_decision(path, broker="A", symbol="XAUUSD", anchor=anchor, inputs=inputs, response=response)
    record_decision(path, broker="A", symbol="XAUUSD", anchor=anchor, inputs=inputs, response=response)
    record_decision(path, broker="B", symbol="XAUUSD", anchor=anchor, inputs=inputs, response=response)
    events = read_events(path, broker="A", symbol="XAUUSD", after_id=0)
    assert len(events) == 1
    assert events[0]["decision_id"] == response.decision_trace.decision_id
    assert read_events(path, broker="A", symbol="XAUUSD", after_id=events[0]["event_id"]) == []


def test_funnel_confirmation_requires_a_candidate_and_flags_publication_anomalies(tmp_path):
    from app.services.intelligence_lab import summarize_decisions
    _, response = recorded(tmp_path)
    payload = response.model_dump(mode="json")
    payload["strategy_ensemble"]["decision"] = "NO_TRADE"
    payload["top_down"]["state"] = "CONFIRMED"
    result = summarize_decisions([{"response": payload, "published": True}])
    assert result["candidates"] == 0
    assert result["confirmed"] == 0
    assert result["publication_anomalies"] == 1


def test_monitoring_identifies_a_trailing_outage_even_without_a_later_review():
    from app.services.intelligence_lab import summarize_monitoring
    result = summarize_monitoring([{"observed_at_utc": "2026-11-19T15:25:00+00:00"}], now=datetime(2026, 11, 19, 22, 0, tzinfo=UTC))
    assert result["state"] == "STALE_REVIEWS"
    assert result["latest_review_age_seconds"] == 23700
    assert result["cause"] == "NOT_INFERRED"


def test_monitoring_gaps_are_visible_without_inventing_a_cause_or_signal():
    from app.services.intelligence_lab import summarize_monitoring
    now = datetime(2026, 11, 16, 23, 45, tzinfo=UTC)
    rows = [{"observed_at_utc": value} for value in ["2026-11-16T23:40:00+00:00", "2026-11-16T14:20:00+00:00", "2026-11-16T14:15:00+00:00"]]
    result = summarize_monitoring(rows, now=now)
    assert result["state"] == "REVIEW_GAPS"
    assert result["longest_gap_seconds"] == 33600
    assert result["latest_review_age_seconds"] == 300
    assert result["cause"] == "NOT_INFERRED"
    assert len(result["gaps"]) == 1
    assert summarize_monitoring([], now=now)["state"] == "NO_RECORDS"
