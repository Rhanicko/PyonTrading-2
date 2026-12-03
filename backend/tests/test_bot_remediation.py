"""Regression checks for the November bot audit. Synthetic sources only."""
from contextlib import closing
from types import SimpleNamespace

import pytest

from app.services.intelligence import replay_snapshot
from app.storage.database import read_operations_status, write_calendar_cache

pytest_plugins = ("test_signal_capabilities",)


@pytest.mark.parametrize("name", ["official_macro", "public_macro", "cross_market"])
def test_optional_snapshot_failure_preserves_core_and_replay(world, name):
    source, pipeline, _, _ = world
    def fail():
        raise TimeoutError("synthetic optional failure")
    setattr(pipeline.coordinator, name, SimpleNamespace(snapshot=fail))
    captured = {}
    result = pipeline.coordinator.snapshot("XAUUSD", persist_evidence=False, capture=captured)
    assert len(result.bots) == 11
    assert result.live_research_watch.signal_proof.publication_state == "ELIGIBLE"
    assert "OPTIONAL_SOURCE_UNAVAILABLE" in str(result.model_dump())
    assert replay_snapshot(captured).model_dump(mode="json") == result.model_dump(mode="json")


def test_timing_is_operational_not_frozen_replay_evidence(world):
    _, pipeline, _, _ = world
    captured = {}
    result = pipeline.coordinator.snapshot("XAUUSD", persist_evidence=False, capture=captured)
    diagnostics = pipeline.coordinator.last_diagnostics
    assert diagnostics["decision_id"] == result.decision_trace.decision_id
    assert set(diagnostics["bots"]) == {bot.bot_id for bot in result.bots}
    assert all(stage["duration_ms"] >= 0 for stage in diagnostics["stages"].values())
    assert "duration_ms" not in str(captured)
    assert replay_snapshot(captured).model_dump(mode="json") == result.model_dump(mode="json")


@pytest.mark.parametrize("field", ["point", "tick_size", "tick_value", "volume_min", "volume_step", "contract_size"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), 0, -1])
def test_invalid_contract_cannot_crash_or_publish(world, field, value):
    source, pipeline, _, _ = world
    source.quote_changes[field] = value
    captured = {}
    result = pipeline.coordinator.snapshot("XAUUSD", persist_evidence=False, capture=captured)
    assert result.live_research_watch.signal_proof.publication_state == "WITHHELD"
    assert result.professional_analysis.risk_engine.state == "DATA_UNAVAILABLE"
    assert "BROKER_CONTRACT_METADATA_INVALID" in result.data_quality.reason_codes
    assert replay_snapshot(captured).model_dump(mode="json") == result.model_dump(mode="json")


@pytest.mark.parametrize("cache", [{}, {"observations": None}, {"observations": [], "next_attempt_utc": "bad"}, {"observations": [{"value": "NaN"}]}])
def test_malformed_public_macro_cache_is_unavailable_and_repairable(tmp_path, cache):
    from app.adapters.public_macro import CACHE_KEY, PublicMacroAdapter
    from test_public_macro import payload
    from test_signal_capabilities import ANCHOR
    database = tmp_path / "cache.db"
    write_calendar_cache(database, CACHE_KEY, ANCHOR, cache)
    adapter = PublicMacroAdapter(database, fetch=payload)
    assert adapter.snapshot(now=ANCHOR)["state"] == "UNAVAILABLE"
    assert adapter.refresh_if_due(now=ANCHOR)["state"] == "READY"


def test_invalid_json_cache_can_be_repaired_without_manual_deletion(tmp_path):
    from app.adapters.public_macro import CACHE_KEY, PublicMacroAdapter
    from app.storage.connection import transaction
    from test_public_macro import payload
    from test_signal_capabilities import ANCHOR
    database = tmp_path / "invalid-json.db"
    write_calendar_cache(database, CACHE_KEY, ANCHOR, {})
    with transaction(database) as db:
        db.execute("UPDATE calendar_cache SET payload_json='not json' WHERE provider=?", (CACHE_KEY,))
    adapter = PublicMacroAdapter(database, fetch=payload)
    assert adapter.snapshot(now=ANCHOR)["state"] == "UNAVAILABLE"
    assert adapter.refresh_if_due(now=ANCHOR)["state"] == "READY"


def test_storage_connections_close_without_gc(tmp_path, monkeypatch):
    import sqlite3
    created = []
    original = sqlite3.connect
    def connect(*args, **kwargs):
        connection = original(*args, **kwargs)
        created.append(connection)
        return connection
    monkeypatch.setattr(sqlite3, "connect", connect)
    path = tmp_path / "closure.db"
    read_operations_status(path)
    assert created
    for connection in created:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")
    path.unlink()


@pytest.mark.parametrize("field", ["point", "trade_tick_size", "trade_tick_value"])
@pytest.mark.parametrize("value", [float("nan"), None, "bad"])
def test_mt5_invalid_numeric_contract_is_not_live(field, value, monkeypatch):
    from test_mt5_adapter import OffsetClockMT5, _start_clock_calibration
    from app.adapters.mt5 import MT5Adapter
    from app.schemas.market import DataStatus
    connector = OffsetClockMT5()
    info = connector.symbol_info("XAUUSD")
    setattr(info, field, value)
    connector.symbol_info = lambda symbol: info
    adapter = MT5Adapter()
    adapter._mt5 = connector
    _start_clock_calibration(adapter, monkeypatch)
    result = adapter.quote("XAUUSD")
    assert result.data_status == DataStatus.SOURCE_ERROR
    assert "BROKER_CONTRACT_METADATA_INVALID" in result.reason_codes
    import json
    json.dumps(result.model_dump(mode="json"), allow_nan=False)


def test_transaction_helper_rolls_back_and_closes(tmp_path):
    from app.storage.connection import transaction
    path = tmp_path / "rollback.db"
    with transaction(path) as db:
        db.execute("CREATE TABLE example (value INTEGER)")
    with pytest.raises(RuntimeError), transaction(path) as db:
        db.execute("INSERT INTO example VALUES (1)")
        raise RuntimeError("rollback")
    import sqlite3
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT count(*) FROM example").fetchone()[0] == 0
