"""Hand-checked release calculations and price observations, not forecast accuracy."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from app.schemas.market import Candle, DataStatus
from test_news_intelligence import NOW, build, calendar, event


def test_official_claims_count_matches_public_k_units_without_reusing_another_release():
    at = NOW - timedelta(minutes=3)
    official = {"state": "READY", "retrieved_at_utc": NOW.isoformat(), "observations": [{
        "series_id": "INITIAL_CLAIMS_SA", "period": "2026-11-14", "value": 203000,
        "known_at_utc": NOW.isoformat(), "release_time_utc": at.isoformat()}]}
    item = build(calendar(event("Unemployment Claims", -3, actual="203K", forecast="200K")),
                 official_release_snapshots={"DOL_WEEKLY_CLAIMS": official}).events[0]
    assert item.official_release.source == "DOL_WEEKLY_CLAIMS"
    assert item.official_release.actual == 203000
    assert item.confirmation.source_agreement == "MATCH"
    assert item.surprise_calculation.delta == 3000
    item = build(calendar(event("Unemployment Claims", -3, forecast="200K")),
                 official_release_snapshots={"DOL_WEEKLY_CLAIMS": official}).events[0]
    assert item.phase == "OFFICIAL_REFERENCE"
    assert item.surprise_calculation.actual_source == "DOL_WEEKLY_CLAIMS"
    assert item.surprise_calculation.delta == 3000
    official["observations"][0]["release_time_utc"] = (at-timedelta(days=7)).isoformat()
    wrong = build(calendar(event("Unemployment Claims", -3, forecast="200K")),
                 official_release_snapshots={"DOL_WEEKLY_CLAIMS": official}).events[0]
    assert wrong.official_release.actual is None
    assert wrong.surprise_calculation.delta is None


def minute_bars(closes=(100.5, 101, 102)):
    at = NOW - timedelta(minutes=3)
    pre = [Candle(open_time_utc=at - timedelta(minutes=12 - i), open=100, high=101,
                  low=99, close=100, tick_volume=10, completed=True) for i in range(12)]
    post = [Candle(open_time_utc=at + timedelta(minutes=i), open=100, high=max(103, close),
                   low=min(99, close), close=close, tick_volume=10, completed=True)
            for i, close in enumerate(closes)]
    return pre + post


def test_completed_m1_exposes_early_reaction_before_first_m5_close():
    item = build(calendar(event(minutes=-3)), symbol="XAUUSD", early_candle_status=DataStatus.LIVE,
                 early_candles=minute_bars()).events[0]
    assert item.early_reaction.change_percent == 2.0
    assert item.early_reaction.source == "MT5_COMPLETED_M1"
    assert item.early_reaction.completed_bars == 3
    assert item.early_reaction.move_in_pre_ranges == 1.0  # 2 price units / 2-unit mean range
    assert item.confirmation.stage == "EARLY_REACTION"
    assert item.confirmation.evidence_level == "PARTIAL"
    assert item.direction == "UNCONFIRMED"


@pytest.mark.parametrize("breakage", ["gap", "forming", "wrong_source", "malformed", "duplicate", "unaligned"])
def test_early_observation_does_not_accept_corrupt_or_incomplete_windows(breakage):
    bars = minute_bars()
    if breakage == "gap":
        bars.pop(-2)
    elif breakage == "forming":
        bars[-1] = bars[-1].model_copy(update={"completed": False})
    elif breakage == "wrong_source":
        bars[-1] = bars[-1].model_copy(update={"source": "REFERENCE"})
    elif breakage == "malformed":
        bars[-1] = bars[-1].model_copy(update={"close": float("inf")})
    elif breakage == "duplicate":
        bars.append(bars[-1])
    else:
        bars[-1] = bars[-1].model_copy(update={"open_time_utc": bars[-1].open_time_utc + timedelta(seconds=1)})
    item = build(calendar(event(minutes=-3)), symbol="XAUUSD", early_candle_status=DataStatus.LIVE,
                 early_candles=bars).events[0]
    assert item.early_reaction.state == "UNAVAILABLE"
    assert item.confirmation.stage == "WAITING"


@pytest.mark.parametrize(("actual", "forecast", "delta", "units"), [
    ("220K", "0.2M", 20000, "COUNT"), ("0.4%", "0.2%", 0.2, "PERCENTAGE_POINTS"),
    ("-5.3", "2.0", -7.3, "SOURCE_UNITS"), ("3", "2%", None, None),
])
def test_surprise_delta_uses_matching_units_not_fake_standard_deviations(actual, forecast, delta, units):
    item = build(calendar(event("GDP", -3, actual=actual, forecast=forecast))).events[0]
    assert item.surprise_calculation.delta == delta
    assert item.surprise_calculation.units == units
    assert item.confirmation.evidence_level != "CORROBORATED"


def test_premature_and_stale_values_never_become_calculated_facts():
    for response in (calendar(event(actual="5", forecast="2")),
                     calendar(event(minutes=-3, actual="5", forecast="2"), age=901)):
        item = build(response).events[0]
        assert item.surprise_calculation.delta is None
        assert item.confirmation.price_direction is None
        assert item.confirmation.evidence_level == "LIMITED"


def m5_bars(closes=(101, 102, 103)):
    at = NOW - timedelta(minutes=15)
    return [bar.model_copy(update={"open_time_utc": at - timedelta(minutes=60 - i * 5)})
            for i, bar in enumerate(minute_bars()[:12])] + [
        Candle(open_time_utc=at + timedelta(minutes=i * 5), open=100, high=max(104, close),
               low=min(99, close), close=close, tick_volume=10, completed=True) for i, close in enumerate(closes)]


def official_snapshot(value=6.3):
    return {"state": "READY", "retrieved_at_utc": NOW.isoformat(), "observations": [
        {"series_id": "GAC", "period": "2026-11-01", "value": value,
         "known_at_utc": NOW.isoformat(), "distinct_values_observed": 1}]}


@pytest.mark.parametrize(("official", "closes", "agreement", "alignment", "level", "stage"), [
    (6.3, (99, 98, 97), "MATCH", "CONSISTENT", "CORROBORATED", "PERSISTENT_REACTION"),
    (6.3, (101, 102, 103), "MATCH", "CONTRADICTS", "LIMITED", "MIXED_EVIDENCE"),
    (6.4, (101, 102, 103), "CONFLICT", "CONTRADICTS", "LIMITED", "MIXED_EVIDENCE"),
])
def test_independent_published_fact_corroboration_or_conflict_is_explicit(official, closes, agreement, alignment, level, stage):
    item = build(calendar(event("Philly Fed Manufacturing Index", -15, actual="6.3", forecast="5.0")),
                 symbol="XAUUSD", candle_status=DataStatus.LIVE, candles=m5_bars(closes),
                 official_release_snapshot=official_snapshot(official)).events[0]
    assert item.confirmation.source_agreement == agreement
    assert item.confirmation.evidence_level == level
    assert item.confirmation.stage == stage
    assert item.reaction.directional_closes == 3
    assert item.reaction.move_in_pre_ranges == 1.5
    assert item.confirmation.scenario_alignment == alignment
    assert item.confirmation.price_direction == ("DOWN" if closes[-1] < 100 else "UP")


def test_a_large_move_with_alternating_closes_is_not_persistent():
    item = build(calendar(event(minutes=-15)), symbol="XAUUSD", candle_status=DataStatus.LIVE,
                 candles=m5_bars((103, 99, 103))).events[0]
    assert item.reaction.change_percent == 3.0
    assert item.confirmation.stage == "M5_OBSERVED"
    assert item.reaction.directional_closes == 2
    assert item.confirmation.evidence_level != "CORROBORATED"


def test_overlapping_releases_and_reversal_are_not_independent_votes():
    at = NOW - timedelta(minutes=15)
    early = [bar.model_copy(update={"open_time_utc": bar.open_time_utc - timedelta(minutes=12)})
             for bar in minute_bars((99.5, 99, 98))]
    item = build(calendar(event("Building Permits", -15), event("Housing Starts", -15)),
                 symbol="XAUUSD", candle_status=DataStatus.LIVE, candles=m5_bars(),
                 early_candle_status=DataStatus.LIVE, early_candles=early).events[0]
    assert item.early_reaction.through_utc == at + timedelta(minutes=3)
    assert item.confirmation.stage == "MIXED_EVIDENCE"
    assert "EARLY_MOVE_REVERSED" in item.confirmation.reason_codes
    assert "OVERLAPPING_RELEASES_NOT_INDEPENDENT" in item.confirmation.reason_codes
    assert item.confirmation.evidence_level == "LIMITED"


def test_before_release_reports_earliest_possible_completed_bar_not_a_prediction():
    at = datetime(2026, 11, 18, 14, 2, 30, tzinfo=UTC)
    item = build(calendar(event(minutes=2.5))).events[0]
    assert item.confirmation.stage == "BEFORE_RELEASE"
    assert item.confirmation.next_check_at_utc == at.replace(second=0) + timedelta(minutes=2)
    assert item.confirmation.price_direction is None


def test_consumer_sentiment_gets_reviewed_growth_scenarios_but_inflation_stays_mixed():
    items = build(calendar(event("Revised UoM Consumer Sentiment"), event("Revised UoM Inflation Expectations"))).events
    assert items[0].family == "GROWTH" and items[0].scenarios
    assert items[1].family == "INFLATION" and {row.gold_bias for row in items[1].scenarios} == {"MIXED"}


@pytest.mark.parametrize("switched", [False, True])
def test_route_reads_m1_and_m5_from_one_verified_broker_scope(monkeypatch, switched):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api.routes import router

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr("app.api.routes.datetime", Clock)
    reads = []
    servers = iter(["Demo-A", "Demo-B" if switched else "Demo-A"])

    def read_bars(symbol, timeframe, limit):
        reads.append((symbol, timeframe, limit))
        return DataStatus.LIVE, [], minute_bars() if timeframe == "M1" else []

    app = FastAPI()
    app.include_router(router)
    app.state.calendar_service = SimpleNamespace(upcoming_usd_events=lambda **_: calendar(event(minutes=-3)))
    app.state.live_service = SimpleNamespace(configured_symbol="XAUUSD", _source_generation=0, adapter=SimpleNamespace(
        connection=lambda _: SimpleNamespace(terminal_connected=True, broker_server=next(servers)), candles=read_bars))
    response = TestClient(app).get("/api/news/intelligence")
    assert response.status_code == 200
    payload = response.json()
    assert {(symbol, tf) for symbol, tf, _ in reads} == {("XAUUSD", "M1"), ("XAUUSD", "M5")}
    assert payload["events"][0]["early_reaction"]["state"] == ("UNAVAILABLE" if switched else "OBSERVED")
    assert payload["broker_server"] == (None if switched else "Demo-A")
    if switched:
        assert "NEWS_BROKER_SCOPE_CHANGED" in payload["reason_codes"]


def test_nonfinite_derived_move_is_rejected_not_serialized():
    bars = minute_bars()
    bars[-4] = bars[-4].model_copy(update={"open": 1e-308, "high": 1, "low": 1e-308, "close": 1e-308})
    bars[-1] = bars[-1].model_copy(update={"high": 1e308, "close": 1e308})
    item = build(calendar(event(minutes=-3)), symbol="XAUUSD", early_candle_status=DataStatus.LIVE, early_candles=bars).events[0]
    assert item.early_reaction.state == "UNAVAILABLE"


@pytest.mark.parametrize("known", ["2026-11-18T13:00:00+00:00", "2026-11-18T14:01:00+00:00"])
def test_official_reference_cannot_be_backdated_or_read_from_the_future(known):
    snapshot = official_snapshot()
    snapshot["observations"][0]["known_at_utc"] = known
    item = build(calendar(event("Philly Fed Manufacturing Index", -15, actual="6.3", forecast="5")),
                 symbol="XAUUSD", candle_status=DataStatus.LIVE, candles=m5_bars((99, 98, 97)),
                 official_release_snapshot=snapshot).events[0]
    assert item.confirmation.source_agreement == "UNAVAILABLE"
    assert item.confirmation.evidence_level != "CORROBORATED"


def test_overlaps_cap_corroboration_even_when_values_match_and_price_persists():
    item = build(calendar(event("Philly Fed Manufacturing Index", -15, actual="6.3", forecast="5"), event("GDP", -15)),
                 symbol="XAUUSD", candle_status=DataStatus.LIVE, candles=m5_bars((99, 98, 97)),
                 official_release_snapshot=official_snapshot()).events[0]
    assert item.confirmation.source_agreement == "MATCH"
    assert item.confirmation.evidence_level == "PARTIAL"


def test_official_only_actual_is_usable_with_public_forecast_but_not_double_counted():
    item = build(calendar(event("Philly Fed Manufacturing Index", -15, forecast="5.0")),
                 symbol="XAUUSD", candle_status=DataStatus.LIVE, candles=m5_bars((99, 98, 97)),
                 official_release_snapshot=official_snapshot()).events[0]
    assert item.actual is None  # original calendar record is not rewritten
    assert item.phase == "OFFICIAL_REFERENCE"
    assert item.surprise_calculation.actual == 6.3
    assert item.surprise_calculation.delta == 1.3
    assert item.surprise_calculation.actual_source == "PHILADELPHIA_FED_MBOS"
    assert item.surprise_calculation.forecast_source == "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT"
    assert item.confirmation.source_agreement == "UNAVAILABLE"  # only one actual source exists
    assert item.confirmation.evidence_level == "PARTIAL"


def test_speech_and_uom_sources_are_verification_links_not_fabricated_feed_confirmations():
    items = build(calendar(event("FOMC Member Waller Speaks"), event("Revised UoM Consumer Sentiment"))).events
    for item in items:
        assert any(ref.role == "ISSUER_RELEASE_LINK" for ref in item.references)
        assert item.official_release is None
        assert item.confirmation.source_agreement == "UNAVAILABLE"
