from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.schemas.market import CalendarEvent, Candle, DataStatus, EventsResponse


NOW = datetime(2026, 11, 18, 14, 0, tzinfo=UTC)


def event(title="Building Permits", minutes=30, **values):
    at = NOW + timedelta(minutes=minutes)
    return CalendarEvent(
        title=title,
        currency="USD",
        event_time_utc=at,
        event_time_manila=at,
        source_url="https://www.forexfactory.com/calendar",
        **values,
    )


def calendar(*items, status=DataStatus.LIVE, age=0):
    return EventsResponse(
        observed_at_utc=NOW,
        source_timestamp_utc=NOW - timedelta(seconds=age),
        data_status=status,
        source_url="https://www.forexfactory.com/calendar",
        events=list(items),
    )


def test_news_route_exposes_scenarios_without_broker_or_signal_authority(monkeypatch):
    class RouteClock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr("app.api.routes.datetime", RouteClock)
    from app.api.routes import router

    app = FastAPI()
    app.include_router(router)
    app.state.calendar_service = SimpleNamespace(
        upcoming_usd_events=lambda **kwargs: calendar(event())
    )
    app.state.live_service = SimpleNamespace(configured_symbol=None, adapter=None)
    result = TestClient(app).get("/api/news/intelligence")
    assert result.status_code == 200
    payload = result.json()
    assert payload["signal_authority"] is False
    assert payload["events"][0]["direction"] == "UNCONFIRMED"
    assert {row["gold_bias"] for row in payload["events"][0]["scenarios"]} == {
        "UP",
        "DOWN",
        "MIXED",
    }
    assert payload["events"][0]["reaction"]["state"] == "UNAVAILABLE"


def build(response, **kwargs):
    from app.services.news_intelligence import build_news_intelligence

    return build_news_intelligence(response, now=NOW, **kwargs)


def test_housing_has_conditional_not_guaranteed_direction_and_source_lineage():
    result = build(calendar(event(forecast="1.5M", actual="1.9M")))
    item = result.events[0]
    assert item.family == "HOUSING"
    assert item.phase == "UPCOMING"
    assert item.reported_surprise == "UNAVAILABLE"  # never use a premature actual
    assert item.direction == "UNCONFIRMED"
    assert item.source_url == "https://www.forexfactory.com/calendar"
    assert result.source_timestamp_utc == NOW
    assert item.references[0].url.startswith("https://www.chicagofed.org/")
    assert result.signal_authority is False


@pytest.mark.parametrize(
    ("title", "actual", "forecast", "surprise"),
    [
        ("Non-Farm Employment Change", "220K", "0.2M", "ABOVE"),
        ("Unemployment Claims", "190K", "210K", "BELOW"),
        ("Housing Starts", "1.20M", "1,200K", "INLINE"),
        ("CPI m/m", "0.4%", "0.2%", "ABOVE"),
        ("GDP", "NaN", "2.0%", "UNAVAILABLE"),
        ("GDP", "3.0", "2.0%", "UNAVAILABLE"),
        ("GDP", "3-4%", "2.0%", "UNAVAILABLE"),
    ],
)
def test_surprise_only_compares_compatible_finite_reported_values(
    title, actual, forecast, surprise
):
    item = build(calendar(event(title, -10, actual=actual, forecast=forecast))).events[
        0
    ]
    assert item.reported_surprise == surprise
    assert item.direction == "UNCONFIRMED"  # scalar surprise is not a gold signal


@pytest.mark.parametrize(
    "status, age",
    [
        (DataStatus.DELAYED, 0),
        (DataStatus.SOURCE_ERROR, 0),
        (DataStatus.LIVE, 901),
        (DataStatus.LIVE, -61),
    ],
)
def test_untrusted_calendar_cannot_activate_release_interpretation(status, age):
    result = build(
        calendar(
            event("CPI m/m", -10, actual="0.4%", forecast="0.2%"),
            status=status,
            age=age,
        )
    )
    assert result.events[0].phase == "UNVERIFIED"
    assert result.events[0].reported_surprise == "UNAVAILABLE"
    assert "CALENDAR_UNVERIFIED" in result.reason_codes


def test_oil_speech_inflation_and_unknown_never_get_naive_scalar_gold_calls():
    result = build(
        calendar(
            event("Crude Oil Inventories"),
            event("FOMC Member Speaks"),
            event("CPI m/m"),
            event("Mystery Indicator"),
        )
    )
    oil, speech, inflation, unknown = result.events
    assert {row.gold_bias for row in oil.scenarios} == {"MIXED"}
    assert speech.family == "FED"
    assert speech.reported_surprise == "UNAVAILABLE"
    assert inflation.scenarios[0].gold_bias == "MIXED"
    assert unknown.family == "UNCLASSIFIED" and unknown.scenarios == []
    assert "NO_EVENT_RULE" in unknown.reason_codes
    assert oil.overlapping_events == [
        "FOMC Member Speaks",
        "CPI m/m",
        "Mystery Indicator",
    ]
    assert "OVERLAPPING_RELEASES" in oil.reason_codes


def candles():
    start = NOW - timedelta(minutes=85)
    return [
        Candle(
            open_time_utc=start + timedelta(minutes=i * 5),
            open=100,
            high=102 if i < 13 else 104,
            low=99,
            close=100 if i < 13 else 101 + (i - 13),
            tick_volume=10,
            completed=True,
        )
        for i in range(16)
    ]


def test_reaction_uses_contiguous_completed_m5_only_without_causal_claim():
    bars = (
        candles()
    )  # release 20 minutes ago: baseline close=100, first 3 closes=101,102,103
    bars.append(
        Candle(
            open_time_utc=NOW,
            open=103,
            high=1000,
            low=1,
            close=999,
            tick_volume=1,
            completed=False,
        )
    )
    item = build(
        calendar(event(minutes=-20)),
        symbol="XAUUSD",
        candle_status=DataStatus.LIVE,
        candles=bars,
    ).events[0]
    assert item.reaction.state == "OBSERVED"
    assert item.reaction.direction == "UP"
    assert item.reaction.change_percent == 3.0
    assert item.reaction.completed_bars == 3
    assert item.direction == "UNCONFIRMED"
    assert "NOT_CAUSAL_ATTRIBUTION" in item.reaction.reason_codes


@pytest.mark.parametrize(
    "breakage",
    [
        "gap",
        "baseline",
        "duplicate",
        "future_completed",
        "disconnected",
        "wrong_symbol",
        "wrong_source",
        "malformed",
    ],
)
def test_reaction_rejects_invalid_market_evidence(breakage):
    bars = candles()
    symbol, status = "XAUUSD", DataStatus.LIVE
    if breakage == "gap":
        bars.pop(14)
    elif breakage == "baseline":
        bars = bars[13:]
    elif breakage == "duplicate":
        bars.append(bars[14])
    elif breakage == "future_completed":
        bars = [bar.model_copy(update={"open_time_utc": NOW}) for bar in bars]
    elif breakage == "disconnected":
        status = DataStatus.DISCONNECTED
    elif breakage == "wrong_symbol":
        symbol = "EURUSD"
    elif breakage == "wrong_source":
        bars = [bar.model_copy(update={"source": "UNVERIFIED"}) for bar in bars]
    elif breakage == "malformed":
        bars[14] = bars[14].model_copy(update={"close": float("nan")})
    item = build(
        calendar(event(minutes=-20)), symbol=symbol, candle_status=status, candles=bars
    ).events[0]
    assert item.reaction.state == "UNAVAILABLE"
    assert item.reaction.change_percent is None


def test_empty_calendar_is_not_no_news_guarantee():
    result = build(calendar())
    assert result.events == []
    assert "NO_EVENTS_NOT_NO_RISK" in result.reason_codes


@pytest.mark.parametrize(
    "window,expected_reads", [("empty", 0), ("upcoming", 0), ("released", 2)]
)
def test_news_route_skips_broker_candle_work_without_a_post_release_event(
    monkeypatch, window, expected_reads
):
    from app.api.routes import router

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr("app.api.routes.datetime", Clock)
    calls = []

    def read_candles(*args):
        calls.append(args)
        return DataStatus.LIVE, [], []

    app = FastAPI()
    app.include_router(router)
    items = (
        [] if window == "empty" else [event(minutes=30 if window == "upcoming" else -3)]
    )
    app.state.calendar_service = SimpleNamespace(
        upcoming_usd_events=lambda **kwargs: calendar(*items)
    )
    app.state.live_service = SimpleNamespace(
        configured_symbol="XAUUSD",
        adapter=SimpleNamespace(
            connection=lambda _: SimpleNamespace(
                terminal_connected=True, broker_server="Fixture-Broker"
            ),
            candles=read_candles,
        ),
    )
    response = TestClient(app).get("/api/news/intelligence")
    assert response.status_code == 200
    assert response.json()["broker_server"] == "Fixture-Broker"
    assert len(calls) == expected_reads


def test_news_route_uses_one_snapshot_time_for_reaction_gate_and_analysis(monkeypatch):
    from app.api.routes import router

    calls = []

    class AdvancingClock(datetime):
        @classmethod
        def now(cls, tz=None):
            calls.append(None)
            return NOW + timedelta(hours=len(calls) - 1)

    monkeypatch.setattr("app.api.routes.datetime", AdvancingClock)
    candle_reads = []
    app = FastAPI()
    app.include_router(router)
    app.state.calendar_service = SimpleNamespace(
        upcoming_usd_events=lambda **kwargs: calendar(event(minutes=30))
    )
    app.state.live_service = SimpleNamespace(
        configured_symbol="XAUUSD",
        adapter=SimpleNamespace(
            connection=lambda _: SimpleNamespace(
                terminal_connected=True, broker_server="Fixture-Broker"
            ),
            candles=lambda *args: candle_reads.append(args)
            or (DataStatus.LIVE, [], []),
        ),
    )

    response = TestClient(app).get("/api/news/intelligence")

    assert response.status_code == 200
    assert len(calls) == 1
    assert not candle_reads
    assert response.json()["observed_at_utc"] == NOW.isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize("invalid_high", [float("nan"), float("inf"), 98])
def test_invalid_pre_release_range_does_not_turn_into_a_nonfinite_volatility_measure(
    invalid_high,
):
    bars = candles()
    bars[2] = bars[2].model_copy(update={"high": invalid_high})
    reaction = (
        build(
            calendar(event(minutes=-20)),
            symbol="XAUUSD",
            candle_status=DataStatus.LIVE,
            candles=bars,
        )
        .events[0]
        .reaction
    )
    assert reaction.state == "OBSERVED"
    assert reaction.max_bar_range_ratio is None
    assert reaction.volatility == "UNAVAILABLE"


def test_news_route_isolates_provider_failures_and_keeps_other_routes_available():
    from app.api.routes import router

    def fail(**_kwargs):
        raise TimeoutError("external provider unavailable")

    app = FastAPI()
    app.include_router(router)
    app.state.calendar_service = SimpleNamespace(upcoming_usd_events=fail)
    app.state.live_service = SimpleNamespace(
        configured_symbol="XAUUSD", adapter=SimpleNamespace(candles=fail)
    )
    response = TestClient(app).get("/api/news/intelligence")
    assert response.status_code == 200
    assert response.json()["data_status"] == "SOURCE_ERROR"
    assert response.json()["events"] == []
    assert "CALENDAR_READ_FAILED" in response.json()["reason_codes"]
