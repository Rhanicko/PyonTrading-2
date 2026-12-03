from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import router
from app.schemas.market import Candle, ConnectionResponse, DataStatus
from app.storage.database import store_completed_candles


def chart_client(tmp_path, broker="Demo-A"):
    path = tmp_path / "archive.db"
    start = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(hours=3)
    bars = [Candle(open_time_utc=start + timedelta(minutes=5 * index), open=2700,
                  high=2702, low=2699, close=2701, tick_volume=10, completed=True,
                  raw_open_time_utc=start + timedelta(hours=2, minutes=5 * index),
                  broker_clock_offset_seconds=7200, timestamp_normalized=True) for index in range(3)]
    store_completed_candles(path, source="MT5", broker_server="Demo-A", symbol="XAUUSD",
                             timeframe="M5", candles=bars, timeframe_seconds=300, observed_at_utc=datetime.now(UTC))
    class Adapter:
        result = (DataStatus.SOURCE_ERROR, ["BROKER_CLOCK_CALIBRATION_PENDING"], [])

        def candles(self, symbol, timeframe, limit):
            return self.result

        def connection(self, symbol):
            return ConnectionResponse(observed_at_utc=datetime.now(UTC), data_status=DataStatus.LIVE,
                                      terminal_connected=True, broker_server=broker, configured_symbol=symbol)

    app = FastAPI()
    app.include_router(router)
    app.state.database_path = path
    adapter = Adapter()
    app.state.live_service = SimpleNamespace(adapter=adapter, configured_symbol="XAUUSD")
    return TestClient(app), adapter, bars


def test_clock_pending_chart_recovers_only_recorded_completed_broker_history(tmp_path):
    client, adapter, bars = chart_client(tmp_path)
    with client:
        result = client.get("/api/candles?tf=M5&limit=2").json()
        assert result["data_status"] == "STALE"
        assert result["source"] == "MT5_LOCAL_ARCHIVE"
        assert "BROKER_CLOCK_CALIBRATION_PENDING" in result["reason_codes"]
        assert "RECORDED_HISTORY_ONLY" in result["reason_codes"]
        assert len(result["candles"]) == 2
        assert all(bar["completed"] for bar in result["candles"])
        assert result["candles"][-1]["raw_open_time_utc"] == bars[-1].raw_open_time_utc.isoformat().replace("+00:00", "Z")
        assert result["candles"][-1]["broker_clock_offset_seconds"] == 7200
        adapter.result = (DataStatus.LIVE, [], bars)
        recovered = client.get("/api/candles?tf=M5").json()
        assert recovered["data_status"] == "LIVE"
        assert recovered["source"] == "MT5"
        assert "RECORDED_HISTORY_ONLY" not in recovered["reason_codes"]


def test_archive_never_fills_an_unknown_or_different_broker_or_symbol(tmp_path):
    for broker in (None, "Demo-B"):
        client, _, _ = chart_client(tmp_path, broker)
        with client:
            result = client.get("/api/candles?tf=M5").json()
            assert result["data_status"] == "SOURCE_ERROR"
            assert result["candles"] == []
            assert client.get("/api/candles?symbol=GOLD&tf=M5").json()["candles"] == []


def test_failed_archive_read_keeps_original_source_failure(tmp_path):
    client, _, _ = chart_client(tmp_path)
    client.app.state.database_path = tmp_path / "not-created.db"
    with client:
        result = client.get("/api/candles?tf=M5").json()
        assert result["data_status"] == "SOURCE_ERROR"
        assert result["candles"] == []
        assert not client.app.state.database_path.exists()


def test_identity_failure_during_chart_recovery_does_not_turn_into_http_500(tmp_path):
    client, adapter, _ = chart_client(tmp_path)
    adapter.connection = lambda symbol: (_ for _ in ()).throw(RuntimeError("IPC unavailable"))
    with client:
        result = client.get("/api/candles?tf=M5").json()
        assert result["data_status"] == "SOURCE_ERROR"
        assert result["candles"] == []


def test_corrupt_or_future_archive_is_not_used_as_chart_recovery(tmp_path):
    import sqlite3
    client, _, _ = chart_client(tmp_path)
    with sqlite3.connect(client.app.state.database_path) as db:
        db.execute("UPDATE market_candles SET low=9999")
    with client:
        result = client.get("/api/candles?tf=M5").json()
        assert result["data_status"] == "SOURCE_ERROR"
        assert result["candles"] == []


def test_missing_m30_chart_uses_only_complete_m5_buckets_and_labels_derivation(tmp_path):
    import sqlite3
    client, _, _ = chart_client(tmp_path)
    start = datetime(2026, 11, 18, 10, tzinfo=UTC)
    bars = [Candle(open_time_utc=start + timedelta(minutes=5 * index), open=2700 + index,
                  high=2702 + index, low=2699 + index, close=2701 + index,
                  tick_volume=10, completed=True,
                  raw_open_time_utc=start + timedelta(hours=2, minutes=5 * index),
                  broker_clock_offset_seconds=7200, timestamp_normalized=True) for index in range(12)]
    store_completed_candles(client.app.state.database_path, source="MT5", broker_server="Demo-A",
                            symbol="XAUUSD", timeframe="M5", candles=bars, timeframe_seconds=300,
                            observed_at_utc=datetime.now(UTC))
    with client:
        result = client.get("/api/candles?tf=M30").json()
        assert result["source"] == "MT5_LOCAL_ARCHIVE_M5_AGGREGATE"
        assert result["data_status"] == "STALE"
        assert "AGGREGATED_COMPLETED_M5_BARS" in result["reason_codes"]
        assert len(result["candles"]) == 2
        first = result["candles"][0]
        assert (first["open"], first["high"], first["low"], first["close"], first["tick_volume"]) == (2700, 2707, 2699, 2706, 60)
        assert first["spread_points"] is None
        with sqlite3.connect(client.app.state.database_path) as db:
            db.execute("DELETE FROM market_candles WHERE open_time_utc=?", (bars[2].open_time_utc.isoformat(),))
        partial = client.get("/api/candles?tf=M30").json()
        assert len(partial["candles"]) == 1
        assert partial["candles"][0]["open_time_utc"] == "2026-11-18T10:30:00Z"
