from datetime import UTC, datetime, timedelta

from app.schemas.market import CalendarEvent


def test_consensus_vintages_are_pre_release_append_only_and_do_not_backdate(tmp_path):
    from app.storage.news_consensus import record_consensus, consensus_for
    at = datetime(2026, 11, 24, 13, 30, tzinfo=UTC)
    event = CalendarEvent(title="Prelim GDP q/q", currency="USD", impact="High", event_time_utc=at,
                          event_time_manila=at, forecast="2.0%", source_url="https://www.forexfactory.com/calendar")
    path = tmp_path / "news.db"
    assert record_consensus(path, events=[event], observed_at=at-timedelta(minutes=30)) == 1
    assert record_consensus(path, events=[event], observed_at=at-timedelta(minutes=20)) == 0
    changed = event.model_copy(update={"forecast": "2.1%"})
    assert record_consensus(path, events=[changed], observed_at=at-timedelta(minutes=10)) == 1
    assert record_consensus(path, events=[changed.model_copy(update={"forecast": "9.9%"})], observed_at=at+timedelta(seconds=1)) == 0
    first = consensus_for(path, event=event, as_of=at-timedelta(minutes=25))
    assert first["forecast"] == "2.0%"
    final = consensus_for(path, event=event, as_of=at+timedelta(hours=1))
    assert final["forecast"] == "2.1%"
    assert final["known_at_utc"] == (at-timedelta(minutes=10)).isoformat()
    assert final["distinct_vintages"] == 2
    assert consensus_for(path, event=event.model_copy(update={"title": "Other GDP"}), as_of=at) is None


def test_news_calculation_prefers_timestamped_pre_release_consensus_over_revised_forecast():
    from app.services.news_intelligence import build_news_intelligence
    from app.schemas.market import DataStatus, EventsResponse
    at = datetime(2026, 11, 24, 13, 30, tzinfo=UTC)
    event = CalendarEvent(title="Prelim GDP q/q", currency="USD", impact="High", event_time_utc=at,
        event_time_manila=at, forecast="9.9%", actual="2.2%", source_url="https://www.forexfactory.com/calendar")
    now = at+timedelta(minutes=5)
    result = build_news_intelligence(EventsResponse(data_status=DataStatus.LIVE, source_timestamp_utc=now,
        observed_at_utc=now, events=[event], source_url=event.source_url), now=now,
        consensus_vintages=[{"title": event.title, "event_time_utc": at.isoformat(), "forecast": "2.0%",
           "known_at_utc": (at-timedelta(minutes=10)).isoformat(), "source": event.source, "source_url": event.source_url,
           "distinct_vintages": 1}])
    assert result.events[0].surprise_calculation.delta == .2
    assert result.events[0].pre_release_consensus["forecast"] == "2.0%"
    assert result.events[0].surprise_calculation.forecast_basis == "OBSERVED_PRE_RELEASE_VINTAGE"


def test_calendar_archive_records_fresh_forecasts_without_a_completed_market_review(tmp_path):
    from app.adapters.calendar import ForexFactoryCalendarAdapter
    from app.storage.news_consensus import consensus_for
    at = datetime.now(UTC)+timedelta(hours=2)
    event = CalendarEvent(title="Initial Jobless Claims", currency="USD", impact="High", event_time_utc=at,
                          event_time_manila=at, forecast="205K", source_url="https://www.forexfactory.com/calendar")
    path = tmp_path / "calendar.db"
    adapter = ForexFactoryCalendarAdapter("https://example.test/calendar", database_path=path)
    adapter._fetch_events = lambda: [event]
    result = adapter.upcoming_usd_events()
    assert consensus_for(path, event=event, as_of=datetime.now(UTC))["known_at_utc"] == result.source_timestamp_utc.isoformat()


def test_historical_news_study_consumes_consensus_ledger_without_creating_actuals():
    from app.analysis.shadow_research import evaluate_event_studies
    at = datetime(2026, 11, 24, 13, 30, tzinfo=UTC)
    vintage = {"title": "Prelim GDP q/q", "event_time_utc": at.isoformat(), "forecast": "2.0%",
        "known_at_utc": (at-timedelta(minutes=10)).isoformat(), "source": "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT",
        "source_url": "https://www.forexfactory.com/calendar"}
    result = evaluate_event_studies([], [], [], now=at+timedelta(hours=1), consensus_vintages=[vintage])
    assert result["total_events"] == 1
    assert result["events"][0]["forecast"] == "2.0%"
    assert result["events"][0]["actual_source"] is None
    assert result["comparable_surprises"] == 0
