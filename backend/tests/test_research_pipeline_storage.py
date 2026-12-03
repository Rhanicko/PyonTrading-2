from datetime import UTC, datetime, timedelta

from app.schemas.market import Candle, SignalHistoryEntry
from app.storage.database import (
    claim_next_research_job,
    complete_research_job,
    count_completed_candles,
    enqueue_research_job,
    read_completed_candles,
    read_pipeline_summary,
    read_recent_signal_history,
    read_pending_signal_followups,
    record_model_version,
    record_outcome_label,
    record_signal_history,
    record_signal_followup,
    record_strategy_journal_events,
    read_recent_strategy_journal_events,
    record_research_run,
    store_completed_candles,
    initialize_database,
    fail_research_job,
    recover_interrupted_research_jobs,
)


def candle(index: int, *, completed: bool = True) -> Candle:
    return Candle(
        open_time_utc=datetime(2026, 10, 20, tzinfo=UTC) + timedelta(minutes=index * 5),
        open=4100 + index,
        high=4101 + index,
        low=4099 + index,
        close=4100.5 + index,
        tick_volume=10 + index,
        real_volume=index,
        spread_points=30,
        completed=completed,
    )


def test_failed_job_retries_are_bounded_and_source_scoped(tmp_path):
    path = tmp_path / "retries.db"
    anchor = datetime(2026, 11, 17, tzinfo=UTC)
    def enqueue(payload):
        enqueue_research_job(path, job_id="original", job_type="TEST", symbol="XAUUSD",
                             anchor_time_utc=anchor, created_at_utc=anchor, payload=payload)

    source = {"broker_server": "Demo-A", "feature_set_version": "test-policy"}
    enqueue(source)
    job = claim_next_research_job(path)
    fail_research_job(path, job_id=job["job_id"], reason_codes=["SOURCE_ERROR"])
    enqueue({**source, "broker_server": "Demo-B"})
    assert claim_next_research_job(path) is None
    enqueue({**source, "feature_set_version": "other-policy"})
    assert claim_next_research_job(path) is None
    for _ in range(2):
        enqueue(source)
        job = claim_next_research_job(path)
        assert job is not None
        fail_research_job(path, job_id=job["job_id"], reason_codes=["SOURCE_ERROR"])
    enqueue(source)
    assert claim_next_research_job(path) is None


def test_pipeline_status_retains_latest_failed_job_reason_after_restarts(tmp_path):
    path = tmp_path / "failure-status.db"
    anchor = datetime(2026, 11, 17, tzinfo=UTC)
    enqueue_research_job(path, job_id="failed", job_type="TEST", symbol="XAUUSD",
                         anchor_time_utc=anchor, created_at_utc=anchor, payload={})
    claim_next_research_job(path)
    fail_research_job(path, job_id="failed", reason_codes=["RESEARCH_WORKER_ERROR", "OperationalError", "SQLITE_BUSY"])
    failure = read_pipeline_summary(path, symbol="XAUUSD")["latest_failed_job"]
    assert failure["anchor_time_utc"] == anchor.isoformat()
    assert failure["completed_at_utc"]
    assert failure["reason_codes"] == ["RESEARCH_WORKER_ERROR", "OperationalError", "SQLITE_BUSY"]
    enqueue_research_job(path, job_id="retry", job_type="TEST", symbol="XAUUSD",
                         anchor_time_utc=anchor, created_at_utc=anchor, payload={})
    assert claim_next_research_job(path) is not None
    complete_research_job(path, job_id="failed", reason_codes=[])
    assert read_pipeline_summary(path, symbol="XAUUSD")["latest_failed_job"] == failure
    assert read_pipeline_summary(path, symbol="EURUSD")["latest_failed_job"] is None


def test_partially_persisted_review_is_not_recomputed_after_failure(tmp_path):
    path = tmp_path / "partial.db"
    anchor = datetime(2026, 11, 17, tzinfo=UTC)
    kwargs = dict(job_id="partial", job_type="TEST", symbol="XAUUSD", anchor_time_utc=anchor,
                  created_at_utc=anchor, payload={"broker_server": "Demo-A"})
    enqueue_research_job(path, **kwargs)
    claim_next_research_job(path)
    record_research_run(path, run_id="persisted", job_id="partial", observed_at_utc=anchor,
                        symbol="XAUUSD", anchor_time_utc=anchor, trigger="COMPLETED_M5_BAR",
                        data_status="LIVE", feature_set_version="test", source_statuses={},
                        response={}, reason_codes=[])
    fail_research_job(path, job_id="partial", reason_codes=["LATER_PERSISTENCE_FAILED"])
    enqueue_research_job(path, **kwargs)
    assert claim_next_research_job(path) is None


def test_restart_does_not_recompute_legacy_interrupted_job_with_a_persisted_run(tmp_path):
    import sqlite3
    path = tmp_path / "interrupted-partial.db"
    anchor = datetime(2026, 11, 17, tzinfo=UTC)
    enqueue_research_job(path, job_id="partial", job_type="TEST", symbol="XAUUSD",
                         anchor_time_utc=anchor, created_at_utc=anchor, payload={"broker_server": "Demo-A"})
    claim_next_research_job(path)
    record_research_run(path, run_id="persisted", job_id="partial", observed_at_utc=anchor,
                        symbol="XAUUSD", anchor_time_utc=anchor, trigger="COMPLETED_M5_BAR",
                        data_status="LIVE", feature_set_version="test", source_statuses={}, response={}, reason_codes=[])
    recover_interrupted_research_jobs(path)
    assert claim_next_research_job(path) is None
    with sqlite3.connect(path) as db:
        state, reasons = db.execute("SELECT state, reason_codes_json FROM research_jobs").fetchone()
    assert state == "INVALIDATED"
    assert "LEGACY_PARTIAL_REVIEW_REQUIRES_AUDIT" in reasons


def test_publication_deadline_check_works_within_atomic_worker_review(tmp_path):
    from app.storage.connection import unit_of_work
    path = tmp_path / "atomic-publication.db"
    initialize_database(path)
    now = datetime.now(UTC)
    with unit_of_work(path):
        assert record_signal_history(
            path, signal_id="atomic-signal", provided_at_utc=now, symbol="XAUUSD", source="TEST",
            source_timestamp_utc=now, data_status="LIVE", analysis_mode="AUTOMATIC_RESEARCH_WATCH_V1",
            decision="WATCH_LONG", market_context="TEST", summary="test", event_risk_state="CLEAR",
            paper_status="NOT_CREATED", input_fingerprint="test", reason_codes=[], payload={},
            publication_deadline_utc=now + timedelta(minutes=1), quote_observed_at_utc=now,
            publication_tick_timestamp_utc=now,
        )
    assert len(read_recent_signal_history(path, symbol="XAUUSD", limit=10)) == 1


def test_completed_candles_are_immutable_and_exclude_forming_bar(tmp_path):
    database = tmp_path / "research.db"
    observed_at = datetime(2026, 10, 21, tzinfo=UTC)
    candles = [candle(0), candle(1), candle(2, completed=False)]

    inserted = store_completed_candles(
        database,
        source="MT5",
        broker_server=None,
        symbol="XAUUSD",
        timeframe="M5",
        candles=candles,
        timeframe_seconds=300,
        observed_at_utc=observed_at,
    )

    assert inserted == 2
    assert count_completed_candles(database, symbol="XAUUSD", timeframe="M5") == 2
    assert store_completed_candles(
        database,
        source="MT5",
        broker_server=None,
        symbol="XAUUSD",
        timeframe="M5",
        candles=candles,
        timeframe_seconds=300,
        observed_at_utc=observed_at + timedelta(minutes=1),
    ) == 0

    persisted = read_completed_candles(database, symbol="XAUUSD", timeframe="M5", limit=10)
    assert [item.open_time_utc for item in persisted] == [candles[0].open_time_utc, candles[1].open_time_utc]
    assert persisted[0].close == candles[0].close
    assert all(item.completed for item in persisted)


def test_research_job_claim_completion_and_immutable_records(tmp_path):
    database = tmp_path / "research.db"
    anchor = datetime(2026, 10, 21, tzinfo=UTC)
    enqueue_research_job(
        database,
        job_id="job-1",
        job_type="RESEARCH_SNAPSHOT",
        symbol="XAUUSD",
        anchor_time_utc=anchor,
        created_at_utc=anchor,
        payload={"timeframes": ["M5", "M15", "H1", "H4"]},
    )
    enqueue_research_job(
        database,
        job_id="job-duplicate",
        job_type="RESEARCH_SNAPSHOT",
        symbol="XAUUSD",
        anchor_time_utc=anchor,
        created_at_utc=anchor,
        payload={},
    )

    job = claim_next_research_job(database)
    assert job is not None
    assert job["job_id"] == "job-1"
    assert job["anchor_time_utc"] == anchor
    assert claim_next_research_job(database) is None

    record_research_run(
        database,
        run_id="run-1",
        job_id=job["job_id"],
        observed_at_utc=anchor,
        symbol="XAUUSD",
        anchor_time_utc=anchor,
        trigger="COMPLETED_M5_BAR",
        data_status="LIVE",
        feature_set_version="mtf-research-v1",
        source_statuses={"M5": "LIVE"},
        response={"market_state": "NO TRADE"},
        reason_codes=["NOT_A_TRADE_SIGNAL"],
    )
    record_outcome_label(
        database,
        run_id="run-1",
        label_version="m5-close-direction-v1",
        horizon_bars=12,
        anchor_close=4100.0,
        outcome_close=4102.5,
        labelled_at_utc=anchor + timedelta(hours=1),
    )
    record_model_version(
        database,
        model_version_id="model-1",
        created_at_utc=anchor,
        model_kind="DETERMINISTIC_STRATEGY_CALIBRATION",
        model_version="training-v1",
        state="REVIEW_REQUIRED",
        symbol="XAUUSD",
        timeframe="M5",
        dataset_start_utc=anchor,
        dataset_end_utc=anchor,
        dataset_candles=0,
        feature_set_version="mtf-research-v1",
        metrics={},
        payload={},
        reason_codes=["NO_MODEL_PROMOTION"],
    )
    complete_research_job(database, job_id=job["job_id"], reason_codes=["NOT_A_TRADE_SIGNAL"])

    assert claim_next_research_job(database) is None


def test_future_timestamp_archive_is_quarantined_on_guard_migration(tmp_path):
    import sqlite3

    database = tmp_path / "research.db"
    initialize_database(database)
    future_open = datetime.now(UTC) + timedelta(hours=3)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "INSERT INTO market_candles("
            "source, broker_server, symbol, timeframe, open_time_utc, close_time_utc, open, high, low, close, "
            "tick_volume, real_volume, spread_points, observed_at_utc"
            ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "MT5", "MetaQuotes-Demo", "XAUUSD", "M5", future_open.isoformat(),
                (future_open + timedelta(minutes=5)).isoformat(), 4100.0, 4101.0, 4099.0, 4100.5,
                10, 0, 30, datetime.now(UTC).isoformat(),
            ),
        )
        connection.execute("DELETE FROM schema_migrations WHERE version = 2")
        connection.commit()

    initialize_database(database)

    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT COUNT(*) FROM market_candles").fetchone()[0] == 0
        assert connection.execute("SELECT COUNT(*) FROM quarantined_market_candles").fetchone()[0] == 1
        assert connection.execute("SELECT reason_code FROM source_data_quarantines").fetchone()[0] == "FUTURE_BROKER_TIMESTAMP"


def test_strategy_module_journal_is_append_only_by_decision_time_and_version(tmp_path):
    database = tmp_path / "research.db"
    observed = datetime(2026, 10, 23, tzinfo=UTC)
    event = {
        "strategy_id": "VWAP_VOLUME_MOMENTUM",
        "strategy_version": "vwap-tick-proxy-momentum-v1",
        "state": "OBSERVING",
        "direction": "ABSTAIN",
        "data_sources": ["BROKER_TICK_PROXY"],
        "reason_codes": ["COMPLETED_CANDLES_ONLY"],
    }

    assert record_strategy_journal_events(
        database, observed_at_utc=observed, symbol="XAUUSD", candle_open_utc=observed,
        disposition="REVIEW_REQUIRED", modules=[event],
    ) == 1
    assert record_strategy_journal_events(
        database, observed_at_utc=observed + timedelta(minutes=5), symbol="XAUUSD", candle_open_utc=observed,
        disposition="REJECTED", modules=[event],
    ) == 0

    records = read_recent_strategy_journal_events(database, symbol="XAUUSD")
    assert len(records) == 1
    assert records[0]["disposition"] == "REVIEW_REQUIRED"
    assert records[0]["data_sources"] == ["BROKER_TICK_PROXY"]


def test_signal_history_retains_the_exact_user_visible_research_result(tmp_path):
    database = tmp_path / "research.db"
    observed = datetime(2026, 10, 23, tzinfo=UTC)
    record_signal_history(
        database, signal_id="signal-1", provided_at_utc=observed, symbol="XAUUSD",
        source="PYONTRADING2_RESEARCH_SCREEN", source_timestamp_utc=observed,
        data_status="LIVE", analysis_mode="RESEARCH_SCREEN_V4_PROFESSIONAL_MODULES",
        decision="NO_TRADE", market_context="MIXED_STRUCTURE", summary="Evidence is incomplete.",
        event_risk_state="CLEAR", paper_status="NOT_CREATED", input_fingerprint="fingerprint-1",
        reason_codes=["NO_ORDER_EXECUTION"], payload={"decision": "NO_TRADE", "gates": []},
    )

    records = read_recent_signal_history(database, symbol="XAUUSD", limit=10)

    assert len(records) == 1
    assert records[0]["signal_id"] == "signal-1"
    assert records[0]["decision"] == "NO_TRADE"
    assert records[0]["reason_codes"] == ["NO_ORDER_EXECUTION"]
    assert records[0]["input_fingerprint"] == "fingerprint-1"


def test_automatic_signal_history_is_idempotent_and_exposes_frozen_levels_and_proof(tmp_path):
    database = tmp_path / "research.db"
    observed = datetime(2026, 10, 23, tzinfo=UTC)
    payload = {
        "broker_server": "Demo-Server",
        "feature_set_version": "research-v1",
        "watch": {
            "expires_at_utc": "2026-10-23T00:05:00Z",
            "reference_levels": {"entry": 4200.3, "stop_loss": 4198.3, "take_profit_1": 4202.3, "take_profit_2": 4204.3,
                                 "source_candle_close_utc": "2026-10-23T00:00:00Z", "quote_observed_at_utc": "2026-10-23T00:00:00Z", "basis": "M5_ATR14_1R_2R_UNVALIDATED"},
            "signal_proof": {"publication_state": "ELIGIBLE", "performance_state": "UNVALIDATED", "checks": [{"code": "FRESH_BROKER_QUOTE", "passed": True, "detail": "Live quote"}], "rule_versions": ["structure-v1"], "reason_codes": ["PERFORMANCE_UNVALIDATED"]},
        },
    }
    for _ in range(2):
        record_signal_history(
            database, signal_id="auto-same-candle", provided_at_utc=observed, symbol="XAUUSD",
            source="PYONTRADING2_LIVE_RESEARCH_WATCH", source_timestamp_utc=observed,
            data_status="LIVE", analysis_mode="AUTOMATIC_RESEARCH_WATCH_V1",
            decision="WATCH_LONG", market_context="UPWARD_STRUCTURE", summary="Research watch",
            event_risk_state="NO_EVENT_IN_EXPORT", paper_status="NOT_CREATED", input_fingerprint="frozen-fingerprint",
            reason_codes=["PERFORMANCE_UNVALIDATED"], payload=payload,
        )

    records = read_recent_signal_history(database, symbol="XAUUSD", limit=10)
    assert len(records) == 1
    assert records[0]["signal_kind"] == "AUTOMATIC"
    assert records[0]["broker_server"] == "Demo-Server"
    assert records[0]["reference_levels"]["entry"] == 4200.3
    assert records[0]["signal_proof"]["performance_state"] == "UNVALIDATED"
    assert records[0]["expires_at_utc"] == "2026-10-23T00:05:00Z"
    projected = SignalHistoryEntry(**records[0])
    assert projected.signal_kind == "AUTOMATIC"
    assert projected.reference_levels is not None and projected.reference_levels.take_profit_2 == 4204.3
    assert projected.signal_proof is not None and projected.signal_proof.publication_state == "ELIGIBLE"


def test_signal_followup_is_append_only_and_keeps_the_frozen_signal_unchanged(tmp_path):
    database = tmp_path / "research.db"
    anchor = datetime(2026, 10, 23, tzinfo=UTC)
    payload = {"broker_server": "Demo-Server", "watch": {"reference_levels": {
        "entry": 4100.0, "stop_loss": 4102.0, "take_profit_1": 4098.0, "take_profit_2": 4096.0,
        "source_candle_close_utc": anchor.isoformat(), "quote_observed_at_utc": anchor.isoformat(),
    }}}
    record_signal_history(
        database, signal_id="auto-followup", provided_at_utc=anchor, symbol="XAUUSD",
        source="PYONTRADING2_LIVE_RESEARCH_WATCH", source_timestamp_utc=anchor,
        data_status="LIVE", analysis_mode="AUTOMATIC_RESEARCH_WATCH_V1",
        decision="WATCH_SHORT", market_context="DOWNWARD_STRUCTURE", summary="Frozen watch",
        event_risk_state="CLEAR", paper_status="NOT_CREATED", input_fingerprint="original",
        reason_codes=[], payload=payload,
    )
    pending = read_pending_signal_followups(database, symbol="XAUUSD")
    assert len(pending) == 1
    assert pending[0]["broker_server"] == "Demo-Server"
    assert pending[0]["anchor_close_utc"] == anchor
    for change in (2.0, -10.0):
        record_signal_followup(
            database, signal_id="auto-followup", broker_server="Demo-Server",
            anchor_close_utc=anchor, outcome_close_utc=anchor + timedelta(minutes=60),
            anchor_close=4100.0, outcome_close=4098.0, directional_change=change,
            directional_state="FAVORABLE", labelled_at_utc=anchor + timedelta(minutes=65),
        )
    assert read_pending_signal_followups(database, symbol="XAUUSD") == []
    record = read_recent_signal_history(database, symbol="XAUUSD", limit=10)[0]
    assert record["input_fingerprint"] == "original"
    assert record["forward_outcome"]["directional_change"] == 2.0
    assert record["forward_outcome"]["directional_state"] == "FAVORABLE"
    assert record["forward_outcome"]["horizon_bars"] == 12
    assert record["forward_outcome"]["source"] == "MT5_COMPLETED_M5_CANDLES"
    assert SignalHistoryEntry(**record).forward_outcome is not None

