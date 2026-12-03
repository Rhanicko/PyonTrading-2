from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import routes
from app.schemas.market import Candle, DataStatus, QuoteResponse
from app.services.backtest import BacktestCoordinator
from app.storage.database import store_completed_candles


def test_registered_forward_period_is_excluded_from_horizon_selection(tmp_path):
    from app.storage.intelligence import freeze_forward_window
    database = tmp_path / "reserved.db"
    start = datetime(2026, 10, 1, tzinfo=UTC)
    bars = [Candle(open_time_utc=start + timedelta(minutes=5 * index), open=4000, high=4002, low=3998, close=4001, tick_volume=1, spread_points=2, completed=True) for index in range(6001)]
    store_completed_candles(database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD", timeframe="M5", candles=bars, timeframe_seconds=300, observed_at_utc=start)
    freeze_forward_window(database, broker="MetaQuotes-Demo", symbol="XAUUSD", start=start + timedelta(days=10), end=start + timedelta(days=20), now=start)
    result = BacktestCoordinator(_adapter("MetaQuotes-Demo"), database).validate_archive("XAUUSD")
    assert result.completed_candles == 2880
    assert "FORWARD_RESERVATION_EXCLUDED_FROM_TRAINING" in result.reason_codes


def _adapter(server: str):
    quote = QuoteResponse(
        observed_at_utc=datetime(2026, 11, 14, tzinfo=UTC), data_status=DataStatus.MARKET_CLOSED,
        symbol="XAUUSD", point=0.01,
    )
    return SimpleNamespace(
        quote=lambda symbol: quote,
        connection=lambda symbol: SimpleNamespace(data_status=DataStatus.LIVE, broker_server=server),
    )


def test_walk_forward_uses_full_same_broker_archive_even_while_market_is_closed(tmp_path):
    database = tmp_path / "research.db"
    start = datetime(2026, 10, 1, tzinfo=UTC)
    candles = [Candle(
        open_time_utc=start + timedelta(minutes=5 * index),
        open=4000 + index * 0.03, high=4001 + index * 0.03,
        low=3999 + index * 0.03, close=4000.5 + index * 0.03,
        tick_volume=10, spread_points=3, completed=True,
    ) for index in range(6_001)]
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD",
        timeframe="M5", candles=candles, timeframe_seconds=300, observed_at_utc=start,
    )

    result = BacktestCoordinator(_adapter("MetaQuotes-Demo"), database).validate_archive("XAUUSD")

    assert result.completed_candles == 6_001
    assert result.data_status == DataStatus.MARKET_CLOSED
    assert result.broker_server == "MetaQuotes-Demo"
    assert len(result.results) == 9
    assert all(item.state in {"REVIEW_REQUIRED", "INSUFFICIENT_DATA"} for item in result.results)
    assert "NO_MODEL_PROMOTION" in result.reason_codes
    assert "COMMISSION_UNAVAILABLE" in result.reason_codes


def test_walk_forward_does_not_borrow_another_brokers_archive(tmp_path):
    database = tmp_path / "research.db"
    start = datetime(2026, 10, 1, tzinfo=UTC)
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD",
        timeframe="M5", candles=[Candle(
            open_time_utc=start, open=4000, high=4001, low=3999, close=4000.5,
            tick_volume=10, spread_points=3, completed=True,
        )], timeframe_seconds=300, observed_at_utc=start,
    )

    result = BacktestCoordinator(_adapter("HFM-Demo"), database).validate_archive("XAUUSD")

    assert result.completed_candles == 0
    assert result.results == []
    assert "NO_ACTIVE_BROKER_ARCHIVE" in result.reason_codes


def test_walk_forward_route_returns_an_explicit_unavailable_state(tmp_path, monkeypatch):
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    app = FastAPI()
    app.include_router(routes.router)
    app.state.live_service = SimpleNamespace(configured_symbol="XAUUSD")
    app.state.backtest_service = BacktestCoordinator(_adapter("HFM-Demo"), tmp_path / "empty.db")

    with TestClient(app) as client:
        response = client.post("/api/backtests/validate", headers={"X-Pyon-Operator-Token": "test-owner"})
        assert response.json()["job_state"] == "RUNNING"
        assert app.state.backtest_service._archive_job_done.wait(2)
        response = client.get("/api/backtests/validate/" + response.json()["job_id"])

    assert response.status_code == 200
    assert response.json()["completed_candles"] == 0
    assert response.json()["results"] == []
    assert "NO_ACTIVE_BROKER_ARCHIVE" in response.json()["reason_codes"]


def test_walk_forward_reuses_unchanged_broker_archive_and_invalidates_on_new_bar(tmp_path):
    database = tmp_path / "research.db"
    start = datetime(2026, 10, 1, tzinfo=UTC)
    first = Candle(
        open_time_utc=start, open=4000, high=4001, low=3999, close=4000.5,
        tick_volume=10, spread_points=3, completed=True,
    )
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD",
        timeframe="M5", candles=[first], timeframe_seconds=300, observed_at_utc=start,
    )
    coordinator = BacktestCoordinator(_adapter("MetaQuotes-Demo"), database)

    initial = coordinator.validate_archive("XAUUSD")
    repeated = coordinator.validate_archive("XAUUSD")

    assert initial.cache_hit is False
    assert repeated.cache_hit is True
    assert repeated.completed_candles == 1
    assert repeated.dataset_end_utc == initial.dataset_end_utc

    second = first.model_copy(update={"open_time_utc": start + timedelta(minutes=5)})
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD",
        timeframe="M5", candles=[second], timeframe_seconds=300, observed_at_utc=start,
    )
    changed = coordinator.validate_archive("XAUUSD")

    assert changed.cache_hit is False
    assert changed.completed_candles == 2
    assert changed.dataset_end_utc == start + timedelta(minutes=10)


def test_walk_forward_cache_does_not_hide_current_quote_status(tmp_path):
    database = tmp_path / "research.db"
    start = datetime(2026, 10, 1, tzinfo=UTC)
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD",
        timeframe="M5", candles=[Candle(
            open_time_utc=start, open=4000, high=4001, low=3999, close=4000.5,
            tick_volume=10, spread_points=3, completed=True,
        )], timeframe_seconds=300, observed_at_utc=start,
    )
    state = {"status": DataStatus.MARKET_CLOSED}
    adapter = SimpleNamespace(
        quote=lambda symbol: QuoteResponse(
            observed_at_utc=datetime.now(UTC), data_status=state["status"],
            symbol=symbol, point=0.01,
        ),
        connection=lambda symbol: SimpleNamespace(data_status=DataStatus.LIVE, broker_server="MetaQuotes-Demo"),
    )
    coordinator = BacktestCoordinator(adapter, database)

    coordinator.validate_archive("XAUUSD")
    state["status"] = DataStatus.LIVE
    repeated = coordinator.validate_archive("XAUUSD")

    assert repeated.cache_hit is True
    assert repeated.data_status == DataStatus.LIVE


def test_walk_forward_discards_results_when_broker_changes_during_calibration(tmp_path, monkeypatch):
    from app.services import backtest

    database = tmp_path / "research.db"
    start = datetime(2026, 10, 1, tzinfo=UTC)
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD",
        timeframe="M5", candles=[Candle(
            open_time_utc=start, open=4000, high=4001, low=3999, close=4000.5,
            tick_volume=10, spread_points=3, completed=True,
        )], timeframe_seconds=300, observed_at_utc=start,
    )
    active = {"broker": "MetaQuotes-Demo"}
    adapter = _adapter("MetaQuotes-Demo")
    adapter.connection = lambda symbol: SimpleNamespace(data_status=DataStatus.LIVE, broker_server=active["broker"])
    original = backtest.calibrate_strategies

    def switch_account(candles, point):
        active["broker"] = "HFM-Demo"
        return original(candles, point)

    monkeypatch.setattr(backtest, "calibrate_strategies", switch_account)
    result = BacktestCoordinator(adapter, database).validate_archive("XAUUSD")

    assert result.data_status == DataStatus.DISCONNECTED
    assert "BROKER_SOURCE_CHANGED_RETRY_VALIDATION" in result.reason_codes
    assert result.results == []
    assert result.completed_candles == 0
    assert result.cache_hit is False
    assert result.broker_server == "MetaQuotes-Demo"  # Never relabel old inputs as the new account.


def test_validation_discards_quote_metadata_if_broker_changes_during_quote_read(tmp_path):
    state = {"broker": "MetaQuotes-Demo"}
    adapter = _adapter("MetaQuotes-Demo")
    original_quote = adapter.quote

    def changed_quote(symbol):
        state["broker"] = "HFM-Demo"
        return original_quote(symbol)

    adapter.connection = lambda symbol: SimpleNamespace(data_status=DataStatus.LIVE, broker_server=state["broker"])
    adapter.quote = changed_quote
    result = BacktestCoordinator(adapter, tmp_path / "empty.db").validate_archive("XAUUSD")
    assert "BROKER_SOURCE_CHANGED_RETRY_VALIDATION" in result.reason_codes
    assert result.completed_candles == 0


def test_backtest_discards_cross_broker_results_before_journaling(tmp_path, monkeypatch):
    from app.services import backtest

    state = {"broker": "MetaQuotes-Demo"}
    adapter = _adapter("MetaQuotes-Demo")
    adapter.connection = lambda symbol: SimpleNamespace(data_status=DataStatus.LIVE, broker_server=state["broker"])
    adapter.candles = lambda symbol, timeframe, limit: (DataStatus.LIVE, [], [])
    def switch_account(candles, point):
        state["broker"] = "HFM-Demo"
        return [], [], []
    monkeypatch.setattr(backtest, "run_backtest", switch_account)

    result = BacktestCoordinator(adapter, tmp_path / "empty.db").run("XAUUSD")
    assert result.data_status == DataStatus.DISCONNECTED
    assert "BROKER_SOURCE_CHANGED_RETRY_VALIDATION" in result.reason_codes
    assert result.results == []
    assert result.run_id is None


def test_archive_job_returns_immediately_is_singleflight_and_can_be_polled(tmp_path, monkeypatch):
    from threading import Event
    from app.schemas.market import WalkForwardResponse

    coordinator = BacktestCoordinator(_adapter("MetaQuotes-Demo"), tmp_path / "jobs.db")
    started, release = Event(), Event()
    calls = []

    def slow_validation(symbol):
        calls.append(symbol)
        started.set()
        assert release.wait(5)
        return WalkForwardResponse(observed_at_utc=datetime.now(UTC), data_status=DataStatus.MARKET_CLOSED,
            symbol=symbol, broker_server="MetaQuotes-Demo", completed_candles=1234)

    monkeypatch.setattr(coordinator, "validate_archive", slow_validation)
    first = coordinator.start_archive_validation("XAUUSD")
    try:
        assert started.wait(2)
        assert first.job_state == "RUNNING"
        assert first.job_started_at_utc is not None
        assert first.job_finished_at_utc is None
        second = coordinator.start_archive_validation("XAUUSD")
        assert second.job_id == first.job_id
        assert calls == ["XAUUSD"]
        assert coordinator.archive_validation_status("XAUUSD", first.job_id).job_state == "RUNNING"
    finally:
        release.set()
    # The worker exposes an event for deterministic completion, without sleeps.
    assert coordinator._archive_job_done.wait(2)
    result = coordinator.archive_validation_status("XAUUSD", first.job_id)
    assert result.job_state == "COMPLETE"
    assert result.completed_candles == 1234
    assert result.job_started_at_utc == first.job_started_at_utc
    assert result.job_finished_at_utc >= result.job_started_at_utc
    assert coordinator.archive_validation_status("XAUUSD", "unknown").job_state == "FAILED"


def test_archive_job_failure_and_source_change_are_explicit(tmp_path, monkeypatch):
    coordinator = BacktestCoordinator(_adapter("MetaQuotes-Demo"), tmp_path / "jobs.db")
    monkeypatch.setattr(coordinator, "validate_archive", lambda symbol: (_ for _ in ()).throw(RuntimeError("controlled failure")))
    job = coordinator.start_archive_validation("XAUUSD")
    assert coordinator._archive_job_done.wait(2)
    result = coordinator.archive_validation_status("XAUUSD", job.job_id)
    assert result.job_state == "FAILED"
    assert "ARCHIVE_VALIDATION_FAILED" in result.reason_codes
    coordinator.adapter = _adapter("HFM-Demo")
    assert "BROKER_SOURCE_CHANGED_RETRY_VALIDATION" in coordinator.archive_validation_status("XAUUSD", job.job_id).reason_codes


def test_archive_job_does_not_adopt_a_source_switched_before_worker_started(tmp_path, monkeypatch):
    from app.schemas.market import WalkForwardResponse
    coordinator = BacktestCoordinator(_adapter("MetaQuotes-Demo"), tmp_path / "jobs.db")
    monkeypatch.setattr(coordinator, "validate_archive", lambda symbol: WalkForwardResponse(
        observed_at_utc=datetime.now(UTC), data_status=DataStatus.LIVE, symbol=symbol,
        broker_server="HFM-Demo", completed_candles=1234))
    job = coordinator.start_archive_validation("XAUUSD")
    assert coordinator._archive_job_done.wait(2)
    result = coordinator.archive_validation_status("XAUUSD", job.job_id)
    assert result.job_state == "FAILED"
    assert result.completed_candles == 0
    assert result.broker_server == "MetaQuotes-Demo"
