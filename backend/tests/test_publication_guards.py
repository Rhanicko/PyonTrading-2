import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.schemas.market import (DataStatus, LiveResearchWatchResponse, QuoteResponse, ResearchReferenceLevels,
    ResearchResponse, ResearchSignalProof, ResearchSignalProofCheck)
from app.services.pipeline import ResearchPipeline
from app.storage.database import read_recent_signal_history


BASE = datetime(2026, 11, 19, tzinfo=UTC)


@pytest.fixture
def publication(tmp_path, monkeypatch):
    state = {"now": BASE + timedelta(seconds=2), "broker": "Demo", "symbol": "XAUUSD"}
    state["quote"] = QuoteResponse(symbol="XAUUSD", observed_at_utc=BASE + timedelta(milliseconds=500),
        source_timestamp_utc=BASE, tick_age_seconds=.5, data_status=DataStatus.LIVE, bid=99.8, ask=100)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return state["now"]

    monkeypatch.setattr("app.services.pipeline.datetime", Clock)
    monkeypatch.setattr("app.storage.database.datetime", Clock)
    adapter = SimpleNamespace(connection=lambda symbol: SimpleNamespace(data_status=DataStatus.LIVE, broker_server=state["broker"]))
    path = tmp_path / "publications.db"
    pipeline = ResearchPipeline(adapter, None, None, path, lambda: state["symbol"])
    pipeline._broker_servers["XAUUSD"] = "Demo"
    watch = LiveResearchWatchResponse(symbol="XAUUSD", observed_at_utc=BASE + timedelta(seconds=1),
        data_status=DataStatus.LIVE, lifecycle="ACTIVE_RESEARCH_WATCH", direction="LONG_CONTEXT",
        active_from_utc=BASE, expires_at_utc=BASE + timedelta(minutes=5), summary="Qualified frozen watch",
        reference_levels=ResearchReferenceLevels(entry=100, stop_loss=98, take_profit_1=102, take_profit_2=104,
            source_candle_close_utc=BASE, quote_observed_at_utc=BASE + timedelta(milliseconds=500)),
        signal_proof=ResearchSignalProof(publication_state="ELIGIBLE",
            checks=[ResearchSignalProofCheck(code="FRESH_BROKER_QUOTE", passed=True, detail="Fresh source")]))
    response = ResearchResponse(symbol="XAUUSD", observed_at_utc=watch.observed_at_utc,
        data_status=DataStatus.LIVE, evidence_observations=1, live_research_watch=watch)
    yield pipeline, path, response, state
    asyncio.run(pipeline.stop())


@pytest.mark.parametrize("case", ["review_expired", "quote_aged", "inconsistent_proof", "broker_changed", "symbol_changed", "anchor_mismatch", "future_quote", "tick_aged_since_receipt"])
def test_delayed_or_inconsistent_research_cannot_publish_as_a_current_signal(publication, case):
    pipeline, path, response, state = publication
    watch = response.live_research_watch
    if case == "review_expired":
        state["now"] = BASE + timedelta(minutes=6)
    elif case == "quote_aged":
        state["now"] = BASE + timedelta(seconds=10)
    elif case == "inconsistent_proof":
        watch.signal_proof.checks[0].passed = False
    elif case == "broker_changed":
        state["broker"] = "Other"
    elif case == "symbol_changed":
        state["symbol"] = "OtherGold"
    elif case == "anchor_mismatch":
        watch.reference_levels.source_candle_close_utc = BASE - timedelta(minutes=5)
    elif case == "future_quote":
        watch.reference_levels.quote_observed_at_utc = BASE + timedelta(minutes=3)
    elif case == "tick_aged_since_receipt":
        state["quote"] = state["quote"].model_copy(update={"source_timestamp_utc": BASE - timedelta(seconds=4.3), "tick_age_seconds": 4.8})
    pipeline._record_eligible_signal("XAUUSD", BASE - timedelta(minutes=5), BASE + timedelta(seconds=1), response, quote_snapshot=state["quote"])
    assert read_recent_signal_history(path, symbol="XAUUSD", limit=10) == []


def test_actual_publication_time_is_distinct_from_the_frozen_analysis_time(publication):
    pipeline, path, response, state = publication
    pipeline._record_eligible_signal("XAUUSD", BASE - timedelta(minutes=5), BASE + timedelta(seconds=1), response, quote_snapshot=state["quote"])
    entries = read_recent_signal_history(path, symbol="XAUUSD", limit=10)
    assert len(entries) == 1
    assert datetime.fromisoformat(entries[0]["provided_at_utc"]) == state["now"]
    assert entries[0]["reference_levels"]["quote_observed_at_utc"] == "2026-11-19T00:00:00.500000Z"


def test_qualified_publication_rolls_back_if_atomic_review_fails(publication):
    from app.storage.connection import unit_of_work
    from app.storage.database import initialize_database
    pipeline, path, response, state = publication
    initialize_database(path)
    with pytest.raises(RuntimeError, match="after publication"):
        with unit_of_work(path):
            pipeline._record_eligible_signal("XAUUSD", BASE - timedelta(minutes=5), state["now"], response, quote_snapshot=state["quote"])
            assert pipeline._last_publication_check["state"] == "ELIGIBLE_RECORDED"
            raise RuntimeError("after publication")
    assert read_recent_signal_history(path, symbol="XAUUSD", limit=10) == []


def test_publication_freezes_case_context_without_inventing_missing_market_fields(publication):
    pipeline, path, response, state = publication
    pipeline._record_eligible_signal("XAUUSD", BASE - timedelta(minutes=5), BASE + timedelta(seconds=1), response, quote_snapshot=state["quote"])
    case = read_recent_signal_history(path, symbol="XAUUSD", limit=10)[0]["case_context"]
    assert case["captured_at_utc"] == "2026-11-19T00:00:01Z"
    assert case["session_regime"] is None
    assert case["quote"]["bid"] == 99.8
    assert case["quote"]["spread_points"] is None
    assert case["event_risk_state"] == response.event_risk_state


@pytest.mark.parametrize("case", ["connection_stall", "database_stall", "pause_before_insert"])
def test_last_moment_delays_or_pause_cannot_bypass_publication_guards(publication, monkeypatch, case):
    from app.services import pipeline as module
    from app.storage.database import write_operation_control
    pipeline, path, response, state = publication
    if case == "connection_stall":
        def delayed_connection(symbol):
            state["now"] = BASE + timedelta(minutes=6)
            return SimpleNamespace(data_status=DataStatus.LIVE, broker_server="Demo")
        pipeline.adapter.connection = delayed_connection
    else:
        original = module.record_signal_history
        def delayed_insert(*args, **kwargs):
            if case == "database_stall":
                state["now"] = BASE + timedelta(minutes=6)
            else:
                write_operation_control(path, key="research_pipeline_enabled", value="false", actor="test", action="PAUSE")
            return original(*args, **kwargs)
        monkeypatch.setattr(module, "record_signal_history", delayed_insert)
    pipeline._record_eligible_signal("XAUUSD", BASE - timedelta(minutes=5), BASE + timedelta(seconds=1), response, quote_snapshot=state["quote"])
    assert read_recent_signal_history(path, symbol="XAUUSD", limit=10) == []


@pytest.mark.parametrize("capture_result", ["failure", "duplicate"])
def test_signal_is_not_published_before_its_replay_evidence_is_durably_recorded(publication, monkeypatch, capture_result):
    from app.schemas.market import EventsResponse, TimeframeEvidence
    from app.storage.database import enqueue_research_job, claim_next_research_job
    pipeline, path, response, state = publication
    anchor = BASE - timedelta(minutes=5)
    response.analysis_timeframes = [TimeframeEvidence(timeframe="M5", window_label="test", required_completed_candles=1,
        completed_candles=1, data_status=DataStatus.LIVE, source_timestamp_utc=BASE)]
    pipeline.calendar = SimpleNamespace(upcoming_usd_events=lambda: EventsResponse(observed_at_utc=BASE,
        data_status=DataStatus.LIVE, source_url="https://example.test/calendar"))
    pipeline.coordinator = SimpleNamespace(snapshot=lambda *args, **kwargs: response)
    def failed_capture(*args, **kwargs):
        if capture_result == "failure":
            raise RuntimeError("DECISION_STORAGE_FAILED")
        return False
    monkeypatch.setattr("app.storage.intelligence.record_decision", failed_capture)
    enqueue_research_job(path, job_id="capture-job", job_type="TEST", symbol="XAUUSD", anchor_time_utc=anchor,
        created_at_utc=BASE, payload={"broker_server": "Demo"})
    job = claim_next_research_job(path)
    quote = state["quote"]
    if capture_result == "failure":
        with pytest.raises(RuntimeError, match="DECISION_STORAGE_FAILED"):
            pipeline._run_research_job(job, state["now"], quote)
    else:
        pipeline._run_research_job(job, state["now"], quote)
    assert read_recent_signal_history(path, symbol="XAUUSD", limit=10) == []
