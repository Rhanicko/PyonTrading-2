"""Synthetic capability audit. No terminal, network, orders, or live DB writes.

Expectations are literal: removing a gate, changing a direction, publishing twice,
losing replay evidence, or mixing brokers must fail these integration scenarios.
Generated databases are destroyed on fixture exit, including on assertion failure.
"""
from __future__ import annotations

import asyncio
import gc
import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import router
from app.schemas.market import CalendarEvent, Candle, DataStatus, EventsResponse, QuoteResponse
from app.services.intelligence_lab import verify_replay
from app.services.pipeline import ResearchPipeline
from app.services.research import ResearchCoordinator
from app.services.signal_outcomes import assess_levels
from app.storage.database import (claim_next_research_job, enqueue_research_job,
    read_recent_signal_history, store_completed_candles, write_operation_control)
from app.storage.intelligence import read_decisions


ANCHOR = datetime(2026, 11, 19, 0, 35, tzinfo=UTC)
BROKER = "SYNTHETIC_CAPABILITY_TEST_ONLY"
FRAME_MINUTES = {"M5": 5, "M15": 15, "H1": 60, "H4": 240, "D1": 1440, "M1": 1}
FRAME_COUNTS = {"M5": 325, "M15": 277, "H1": 253, "H4": 241, "D1": 241, "M1": 241}


def synthetic_window(frame: str, direction: int) -> list[Candle]:
    duration = timedelta(minutes=FRAME_MINUTES[frame])
    count = FRAME_COUNTS[frame]
    forming = datetime.fromtimestamp(int(ANCHOR.timestamp()) // int(duration.total_seconds()) * int(duration.total_seconds()), UTC)
    bars = []
    for index in range(count):
        opening = 4200 + direction * (index - (count - 2))
        closing = opening + direction * .8
        bars.append(Candle(open_time_utc=forming - duration * (count - 1 - index),
            open=opening, high=max(opening, closing) + 1, low=min(opening, closing) - 1,
            close=closing, tick_volume=10, spread_points=30, completed=index < count - 1))
    return bars


class SyntheticSource:
    def __init__(self):
        self.now = ANCHOR + timedelta(seconds=2)
        self.broker = BROKER
        self.status = DataStatus.LIVE
        self.frames = {frame: synthetic_window(frame, 1) for frame in FRAME_MINUTES}
        self.events = []
        self.calendar_status = DataStatus.LIVE
        self.quote_changes = {}

    def candles(self, symbol, frame, limit):
        assert symbol == "XAUUSD"
        return self.status, ["SYNTHETIC_TEST_INPUT"], self.frames[frame][-limit:]

    def quote(self, symbol):
        close = self.frames["M5"][-2].close
        return QuoteResponse(observed_at_utc=self.now, source_timestamp_utc=self.now - timedelta(milliseconds=200),
            data_status=self.status, symbol=symbol, bid=close, ask=close + .3, tick_age_seconds=.2,
            spread_points=30, point=.01, tick_size=.01, tick_value=1, contract_size=100,
            volume_min=.01, volume_max=100, volume_step=.01, reason_codes=["SYNTHETIC_TEST_INPUT"]).model_copy(update=self.quote_changes)

    def connection(self, symbol):
        return SimpleNamespace(data_status=self.status, broker_server=self.broker)

    def upcoming_usd_events(self):
        return EventsResponse(observed_at_utc=self.now, source_timestamp_utc=self.now,
            source="SYNTHETIC_CALENDAR_TEST_ONLY", source_url="https://example.test/synthetic-calendar",
            data_status=self.calendar_status, events=self.events)


@pytest.fixture
def world(monkeypatch, record_property):
    source = SyntheticSource()

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return source.now

    for module in ("app.services.pipeline", "app.services.research", "app.storage.database", "app.api.routes"):
        monkeypatch.setattr(f"{module}.datetime", Clock)
    with TemporaryDirectory(prefix="pyon-capabilities-") as scratch:
        directory = Path(scratch)
        database = directory / "synthetic-only.db"
        coordinator = ResearchCoordinator(source, source, database)
        pipeline = ResearchPipeline(source, source, coordinator, database, lambda: "XAUUSD")
        pipeline._broker_servers["XAUUSD"] = BROKER
        app = FastAPI()
        app.include_router(router)
        app.state.database_path = database
        app.state.live_service = SimpleNamespace(configured_symbol="XAUUSD", latest_quote=None, adapter=source)
        try:
            yield source, pipeline, database, app
        finally:
            asyncio.run(pipeline.stop())
            # sqlite's transaction context is not a close context. Release
            # unreachable connection cycles before Windows removes the fixture.
            gc.collect()
    assert not directory.exists(), "Synthetic database cleanup failed"
    record_property("synthetic_database_removed", True)


def run_completed_review(world):
    source, pipeline, database, _ = world
    anchor_open = ANCHOR - timedelta(minutes=5)
    enqueue_research_job(database, job_id="synthetic-review", job_type="COMPLETED_M5_BAR", symbol="XAUUSD",
        anchor_time_utc=anchor_open, created_at_utc=source.now, payload={"broker_server": BROKER})
    job = claim_next_research_job(database)
    assert job is not None
    pipeline._run_research_job(job, source.now, source.quote("XAUUSD"))
    records = read_decisions(database, broker=BROKER, symbol="XAUUSD", include_inputs=True)
    assert len(records) == 1
    assert verify_replay(records[0])["state"] == "MATCH"
    return records[0], read_recent_signal_history(database, symbol="XAUUSD", limit=50, broker_server=BROKER)


@pytest.mark.parametrize("profile,published,failed_gate", [
    ("aligned_long", 1, None), ("aligned_short", 1, None),
    ("opposing_h1", 0, "COMPLETED_MTF_ALIGNMENT"),
    ("opposing_d1", 0, "TOP_DOWN_CONFIRMATION"),
    ("missing_d1", 0, "TOP_DOWN_CONFIRMATION"),
    ("stale_tick", 0, "FRESH_BROKER_QUOTE"),
    ("wide_spread", 0, "SPREAD_BUFFER_WITHIN_ATR"),
    ("reported_spread_mismatch", 0, "SPREAD_BUFFER_WITHIN_ATR"),
    ("missing_calendar", 0, "CALENDAR_RISK_CHECKED"),
    ("high_impact_news", 0, "CALENDAR_RISK_CHECKED"),
    ("missing_m5_bar", 0, "DATA_QUALITY_CLEAR"),
    ("emergency_stop", 0, "OPERATIONS_ALLOW_PUBLICATION"),
    ("research_paused", 0, "OPERATIONS_ALLOW_PUBLICATION"),
    ("optional_m1_missing", 1, None),
])
def test_generated_market_review_runs_real_bots_replay_and_publication(world, record_property, profile, published, failed_gate):
    source, _, database, _ = world
    if profile == "aligned_short":
        source.frames = {frame: synthetic_window(frame, -1) for frame in FRAME_MINUTES}
    elif profile == "opposing_h1":
        source.frames["H1"] = synthetic_window("H1", -1)
    elif profile == "opposing_d1":
        source.frames["D1"] = synthetic_window("D1", -1)
    elif profile == "missing_d1":
        source.frames["D1"] = []
    elif profile == "optional_m1_missing":
        source.frames["M1"] = []
    elif profile == "stale_tick":
        source.quote_changes = {"data_status": DataStatus.STALE, "tick_age_seconds": 12,
                                "source_timestamp_utc": source.now - timedelta(seconds=12)}
    elif profile == "wide_spread":
        source.quote_changes = {"ask": 4202.8, "spread_points": 200}
    elif profile == "reported_spread_mismatch":
        source.quote_changes = {"spread_points": 1}
    elif profile == "missing_calendar":
        source.calendar_status = DataStatus.SOURCE_ERROR
    elif profile == "high_impact_news":
        source.events = [CalendarEvent(title="SYNTHETIC CPI TEST ONLY", currency="USD",
            impact="High", event_time_utc=source.now + timedelta(minutes=2),
            event_time_manila=source.now + timedelta(minutes=2), source_url="https://example.test/news")]
    elif profile == "missing_m5_bar":
        del source.frames["M5"][-5]
    elif profile in {"emergency_stop", "research_paused"}:
        write_operation_control(database, key="paper_kill_switch" if profile == "emergency_stop" else "research_pipeline_enabled",
            value="true" if profile == "emergency_stop" else "false", actor="synthetic-test", action="TEST_ONLY")
    record, entries = run_completed_review(world)
    response = record["response"]
    watch = response["live_research_watch"]
    failed = [check["code"] for check in watch["signal_proof"]["checks"] if not check["passed"]]
    assert len(entries) == published
    assert len(response["bots"]) == 11
    assert all(bot["decision_id"] == response["decision_trace"]["decision_id"] for bot in response["bots"])
    assert watch["signal_proof"]["publication_state"] == ("ELIGIBLE" if published else "WITHHELD")
    if failed_gate:
        assert failed_gate in failed
    if published:
        assert entries[0]["decision"] == ("WATCH_SHORT" if profile == "aligned_short" else "WATCH_LONG")
        assert entries[0]["reference_levels"] is not None
    result = {"profile": profile, "published": len(entries), "proof": watch["signal_proof"]["publication_state"],
              "failed_gates": failed, "levels": watch["reference_levels"], "bots": len(response["bots"]), "replay": "MATCH"}
    record_property("capability_result", json.dumps(result))


@pytest.mark.parametrize("direction", [1, -1], ids=["long", "short"])
@pytest.mark.parametrize("path,expected", [
    ("no_touch", "HORIZON_ENDED"), ("tp1", "TP1_TOUCHED"), ("tp2", "TP2_TOUCHED"),
    ("sl_first", "SL_TOUCHED"), ("tp1_then_sl", "TP1_THEN_SL"),
    ("same_bar", "AMBIGUOUS"), ("tp1_then_ambiguous", "AMBIGUOUS"), ("gap", "DATA_GAP"),
    ("untrusted_source", "DATA_GAP"),
])
def test_generated_signal_round_trips_typed_api_deduplicates_and_observes_outcome(world, direction, path, expected, record_property):
    source, pipeline, database, app = world
    source.frames = {frame: synthetic_window(frame, direction) for frame in FRAME_MINUTES}
    record, saved = run_completed_review(world)
    assert len(saved) == 1
    from app.schemas.market import ResearchResponse
    response = ResearchResponse.model_validate(record["response"])
    pipeline._record_eligible_signal("XAUUSD", ANCHOR - timedelta(minutes=5), source.now, response, quote_snapshot=source.quote("XAUUSD"))
    assert len(read_recent_signal_history(database, symbol="XAUUSD", limit=50)) == 1
    with TestClient(app) as client:
        payload = client.get("/api/signals/history").json()
        entry = payload["entries"][0]
        assert entry["signal_id"] == saved[0]["signal_id"]
        assert entry["reference_levels"] == record["response"]["live_research_watch"]["reference_levels"]
        assert entry["level_outcome"]["state"] == "AWAITING_DATA"
        levels = entry["reference_levels"]
        bars = []
        for minute in range(1, 60):
            price = levels["entry"]
            low, high = price - .1, price + .1
            points = []
            if path in {"tp1", "tp2", "tp1_then_sl", "tp1_then_ambiguous"} and minute == 1:
                points.append(levels["take_profit_1"] + direction * .1)
            if path == "tp2" and minute == 2 or path == "sl_first" and minute == 2:
                points.append(levels["take_profit_2"] + direction * .1)
            if path == "sl_first" and minute == 1 or path == "tp1_then_sl" and minute == 2:
                points.append(levels["stop_loss"] - direction * .1)
            if path == "same_bar" and minute == 1 or path == "tp1_then_ambiguous" and minute == 2:
                points.extend([levels["take_profit_2"] + direction * .1, levels["stop_loss"] - direction * .1])
            low, high = min(low, *points) if points else low, max(high, *points) if points else high
            if path == "gap" and minute == 2:
                continue
            bars.append(Candle(open_time_utc=ANCHOR + timedelta(minutes=minute), open=price, close=price,
                low=low, high=high, tick_volume=10, spread_points=30, completed=True))
        source.now = ANCHOR + timedelta(hours=1)
        # The production archive contract is MT5. Broker identity labels this
        # fixture synthetic; its database is isolated and removed after the test.
        store_completed_candles(database, source="OTHER_TEST_SOURCE" if path == "untrusted_source" else "MT5", symbol="XAUUSD", timeframe="M1",
            broker_server=BROKER, candles=bars, timeframe_seconds=60, observed_at_utc=source.now)
        updated = client.get("/api/signals/history").json()["entries"][0]
        assert updated["level_outcome"]["state"] == expected
        assert updated["level_outcome"]["review_state"] == "EXPIRED"
        assert updated["level_outcome"]["coverage_state"] == ("GAPS" if path in {"gap", "untrusted_source"} else "COMPLETE")
        assert updated["level_outcome"]["observed_bars"] == (0 if path == "untrusted_source" else 58 if path == "gap" else 59)
        assert updated["reference_levels"] == levels
        source.broker = "OTHER_SYNTHETIC_BROKER"
        assert client.get("/api/signals/history").json()["entries"] == []
    with closing(sqlite3.connect(database)) as connection:
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    record_property("capability_result", json.dumps({"direction": direction, "deduplicated": True,
        "typed_api_round_trip": True, "outcome": expected, "path": path, "review": "EXPIRED", "other_broker_hidden": True}))


def test_seeded_price_paths_preserve_direction_symmetry_and_ignore_future_or_forming_evidence(record_property):
    # A wrong short-side comparison or accepting future/forming bars breaks this
    # invariant. These are synthetic price observations, not broker executions.
    random = Random(20261119)
    entry = {"provided_at_utc": ANCHOR, "expires_at_utc": ANCHOR + timedelta(minutes=5),
        "decision": "WATCH_LONG", "reference_levels": {"entry": 100, "stop_loss": 98,
        "take_profit_1": 102, "take_profit_2": 104, "source_candle_close_utc": ANCHOR}}
    short = {**entry, "decision": "WATCH_SHORT", "reference_levels": {**entry["reference_levels"],
        "stop_loss": 102, "take_profit_1": 98, "take_profit_2": 96}}
    for _ in range(250):
        price = 100.0
        bars = []
        for minute in range(60):
            close = price + random.uniform(-1, 1)
            bars.append(Candle(open_time_utc=ANCHOR + timedelta(minutes=minute), open=price, close=close,
                high=max(price, close) + random.uniform(0, .8), low=min(price, close) - random.uniform(0, .8),
                tick_volume=10, completed=True))
            price = close
        reflected = [bar.model_copy(update={"open": 200 - bar.open, "close": 200 - bar.close,
            "low": 200 - bar.high, "high": 200 - bar.low}) for bar in bars]
        now = ANCHOR + timedelta(minutes=30)
        long_result = assess_levels(entry, bars, timeframe="M1", now=now)
        short_result = assess_levels(short, reflected, timeframe="M1", now=now)
        assert long_result == short_result
        contaminated = [*bars, bars[0].model_copy(update={"completed": False, "high": 1000, "low": 1}),
                        bars[-1].model_copy(update={"high": 1000, "low": 1})]
        assert assess_levels(entry, contaminated, timeframe="M1", now=now) == long_result
    record_property("capability_result", json.dumps({"seed": 20261119, "mirrored_paths": 250,
        "directional_classifications": 500, "contamination_checks": 250, "future_forming_ignored": True}))
