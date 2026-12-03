from datetime import UTC, datetime, timedelta
import json
import sqlite3
from urllib.error import HTTPError

import pytest

NOW = datetime(2026, 11, 16, 12, tzinfo=UTC)


def treasury_xml(value="1.91", period="2026-11-13"):
    return f'''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices" xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata">
    <title>DailyTreasuryRealYieldCurveRateData</title><entry><content><m:properties>
    <d:NEW_DATE>{period}T00:00:00</d:NEW_DATE><d:TC_5YEAR>-0.25</d:TC_5YEAR><d:TC_10YEAR>{value}</d:TC_10YEAR>
    </m:properties></content></entry></feed>'''.encode()


def cot_json(**changes):
    row = {"market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.", "cftc_contract_market_code": "088691",
           "report_date_as_yyyy_mm_dd": "2026-11-10T00:00:00.000", "open_interest_all": "400000",
           "m_money_positions_long_all": "120000", "m_money_positions_short_all": "20000"}
    return json.dumps([{**row, **changes}]).encode()


def test_treasury_observations_keep_daily_percent_units_and_negative_real_yields(tmp_path):
    from app.adapters.official_context import TreasuryRealYieldAdapter
    calls = []
    def fetch(url):
        calls.append(url)
        return treasury_xml()
    adapter = TreasuryRealYieldAdapter(tmp_path / "sources.db", fetch=fetch)
    assert adapter.snapshot(now=NOW)["state"] == "UNAVAILABLE"
    assert calls == []  # A coordinator read must never fetch the network.
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    values = {item["series_id"]: item for item in result["observations"]}
    assert values["TC_10YEAR"]["value"] == 1.91
    assert values["TC_5YEAR"]["value"] == -0.25
    assert values["TC_10YEAR"]["period"] == "2026-11-13"
    assert values["TC_10YEAR"]["units"] == "PERCENT_PER_ANNUM"
    assert values["TC_10YEAR"]["release_time_utc"] is None
    assert values["TC_10YEAR"]["known_at_utc"] == NOW.isoformat()
    restored = TreasuryRealYieldAdapter(tmp_path / "sources.db", fetch=fetch)
    restored.refresh_if_due(now=NOW + timedelta(minutes=1))
    assert len(calls) == 1
    assert "field_tdr_date_value=2026" in calls[0]
    assert restored.snapshot(now=NOW + timedelta(hours=7))["state"] == "DELAYED"


def test_cot_is_exact_gold_futures_positioning_not_spot_volume_or_flow(tmp_path):
    from app.adapters.official_context import CFTCPositioningAdapter
    result = CFTCPositioningAdapter(tmp_path / "cot.db", fetch=lambda url: cot_json()).refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert result["cadence"] == "WEEKLY_LAGGED"
    assert result["kind"] == "FUTURES_POSITIONING_NOT_LIVE_FLOW"
    values = {item["series_id"]: item for item in result["observations"]}
    assert values["GOLD_MANAGED_MONEY_NET"]["value"] == 100000
    assert values["GOLD_OPEN_INTEREST"]["value"] == 400000
    assert values["GOLD_MANAGED_MONEY_NET"]["units"] == "FUTURES_CONTRACTS"
    assert values["GOLD_MANAGED_MONEY_NET"]["period"] == "2026-11-10"
    assert values["GOLD_MANAGED_MONEY_NET"]["release_time_utc"] is None


@pytest.mark.parametrize("feed,payload", [
    ("treasury", treasury_xml("NaN")), ("treasury", b"<html>unavailable</html>"),
    ("treasury", treasury_xml(period="2026-11-17")),
    ("treasury", treasury_xml().decode().replace("<feed", "<!DOCTYPE feed [<!ENTITY rate '2.50'>]><feed", 1).replace("1.91", "&rate;").encode("utf-16")),
    ("cot", cot_json(cftc_contract_market_code="084691")),
    ("cot", cot_json(m_money_positions_long_all="400001")),
    ("cot", cot_json(m_money_positions_short_all="1.5")),
    ("cot", cot_json(report_date_as_yyyy_mm_dd="2026-11-17T00:00:00.000")),
])
def test_bad_source_contract_is_unavailable_without_invented_values(tmp_path, feed, payload):
    from app.adapters.official_context import CFTCPositioningAdapter, TreasuryRealYieldAdapter
    cls = TreasuryRealYieldAdapter if feed == "treasury" else CFTCPositioningAdapter
    result = cls(tmp_path / "bad.db", fetch=lambda url: payload).refresh_if_due(now=NOW)
    assert result["state"] == "UNAVAILABLE"
    assert result["observations"] == []
    assert result["fetch_status"] == "SOURCE_ERROR"


def test_successful_fetch_of_old_report_is_delayed_not_current(tmp_path):
    from app.adapters.official_context import CFTCPositioningAdapter
    result = CFTCPositioningAdapter(tmp_path / "old.db", fetch=lambda url: cot_json(report_date_as_yyyy_mm_dd="2026-11-03T00:00:00.000")).refresh_if_due(now=NOW)
    assert result["fetch_status"] == "SUCCESS"
    assert result["state"] == "DELAYED"
    assert "LATEST_PUBLISHED_PERIOD_OLD" in result["reason_codes"]


def test_rate_limit_survives_restart_and_preserves_previous_known_values(tmp_path):
    from app.adapters.official_context import TreasuryRealYieldAdapter
    path = tmp_path / "backoff.db"
    TreasuryRealYieldAdapter(path, fetch=lambda url: treasury_xml()).refresh_if_due(now=NOW)
    calls = []
    def limited(url):
        calls.append(url)
        raise HTTPError(url, 429, "limited", {"Retry-After": "86400"}, None)
    result = TreasuryRealYieldAdapter(path, fetch=limited).refresh_if_due(now=NOW + timedelta(hours=6))
    assert result["state"] == "DELAYED"
    assert "RATE_LIMITED" in result["reason_codes"]
    assert next(item for item in result["observations"] if item["series_id"] == "TC_10YEAR")["value"] == 1.91
    TreasuryRealYieldAdapter(path, fetch=limited).refresh_if_due(now=NOW + timedelta(hours=13))
    assert len(calls) == 1


def test_revisions_are_append_only_and_missing_treasury_value_is_not_zero_filled(tmp_path):
    from app.adapters.official_context import TreasuryRealYieldAdapter
    path = tmp_path / "vintages.db"
    bodies = iter([treasury_xml(), treasury_xml("2.00"), treasury_xml("")])
    adapter = TreasuryRealYieldAdapter(path, fetch=lambda url: next(bodies))
    adapter.refresh_if_due(now=NOW)
    revision = adapter.refresh_if_due(now=NOW + timedelta(hours=6))
    assert next(item for item in revision["observations"] if item["series_id"] == "TC_5YEAR")["known_at_utc"] == NOW.isoformat()
    assert next(item for item in revision["observations"] if item["series_id"] == "TC_10YEAR")["known_at_utc"] == (NOW + timedelta(hours=6)).isoformat()
    missing = adapter.refresh_if_due(now=NOW + timedelta(hours=12))
    assert [item["series_id"] for item in missing["observations"]] == ["TC_5YEAR"]
    assert "MISSING_VALUES_NOT_FILLED" in missing["reason_codes"]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT value FROM intelligence_macro_vintages WHERE series_id='TC_10YEAR' ORDER BY first_observed_at_utc").fetchall() == [(1.91,), (2.0,)]


def test_free_sources_refresh_independently_and_snapshots_do_not_fetch(tmp_path):
    from app.adapters.official_context import OfficialContextAdapter
    from app.adapters.public_macro import PublicMacroAdapter
    from types import SimpleNamespace
    seen = []
    def broken():
        seen.append("broken")
        raise RuntimeError("source failed")
    def healthy():
        seen.append("healthy")
    hub = OfficialContextAdapter(PublicMacroAdapter(tmp_path / "hub.db", fetch=lambda: {}), [
        SimpleNamespace(refresh_if_due=broken, snapshot=lambda: {"source": "one", "state": "UNAVAILABLE"}),
        SimpleNamespace(refresh_if_due=healthy, snapshot=lambda: {"source": "two", "state": "READY"}),
    ])
    assert hub.snapshot()["reference_sources"][1]["state"] == "READY"
    assert seen == []
    hub.refresh_if_due()
    assert seen == ["broken", "healthy"]


def test_rejects_oversized_response_and_duplicate_period_without_losing_good_cache(tmp_path):
    from app.adapters.official_context import CFTCPositioningAdapter
    path = tmp_path / "safe-cache.db"
    duplicate = json.loads(cot_json()) * 2
    bodies = iter([cot_json(), json.dumps(duplicate).encode(), b"x" * 1_000_001])
    adapter = CFTCPositioningAdapter(path, fetch=lambda url: next(bodies))
    adapter.refresh_if_due(now=NOW)
    for hour in (6, 12):
        result = adapter.refresh_if_due(now=NOW + timedelta(hours=hour))
        assert result["state"] == "DELAYED"
        assert result["fetch_status"] == "SOURCE_ERROR"
        assert len(result["observations"]) == 4
        assert result["retrieved_at_utc"] == NOW.isoformat()


def test_reference_http_date_backoff_and_timeout_do_not_fill_absent_reports(tmp_path):
    from app.adapters.official_context import CFTCPositioningAdapter
    calls = []
    def unavailable(url):
        calls.append(url)
        raise HTTPError(url, 503, "busy", {"Retry-After": "Tue, 17 Nov 2026 12:00:00 GMT"}, None)
    path = tmp_path / "http-date.db"
    first = CFTCPositioningAdapter(path, fetch=unavailable).refresh_if_due(now=NOW)
    CFTCPositioningAdapter(path, fetch=unavailable).refresh_if_due(now=NOW + timedelta(hours=7))
    assert len(calls) == 1
    assert first["state"] == "UNAVAILABLE"
    assert first["observations"] == []
    def timeout(url):
        raise TimeoutError("timed out")
    assert CFTCPositioningAdapter(tmp_path / "timeout.db", fetch=timeout).refresh_if_due(now=NOW)["state"] == "UNAVAILABLE"


def test_known_at_is_after_response_arrival_not_request_start(tmp_path, monkeypatch):
    from app.adapters import official_context
    moment = [NOW]
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment[0]
    monkeypatch.setattr(official_context, "datetime", Clock)
    def fetch(url):
        moment[0] += timedelta(seconds=4)
        return treasury_xml()
    result = official_context.TreasuryRealYieldAdapter(tmp_path / "clock.db", fetch=fetch).refresh_if_due()
    assert result["retrieved_at_utc"] == "2026-11-16T12:00:04+00:00"
    assert result["observations"][0]["known_at_utc"] == "2026-11-16T12:00:04+00:00"


def test_retry_after_seconds_start_at_error_arrival_not_request_start(tmp_path, monkeypatch):
    from app.adapters import official_context
    moment = [NOW]
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return moment[0]
    monkeypatch.setattr(official_context, "datetime", Clock)
    def limited(url):
        moment[0] += timedelta(seconds=4)
        raise HTTPError(url, 429, "limited", {"Retry-After": "86400"}, None)
    result = official_context.TreasuryRealYieldAdapter(tmp_path / "limited-clock.db", fetch=limited).refresh_if_due()
    assert result["next_attempt_utc"] == "2026-11-17T12:00:04+00:00"
def test_corrupt_reference_cache_is_unavailable_and_can_refresh(tmp_path):
    from app.adapters.official_context import TreasuryRealYieldAdapter
    from app.storage.database import write_calendar_cache
    from datetime import UTC, datetime
    now = datetime(2026, 11, 19, tzinfo=UTC)
    adapter = TreasuryRealYieldAdapter(tmp_path / "corrupt.db", fetch=lambda url: b"invalid")
    write_calendar_cache(adapter.database_path, adapter.source, now, {"observations": None, "next_attempt_utc": "bad"})
    assert adapter.snapshot(now=now)["state"] == "UNAVAILABLE"
    assert adapter.refresh_if_due(now=now)["state"] == "UNAVAILABLE"


def test_each_optional_snapshot_is_isolated_without_discarding_healthy_references():
    from types import SimpleNamespace
    from app.adapters.official_context import OfficialContextAdapter
    def fail():
        raise TimeoutError("synthetic")
    healthy = {"source": "HEALTHY_TEST_SOURCE", "state": "READY", "observations": []}
    result = OfficialContextAdapter(SimpleNamespace(snapshot=fail), [SimpleNamespace(source="BROKEN_TEST_SOURCE", snapshot=fail), SimpleNamespace(snapshot=lambda: healthy)]).snapshot()
    assert result["state"] == "UNAVAILABLE"
    assert result["reference_sources"][0]["state"] == "UNAVAILABLE"
    assert result["reference_sources"][1] == healthy
