import json
from datetime import UTC, datetime
from io import BytesIO
from zipfile import ZipFile

import pytest

NOW = datetime(2026, 11, 20, 5, tzinfo=UTC)


def census_zip():
    data = '''CATEGORIES
cat_idx,cat_code,cat_desc,cat_indent
1,APERMITS,Annual Rate for Housing Units Authorized in Permit-Issuing Places,0
4,ASTARTS,Annual Rate for Housing Units Started,0

DATA TYPES
dt_idx,dt_code,dt_desc,dt_unit
1,TOTAL,Total Units,K

GEO LEVELS
geo_idx,geo_code,geo_desc
1,US,United States

TIME PERIODS
per_idx,per_name
1,Oct-2026

DATA
per_idx,cat_idx,dt_idx,et_idx,geo_idx,is_adj,val
1,1,1,0,1,1,1400
1,4,1,0,1,1,1300
1,1,1,0,1,0,99
'''
    body = BytesIO()
    with ZipFile(body, "w") as z:
        z.writestr("RESCONST-mf.csv", data)
    return body.getvalue()


def test_census_bulk_contract_selects_us_total_annualized_adjusted_not_error_or_raw(tmp_path):
    from app.adapters.structured_releases import CensusConstructionAdapter
    result = CensusConstructionAdapter(tmp_path / "census.db", fetch=lambda _: census_zip()).refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert {r["series_id"]: r["value"] for r in result["observations"]} == {"APERMITS_TOTAL_SAAR": 1400., "ASTARTS_TOTAL_SAAR": 1300.}
    assert all(r["units"] == "THOUSANDS_OF_UNITS_SAAR" for r in result["observations"])
    assert all(r["period"] == "2026-10-01" and r["release_time_utc"] is None for r in result["observations"])
    assert all(r["known_at_utc"] == NOW.isoformat() for r in result["observations"])


def test_census_bulk_rejects_schema_changes_and_oversized_archive_member(tmp_path):
    from app.adapters.structured_releases import CensusConstructionAdapter
    adapter = CensusConstructionAdapter(tmp_path / "census.db")
    body = BytesIO()
    with ZipFile(body, "w") as z:
        z.writestr("RESCONST-mf.csv", "X"*5000001)
    with pytest.raises(ValueError, match="CENSUS"):
        adapter.parse(body.getvalue(), NOW)


def test_bea_gdp_structured_value_validates_series_units_and_keeps_key_private(tmp_path):
    from app.adapters.structured_releases import BEAGDPAdapter
    payload = {"BEAAPI": {"Results": {"Data": [
        {"TableName": "T10101", "LineNumber": "1", "SeriesCode": "A191RL", "LineDescription": "Gross domestic product",
         "TimePeriod": "2026Q3", "CL_UNIT": "Percent change, annual rate", "UNIT_MULT": "0", "DataValue": "2.2"}]}}}
    seen = []
    def fetch(url):
        seen.append(url)
        return json.dumps(payload).encode()
    adapter = BEAGDPAdapter(tmp_path / "bea.db", api_key="test-secret", fetch=fetch)
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert result["observations"][0]["value"] == 2.2
    assert result["observations"][0]["period"] == "2026-07-01"
    assert result["observations"][0]["release_time_utc"] is None
    assert "test-secret" in seen[0]
    assert "test-secret" not in json.dumps(result)
    payload["BEAAPI"]["Results"]["Data"][0]["CL_UNIT"] = "Billions of dollars"
    with pytest.raises(ValueError):
        adapter.parse(json.dumps(payload).encode(), NOW)
    assert BEAGDPAdapter(tmp_path / "absent.db", fetch=lambda _: pytest.fail("No key must not fetch")).refresh_if_due(now=NOW)["state"] == "NOT_CONFIGURED"


def test_structured_news_fact_requires_exact_family_period_and_post_release_knowledge():
    from app.adapters.structured_releases import structured_release_fact
    from app.schemas.market import CalendarEvent
    from app.services.news_confirmation import calculate_surprise, official_actual_text
    at = datetime(2026, 11, 18, 13, 30, tzinfo=UTC)
    event = CalendarEvent(title="Building Permits", currency="USD", impact="High", event_time_utc=at,
        event_time_manila=at, source_url="https://www.forexfactory.com/calendar")
    source = {"source": "CENSUS_RESIDENTIAL_CONSTRUCTION", "state": "READY", "source_url": "https://www.census.gov/econ_datasets/",
        "retrieved_at_utc": NOW.isoformat(), "observations": [{"series_id": "APERMITS_TOTAL_SAAR", "period": "2026-10-01",
        "value": 1295., "units": "THOUSANDS_OF_UNITS_SAAR", "known_at_utc": NOW.isoformat()}]}
    fact = structured_release_fact(event, source, now=NOW)
    assert fact["actual"] == 1295.
    assert calculate_surprise(official_actual_text(fact), "1.295M").delta == 0
    assert fact["release_time_utc"] is None
    source["observations"][0]["known_at_utc"] = "2026-11-18T13:00:00+00:00"
    assert structured_release_fact(event, source, now=NOW)["actual"] is None
    assert structured_release_fact(event.model_copy(update={"title": "Housing Other"}), source, now=NOW) is None
