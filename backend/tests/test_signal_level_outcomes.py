from datetime import UTC, datetime, timedelta

import pytest

from app.schemas.market import Candle
from app.services.signal_outcomes import assess_levels, enrich_signal_history, summarize_outcomes
from app.storage.database import record_signal_history, store_completed_candles


START = datetime(2026, 11, 18, 12, tzinfo=UTC)


def signal(**changes):
    return {
        "signal_id": "auto-test", "signal_kind": "AUTOMATIC", "symbol": "XAUUSD",
        "broker_server": "Demo", "decision": "WATCH_LONG", "provided_at_utc": START,
        "expires_at_utc": START + timedelta(minutes=5),
        "reference_levels": {"entry": 100, "stop_loss": 98, "take_profit_1": 102,
                             "take_profit_2": 104, "source_candle_close_utc": START},
        **changes,
    }


def bar(minute, low=99, high=101, **changes):
    return Candle(open_time_utc=START + timedelta(minutes=minute), open=100,
                  close=100, low=low, high=high, tick_volume=5, completed=True, **changes)


def archive(database, *, timeframe, broker_server, candles, **kwargs):
    return store_completed_candles(database, source="MT5", timeframe=timeframe,
        broker_server=broker_server, candles=candles,
        timeframe_seconds=60 if timeframe == "M1" else 300, **kwargs)


def test_review_expiry_is_not_a_loss_and_tp2_can_be_observed_later():
    result = assess_levels(signal(), [bar(0), bar(5, high=102.5), bar(10, high=104.5)],
                           timeframe="M5", now=START + timedelta(minutes=15))
    assert result["review_state"] == "EXPIRED"
    assert result["state"] == "TP2_TOUCHED"
    assert result["tp1_touched_at_utc"] == START + timedelta(minutes=10)
    assert result["tp2_touched_at_utc"] == START + timedelta(minutes=15)
    assert result["stop_touched_at_utc"] is None
    assert result["tracking_end_utc"] == START + timedelta(hours=1)


def test_lifetime_followups_keep_review_expiry_separate_from_four_outcome_windows(tmp_path):
    from app.services.signal_outcomes import load_lifetime_followups
    database = tmp_path / "long-followup.db"
    archive(database, symbol="XAUUSD", timeframe="M5", broker_server="Demo",
        candles=[bar(i * 5, high=103 if i == 4 else 101) for i in range(288)],
        observed_at_utc=START + timedelta(days=1))
    result = load_lifetime_followups(database, signal(), now=START + timedelta(days=1))
    assert [item["horizon_minutes"] for item in result] == [15, 60, 240, 1440]
    assert [item["outcome"]["state"] for item in result] == ["HORIZON_ENDED", "TP1_TOUCHED", "TP1_TOUCHED", "TP1_TOUCHED"]
    assert all(item["outcome"]["review_state"] == "EXPIRED" for item in result)


def test_lifetime_followup_does_not_fabricate_data_for_wrong_broker_or_future(tmp_path):
    from app.services.signal_outcomes import load_lifetime_followups
    database = tmp_path / "isolated-followup.db"
    archive(database, symbol="XAUUSD", timeframe="M5", broker_server="Other",
        candles=[bar(i * 5, high=105) for i in range(12)], observed_at_utc=START + timedelta(hours=1))
    outcomes = load_lifetime_followups(database, signal(), now=START + timedelta(minutes=5))
    assert len(outcomes) == 4
    assert all(item["outcome"]["state"] in {"DATA_GAP", "AWAITING_DATA"} for item in outcomes)
    assert all(item["outcome"]["tp1_touched_at_utc"] is None for item in outcomes)


def test_lifetime_followup_marks_missing_source_identity_as_unavailable(tmp_path):
    from app.services.signal_outcomes import load_lifetime_followups
    results = load_lifetime_followups(tmp_path / "unused.db", signal(broker_server=None), now=START + timedelta(hours=1))
    assert all(item["outcome"]["state"] == "UNAVAILABLE" for item in results)
    assert all("SOURCE_IDENTITY_UNAVAILABLE" in item["outcome"]["reason_codes"] for item in results)


def test_lifetime_followup_can_read_full_day_of_minute_bars(tmp_path):
    from app.services.signal_outcomes import load_lifetime_followups
    database = tmp_path / "minute-day.db"
    archive(database, symbol="XAUUSD", timeframe="M1", broker_server="Demo",
        candles=[bar(i, high=103 if i == 100 else 101) for i in range(1440)],
        observed_at_utc=START + timedelta(days=1))
    daily = load_lifetime_followups(database, signal(), now=START + timedelta(days=1))[-1]["outcome"]
    assert daily["timeframe"] == "M1"
    assert daily["observed_bars"] == daily["expected_bars"] == 1440
    assert daily["state"] == "TP1_TOUCHED"


def test_stop_before_later_targets_is_not_relabelled_a_win():
    result = assess_levels(signal(), [bar(0, low=97), bar(5, high=105)], timeframe="M5",
                           now=START + timedelta(minutes=10))
    assert result["state"] == "SL_TOUCHED"
    assert result["tp2_touched_at_utc"] is not None
    assert result["first_barrier"] == "SL"


def test_tp1_then_stop_is_visible_instead_of_simple_success():
    result = assess_levels(signal(), [bar(0, high=103), bar(5, low=97)], timeframe="M5",
                           now=START + timedelta(minutes=10))
    assert result["state"] == "TP1_THEN_SL"


def test_same_bar_stop_and_target_is_ambiguous_not_an_assumed_win():
    result = assess_levels(signal(), [bar(0, low=97, high=105)], timeframe="M5",
                           now=START + timedelta(minutes=5))
    assert result["state"] == "AMBIGUOUS"
    assert result["first_barrier"] == "AMBIGUOUS"


def test_partial_publication_and_future_or_forming_bars_cannot_create_a_touch():
    entry = signal(provided_at_utc=START + timedelta(seconds=2))
    forming = bar(10, high=105).model_copy(update={"completed": False})
    result = assess_levels(entry, [bar(0, high=105), bar(5), forming, bar(15, high=105)],
                           timeframe="M5", now=START + timedelta(minutes=10))
    assert result["tp1_touched_at_utc"] is None
    assert result["state"] == "TRACKING"
    assert result["excluded_prefix_seconds"] == 298
    assert "PARTIAL_PUBLICATION_BAR_EXCLUDED" in result["reason_codes"]


def test_missing_bars_do_not_fabricate_an_expired_loss_or_first_barrier():
    result = assess_levels(signal(), [bar(5, high=105)], timeframe="M5",
                           now=START + timedelta(hours=1))
    assert result["state"] == "DATA_GAP"
    assert result["tp2_touched_at_utc"] is not None
    assert result["coverage_state"] == "GAPS"
    assert result["expected_bars"] == 12
    assert result["observed_bars"] == 1


def test_no_barrier_at_horizon_end_is_not_sl():
    result = assess_levels(signal(), [bar(i * 5) for i in range(12)], timeframe="M5",
                           now=START + timedelta(hours=1))
    assert result["state"] == "HORIZON_ENDED"
    assert result["entry_touched_at_utc"] == START + timedelta(minutes=5)
    assert result["stop_touched_at_utc"] is None


def test_short_signals_reverse_thresholds_and_report_excursions_not_pnl():
    entry = signal(decision="WATCH_SHORT", reference_levels={"entry": 100, "stop_loss": 102,
        "take_profit_1": 98, "take_profit_2": 96, "source_candle_close_utc": START})
    result = assess_levels(entry, [bar(0, low=95.5, high=101)], timeframe="M5",
                           now=START + timedelta(minutes=5))
    assert result["state"] == "TP2_TOUCHED"
    assert result["favorable_excursion_r"] == 2.25
    assert result["adverse_excursion_r"] == .5


@pytest.mark.parametrize("levels", [None, {"entry": float("inf")},
    {"entry": 100, "stop_loss": 101, "take_profit_1": 102, "take_profit_2": 104}])
def test_missing_or_invalid_levels_are_unavailable(levels):
    result = assess_levels(signal(reference_levels=levels), [bar(0)], timeframe="M5", now=START)
    assert result["state"] == "UNAVAILABLE"


def test_overlapping_signals_are_counted_as_one_evidence_cluster_not_independent_wins():
    entries = [signal(signal_id=f"auto-{i}", provided_at_utc=START + timedelta(minutes=i * 5),
                      forward_outcome={"directional_state": "ADVERSE"}) for i in range(3)]
    summary = summarize_outcomes(entries)
    assert summary["automatic_signals"] == 3
    assert summary["overlapping_clusters"] == 1
    assert summary["adverse_closes"] == 3
    assert summary["performance_state"] == "INSUFFICIENT_INDEPENDENT_EVIDENCE"
    assert "OVERLAPPING_SIGNALS_NOT_INDEPENDENT" in summary["reason_codes"]


def test_opposite_direction_watches_overlapping_same_market_are_not_independent_clusters():
    entries = [signal(signal_id="long"), signal(signal_id="short", decision="WATCH_SHORT",
        provided_at_utc=START + timedelta(minutes=5))]
    assert summarize_outcomes(entries)["overlapping_clusters"] == 1


def test_history_enrichment_uses_same_broker_archive_and_preserves_frozen_payload(tmp_path):
    database = tmp_path / "history.db"
    payload = {"broker_server": "Demo", "watch": {
        "expires_at_utc": (START + timedelta(minutes=5)).isoformat(),
        "reference_levels": {**signal()["reference_levels"], "source_candle_close_utc": START.isoformat()},
    }}
    record_signal_history(database, signal_id="auto-test", provided_at_utc=START, symbol="XAUUSD",
        source="MT5", source_timestamp_utc=START, data_status="LIVE",
        analysis_mode="AUTOMATIC_RESEARCH_WATCH_V1", decision="WATCH_LONG",
        market_context="UPWARD_STRUCTURE", summary="Frozen", event_risk_state="CLEAR",
        paper_status="NOT_CREATED", input_fingerprint="unchanged", reason_codes=[], payload=payload)
    for broker, high in [("Other", 105), ("Demo", 101)]:
        archive(database, symbol="XAUUSD", timeframe="M5", broker_server=broker,
                                 candles=[bar(i * 5, high=high) for i in range(12)], observed_at_utc=START + timedelta(hours=1))
    entries, summary = enrich_signal_history(database, symbol="XAUUSD", broker_server="Demo",
                                             now=START + timedelta(hours=1), limit=50, offset=0)
    assert entries[0]["level_outcome"]["state"] == "HORIZON_ENDED"
    assert entries[0]["input_fingerprint"] == "unchanged"
    assert summary["automatic_signals"] == 1
    other, _ = enrich_signal_history(database, symbol="XAUUSD", broker_server="Other", now=START, limit=50, offset=0)
    assert other == []


def test_minute_archive_is_preferred_only_when_coverage_is_complete(tmp_path):
    database = tmp_path / "history.db"
    # A false target on another broker must never become evidence; an incomplete
    # M1 archive must not displace a complete M5 archive.
    from app.services.signal_outcomes import load_level_outcome
    archive(database, symbol="XAUUSD", timeframe="M5", broker_server="Demo",
        candles=[bar(i * 5) for i in range(12)], observed_at_utc=START + timedelta(hours=1))
    archive(database, symbol="XAUUSD", timeframe="M1", broker_server="Demo",
        candles=[bar(0, high=105)], observed_at_utc=START + timedelta(hours=1))
    result = load_level_outcome(database, signal(), now=START + timedelta(hours=1))
    assert result["timeframe"] == "M5"
    assert result["tp1_touched_at_utc"] is None


def test_history_route_exposes_scoped_live_outcomes_and_rejects_bad_pagination(tmp_path):
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import router
    from app.schemas.market import DataStatus, QuoteResponse

    app = FastAPI()
    app.include_router(router)
    app.state.database_path = tmp_path / "route.db"
    app.state.live_service = SimpleNamespace(configured_symbol="XAUUSD",
        latest_quote=QuoteResponse(observed_at_utc=START, data_status=DataStatus.STALE),
        adapter=SimpleNamespace(connection=lambda symbol: SimpleNamespace(broker_server="Demo")))
    response = TestClient(app).get("/api/signals/history?offset=0")
    assert response.status_code == 200
    assert response.json()["broker_server"] == "Demo"
    assert response.json()["outcome_summary"]["automatic_signals"] == 0
    assert response.json()["outcome_summary"]["has_more"] is False
    assert TestClient(app).get("/api/signals/history?offset=-1").status_code == 422


def test_lifetime_route_reads_one_scoped_signal_without_fabricating_invalidation_or_forecast(tmp_path):
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import router
    from app.schemas.market import DataStatus, QuoteResponse

    database = tmp_path / "lifetime-route.db"
    record_signal_history(database, signal_id="case-1", provided_at_utc=START, symbol="XAUUSD",
        source="MT5", source_timestamp_utc=START, data_status="LIVE", analysis_mode="AUTOMATIC_RESEARCH_WATCH_V1",
        decision="WATCH_LONG", market_context="UPWARD_STRUCTURE", summary="Frozen", event_risk_state="CLEAR",
        paper_status="NOT_CREATED", input_fingerprint="test", reason_codes=[], payload={"broker_server": "Demo", "watch": {
            "expires_at_utc": (START + timedelta(minutes=5)).isoformat(),
            "reference_levels": {**signal()["reference_levels"], "source_candle_close_utc": START.isoformat()}}})
    archive(database, symbol="XAUUSD", timeframe="M5", broker_server="Demo", candles=[bar(i * 5) for i in range(12)],
        observed_at_utc=START + timedelta(hours=1))
    app = FastAPI()
    app.include_router(router)
    app.state.database_path = database
    app.state.live_service = SimpleNamespace(configured_symbol="XAUUSD",
        latest_quote=QuoteResponse(observed_at_utc=START, data_status=DataStatus.STALE),
        adapter=SimpleNamespace(connection=lambda symbol: SimpleNamespace(broker_server="Demo")))
    client = TestClient(app)
    response = client.get("/api/signals/case-1/lifetime")
    assert response.status_code == 200
    body = response.json()
    assert [item["horizon_minutes"] for item in body["followups"]] == [15, 60, 240, 1440]
    assert body["review"]["state"] == "EXPIRED"
    assert body["invalidation"]["state"] == "NOT_TRACKED"
    assert body["duration_estimate"]["state"] == "NOT_ESTABLISHED"
    assert body["case_context"] is None
    app.state.live_service.adapter.connection = lambda symbol: SimpleNamespace(broker_server="Other")
    assert client.get("/api/signals/case-1/lifetime").status_code == 404


def test_unknown_broker_cannot_claim_an_outcome_even_with_valid_levels(tmp_path):
    from app.services.signal_outcomes import load_level_outcome
    result = load_level_outcome(tmp_path / "unused.db", signal(broker_server=None), now=START + timedelta(hours=1))
    assert result["state"] == "UNAVAILABLE"
    assert "SOURCE_IDENTITY_UNAVAILABLE" in result["reason_codes"]


def test_minute_evidence_preserves_distinct_bar_order_and_ignores_publication_prefix(tmp_path):
    from app.services.signal_outcomes import load_level_outcome
    database = tmp_path / "minute.db"
    minute_bars = [bar(i, high=103 if i == 1 else 101, low=97 if i == 2 else 99) for i in range(60)]
    archive(database, symbol="XAUUSD", timeframe="M1", broker_server="Demo", candles=minute_bars,
            observed_at_utc=START + timedelta(hours=1))
    result = load_level_outcome(database, signal(provided_at_utc=START + timedelta(seconds=2)), now=START + timedelta(hours=1))
    assert result["timeframe"] == "M1"
    assert result["state"] == "TP1_THEN_SL"
    assert result["observed_bars"] == 59
    assert result["excluded_prefix_seconds"] == 58


def test_scoped_history_pagination_does_not_lose_or_mix_signals(tmp_path):
    database = tmp_path / "pages.db"
    for i, broker in enumerate(["Demo", "Other", "Demo"]):
        record_signal_history(database, signal_id=f"auto-{i}", provided_at_utc=START + timedelta(minutes=i * 5),
            symbol="XAUUSD", source="MT5", source_timestamp_utc=START, data_status="LIVE",
            analysis_mode="AUTOMATIC_RESEARCH_WATCH_V1", decision="WATCH_LONG", market_context="UPWARD_STRUCTURE",
            summary="Frozen", event_risk_state="CLEAR", paper_status="NOT_CREATED", input_fingerprint=str(i),
            reason_codes=[], payload={"broker_server": broker, "watch": {}})
    first, summary = enrich_signal_history(database, symbol="XAUUSD", broker_server="Demo", now=START, limit=1)
    assert [item["signal_id"] for item in first] == ["auto-2"]
    assert summary["has_more"] is True
    second, summary = enrich_signal_history(database, symbol="XAUUSD", broker_server="Demo", now=START, limit=1, offset=1)
    assert [item["signal_id"] for item in second] == ["auto-0"]
    assert summary["has_more"] is False
