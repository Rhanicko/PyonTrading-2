from datetime import timedelta

import pytest

from test_news_intelligence import NOW, build, calendar, event


def reference(
    source="CENSUS_ADVANCE_RETAIL",
    series="44X72_MPCSM_SA",
    units="PERCENT_MOM_SA",
    value=0.4,
):
    return {
        "source": source,
        "state": "READY",
        "source_url": "https://www.census.gov/econ_datasets/",
        "retrieved_at_utc": NOW.isoformat(),
        "observations": [
            {
                "series_id": series,
                "period": "2026-10-01",
                "value": value,
                "units": units,
                "known_at_utc": NOW.isoformat(),
                "distinct_values_observed": 2,
                "earlier_observed_values": [
                    {
                        "value": 0.3,
                        "first_observed_at_utc": (
                            NOW - timedelta(minutes=1)
                        ).isoformat(),
                    }
                ],
            }
        ],
    }


@pytest.mark.parametrize(
    "title,source,series,units,actual",
    [
        (
            "Retail Sales m/m",
            "CENSUS_ADVANCE_RETAIL",
            "44X72_MPCSM_SA",
            "PERCENT_MOM_SA",
            0.4,
        ),
        (
            "Core Retail Sales m/m",
            "CENSUS_ADVANCE_RETAIL",
            "44Y72_MPCSM_SA",
            "PERCENT_MOM_SA",
            0.4,
        ),
        (
            "Durable Goods Orders m/m",
            "CENSUS_ADVANCE_DURABLES",
            "MDM_MPCNO_SA",
            "PERCENT_MOM_SA",
            0.4,
        ),
        (
            "Core Durable Goods Orders m/m",
            "CENSUS_ADVANCE_DURABLES",
            "DXT_MPCNO_SA",
            "PERCENT_MOM_SA",
            0.4,
        ),
        (
            "Unemployment Rate",
            "BLS_REVIEWED_MONTHLY_SERIES",
            "LNS14000000",
            "PERCENT_SA",
            4.2,
        ),
    ],
)
def test_reviewed_event_families_use_exact_period_and_percent_units(
    title, source, series, units, actual
):
    snapshot = reference(source, series, units, actual)
    item = build(
        calendar(event(title, -3, forecast=f"{actual - 0.1:.1f}%")),
        official_release_snapshots={source: snapshot},
    ).events[0]
    assert item.phase == "OFFICIAL_REFERENCE"
    assert item.official_release.source == source
    assert item.official_release.actual == actual
    assert item.official_release.distinct_values_observed == 2
    assert item.official_release.release_time_utc is None
    assert item.surprise_calculation.delta == pytest.approx(0.1)
    assert (
        item.surprise_calculation.forecast_basis
        == "CURRENT_DISPLAY_NOT_ORIGINAL_VINTAGE"
    )
    assert (
        item.confirmation.source_agreement == "UNAVAILABLE"
    )  # no calendar actual to corroborate
    assert item.direction == "UNCONFIRMED"


@pytest.mark.parametrize(
    "fault",
    [
        "wrong_period",
        "wrong_units",
        "wrong_series",
        "early_known",
        "malformed_known",
        "naive_known",
        "nan",
        "duplicate",
    ],
)
def test_bad_official_fact_does_not_crash_or_supply_an_actual(fault):
    from app.adapters.structured_releases import structured_release_fact

    snapshot = reference()
    row = snapshot["observations"][0]
    if fault == "wrong_period":
        row["period"] = "2026-09-01"
    elif fault == "wrong_units":
        row["units"] = "MILLIONS_USD_SA"
    elif fault == "wrong_series":
        row["series_id"] = "44X72_SM_SA"
    elif fault == "early_known":
        row["known_at_utc"] = (NOW - timedelta(hours=1)).isoformat()
    elif fault == "malformed_known":
        row["known_at_utc"] = "not-a-date"
    elif fault == "naive_known":
        row["known_at_utc"] = "2026-11-18T14:00:00"
    elif fault == "nan":
        row["value"] = float("nan")
    else:
        snapshot["observations"].append(row.copy())
    fact = structured_release_fact(event("Retail Sales m/m", -3), snapshot, now=NOW)
    assert fact is not None and fact["actual"] is None


def test_official_revision_conflict_is_visible_without_selecting_convenient_number():
    item = build(
        calendar(event("Retail Sales m/m", -3, actual="0.2%", forecast="0.3%")),
        official_release_snapshots={"CENSUS_ADVANCE_RETAIL": reference()},
    ).events[0]
    assert item.confirmation.source_agreement == "CONFLICT"
    assert item.confirmation.stage == "MIXED_EVIDENCE"
    assert item.official_release.actual == 0.4
    assert item.surprise_calculation.actual == 0.2
    assert item.surprise_calculation.delta == -0.1


def test_news_http_route_reads_new_census_cache_without_an_external_fetch(
    tmp_path, monkeypatch
):
    from datetime import datetime
    from types import SimpleNamespace
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.adapters.census_demand import CensusDemandAdapter
    from app.api.routes import router
    from test_census_demand import bulk

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr("app.api.routes.datetime", Clock)
    monkeypatch.setattr("app.adapters.official_context.datetime", Clock)
    path = tmp_path / "http.db"
    CensusDemandAdapter(path, program="MARTS", fetch=lambda _: bulk()).refresh_if_due(
        now=NOW
    )
    app = FastAPI()
    app.include_router(router)
    app.state.database_path = path
    app.state.calendar_service = SimpleNamespace(
        upcoming_usd_events=lambda **kwargs: calendar(
            event("Retail Sales m/m", -3, forecast="0.3%")
        )
    )
    app.state.live_service = SimpleNamespace(configured_symbol=None, adapter=None)
    response = TestClient(app).get("/api/news/intelligence")
    assert response.status_code == 200
    item = response.json()["events"][0]
    assert item["official_release"]["source"] == "CENSUS_ADVANCE_RETAIL"
    assert item["surprise_calculation"]["delta"] == 0.1
