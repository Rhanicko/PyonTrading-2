from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from app.schemas.market import Candle, DataStatus


def bars(at, shift=0):
    return [Candle(open_time_utc=at+timedelta(minutes=i+shift), open=100, high=102, low=99,
                   close=100+(i+13)/100, tick_volume=10, completed=True) for i in range(-13, 4)]


def test_event_context_requires_same_completed_minute_window_and_never_claims_real_yield():
    from app.services.event_context import synchronized_context
    at = datetime(2026, 11, 20, 13, 30, tzinfo=UTC)
    source = {"DXY": {"symbol": "EXACT_DOLLAR", "candles": bars(at)}, "US10Y": {"symbol": "EXACT_BOND", "candles": bars(at)}}
    result = synchronized_context(at, now=at+timedelta(minutes=3), gold=bars(at), channels=source)
    assert result["state"] == "SYNCHRONIZED_BROKER_PROXIES"
    assert result["real_yield_confirmed"] is False
    assert result["through_utc"] == (at+timedelta(minutes=3)).isoformat()
    assert result["channels"][0]["symbol"] == "EXACT_DOLLAR"
    source["US10Y"]["candles"] = bars(at)[:-3]
    assert synchronized_context(at, now=at+timedelta(minutes=3), gold=bars(at), channels=source)["state"] == "INCOMPLETE_OR_UNSYNCHRONIZED"


def test_optional_context_archive_stays_broker_scoped_and_does_not_repeat_within_minute(tmp_path):
    from app.services.cross_market import CrossMarketContextService, CrossMarketSymbols
    from app.storage.database import read_completed_candles
    at = datetime(2026, 11, 20, 13, 35, tzinfo=UTC)
    reads = []
    def candles(symbol, timeframe, limit):
        reads.append((symbol, timeframe, limit))
        return DataStatus.LIVE, [], bars(at)
    adapter = SimpleNamespace(connection=lambda _: SimpleNamespace(broker_server="Broker-A", terminal_connected=True), candles=candles)
    service = CrossMarketContextService(adapter, CrossMarketSymbols(dxy="EXACT_DOLLAR"), database_path=tmp_path / "context.db")
    service.refresh_if_due(now=at)
    service.refresh_if_due(now=at+timedelta(seconds=30))
    assert len(reads) == 1
    assert reads[0][1] == "M1" and reads[0][2] <= 361
    archived = read_completed_candles(tmp_path / "context.db", broker_server="Broker-A", symbol="EXACT_DOLLAR", timeframe="M1", limit=500)
    assert archived and all(b.open_time_utc+timedelta(minutes=1) <= at for b in archived)
    assert read_completed_candles(tmp_path / "context.db", broker_server="OTHER", symbol="EXACT_DOLLAR", timeframe="M1", limit=500) == []


def test_news_confirmation_exposes_synchronized_proxies_without_promoting_them_to_real_yield():
    from app.schemas.market import CalendarEvent, EventsResponse
    from app.services.news_intelligence import build_news_intelligence
    at = datetime(2026, 11, 20, 13, 30, tzinfo=UTC)
    now = at+timedelta(minutes=3)
    event = CalendarEvent(title="Initial Jobless Claims", currency="USD", impact="High", event_time_utc=at, event_time_manila=at, source_url="https://example.test")
    result = build_news_intelligence(EventsResponse(observed_at_utc=now, source_timestamp_utc=now,
        data_status=DataStatus.LIVE, source_url="https://example.test", events=[event]), now=now,
        symbol="XAUUSD", early_candle_status=DataStatus.LIVE, early_candles=bars(at),
        context_series={"DXY": {"symbol": "DOLLAR", "candles": bars(at)}, "US10Y": {"symbol": "BOND", "candles": bars(at)}})
    item = result.events[0]
    assert item.context_channels["state"] == "SYNCHRONIZED_BROKER_PROXIES"
    transmission = next(c for c in item.confirmation.checks if c.key == "transmission")
    assert transmission.state == "CAUTION"
    assert "not real" in transmission.detail.lower()
