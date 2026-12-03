from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

AT = datetime(2026, 11, 24, 13, 30, tzinfo=UTC)


def vintage(**changes):
    return {"source": "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", "source_url": "https://www.forexfactory.com/calendar",
            "title": "Prelim GDP q/q", "event_time_utc": AT.isoformat(),
            "known_at_utc": (AT - timedelta(minutes=5)).isoformat(), "forecast": "2.0%", **changes}


def test_calendar_forecast_contract_does_not_claim_market_consensus():
    from app.schemas.evidence import CalendarForecastVintage
    row = CalendarForecastVintage.model_validate(vintage())
    assert row.data_class == "PUBLIC_CALENDAR_FORECAST"
    assert row.signal_authority is False
    assert row.forecast == "2.0%"
    with pytest.raises(ValidationError):
        CalendarForecastVintage.model_validate(vintage(actual=2.1))


@pytest.mark.parametrize("changes", [
    {"known_at_utc": AT.isoformat()}, {"known_at_utc": AT.replace(tzinfo=None).isoformat()},
    {"event_time_utc": "invalid"}, {"forecast": "NaN"}, {"forecast": ""},
    {"source_url": "javascript:alert(1)"}, {"signal_authority": True},
])
def test_bad_or_late_forecast_cannot_enter_evidence(changes):
    from app.schemas.evidence import CalendarForecastVintage
    with pytest.raises(ValidationError):
        CalendarForecastVintage.model_validate(vintage(**changes))


def test_malformed_forecast_vintage_does_not_crash_news_or_become_prior_knowledge():
    from app.schemas.market import CalendarEvent, DataStatus, EventsResponse
    from app.services.news_intelligence import build_news_intelligence
    now = AT + timedelta(minutes=5)
    event = CalendarEvent(title="Prelim GDP q/q", currency="USD", impact="High", event_time_utc=AT,
        event_time_manila=AT, forecast="9.0%", actual="2.2%", source_url="https://www.forexfactory.com/calendar")
    calendar = EventsResponse(data_status=DataStatus.LIVE, observed_at_utc=now, source_timestamp_utc=now,
                              source_url=event.source_url, events=[event])
    result = build_news_intelligence(calendar, now=now, consensus_vintages=[vintage(known_at_utc="not-a-date")])
    assert result.events[0].pre_release_consensus is None
    assert "FORECAST_VINTAGE_INVALID" in result.reason_codes
    assert result.events[0].surprise_calculation.forecast_basis == "CURRENT_DISPLAY_NOT_ORIGINAL_VINTAGE"


def test_surprise_contract_rejects_nonfinite_actuals():
    from app.schemas.news import NewsSurpriseCalculation
    with pytest.raises(ValidationError):
        NewsSurpriseCalculation(actual=float("nan"))


def test_forecasts_are_ordered_by_instant_not_timezone_text():
    from app.schemas.market import CalendarEvent, DataStatus, EventsResponse
    from app.services.news_intelligence import build_news_intelligence
    now = AT + timedelta(minutes=5)
    event = CalendarEvent(title="Prelim GDP q/q", currency="USD", event_time_utc=AT, event_time_manila=AT,
                          actual="2.2%", source_url="https://www.forexfactory.com/calendar")
    calendar = EventsResponse(data_status=DataStatus.LIVE, observed_at_utc=now, source_timestamp_utc=now,
                              source_url=event.source_url, events=[event])
    result = build_news_intelligence(calendar, now=now, consensus_vintages=[
        vintage(forecast="1.0%", known_at_utc="2026-11-24T21:20:00+08:00"), vintage(forecast="2.0%")])
    assert result.events[0].pre_release_consensus["forecast"] == "2.0%"
