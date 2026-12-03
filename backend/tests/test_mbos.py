from datetime import UTC, datetime, timedelta

import pytest

NOW = datetime(2026, 11, 19, 14, tzinfo=UTC)
CSV = b"DATE,GAC,NOC,PPC\r\nOct-26,20.9,4.3,43.2\r\nNov-26,6.3,-0.4,58.2\r\n"


def test_official_mbos_contract_values_units_cache_and_revision_vintages(tmp_path):
    from app.adapters.mbos import ManufacturingOutlookAdapter
    calls = []
    values = iter([CSV, CSV.replace(b"6.3", b"6.4")])
    def fetch(url):
        calls.append(url)
        return next(values)
    adapter = ManufacturingOutlookAdapter(tmp_path / "news.db", fetch=fetch)
    first = adapter.refresh_if_due(now=NOW)
    headline = next(item for item in first["observations"] if item["series_id"] == "GAC" and item["period"] == "2026-11-01")
    assert headline["value"] == 6.3
    assert headline["units"] == "SEASONALLY_ADJUSTED_DIFFUSION_INDEX"
    assert headline["release_time_utc"] is None
    adapter.refresh_if_due(now=NOW + timedelta(minutes=1))
    assert len(calls) == 1
    revised = adapter.refresh_if_due(now=NOW + timedelta(minutes=16))
    headline = next(item for item in revised["observations"] if item["series_id"] == "GAC" and item["period"] == "2026-11-01")
    assert headline["distinct_values_observed"] == 2
    assert headline["earlier_observed_values"][0]["value"] == 6.3


@pytest.mark.parametrize("raw", [b"wrong,csv\n1,2", CSV.replace(b"6.3", b"NaN"), CSV.replace(b"6.3", b"101"), CSV + b"Nov-26,2,3,4\n"])
def test_invalid_release_is_explicitly_unavailable(tmp_path, raw):
    from app.adapters.mbos import ManufacturingOutlookAdapter
    adapter = ManufacturingOutlookAdapter(tmp_path / "bad.db", fetch=lambda url: raw)
    assert adapter.refresh_if_due(now=NOW)["state"] == "UNAVAILABLE"


def test_official_fact_matches_exact_event_period_without_invented_consensus(tmp_path):
    from app.adapters.mbos import ManufacturingOutlookAdapter, release_fact
    from app.schemas.market import CalendarEvent
    snapshot = ManufacturingOutlookAdapter(tmp_path / "fact.db", fetch=lambda url: CSV).refresh_if_due(now=NOW)
    event = CalendarEvent(title="Philly Fed Manufacturing Index", currency="USD", impact="Medium",
        event_time_utc=NOW - timedelta(minutes=30), event_time_manila=NOW - timedelta(minutes=30), source_url="https://example.test/calendar")
    fact = release_fact(event, snapshot, now=NOW)
    assert fact["actual"] == 6.3
    assert fact["consensus"] is None
    assert fact["previous_period_value"] == 20.9
    assert release_fact(event, snapshot, now=NOW - timedelta(hours=1))["actual"] is None
    assert release_fact(event.model_copy(update={"title": "Unemployment Claims"}), snapshot, now=NOW) is None
