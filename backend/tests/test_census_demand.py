from datetime import UTC, datetime
from io import BytesIO
from zipfile import ZipFile

import pytest

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)


def bulk(
    program="MARTS", *, units="PCT", value="0.4", period="Oct-2026", duplicate=False
):
    category, kind = ("44X72", "MPCSM") if program == "MARTS" else ("MDM", "MPCNO")
    header = (
        "per_idx,cat_idx,dt_idx,"
        + ("et_idx," if program == "MARTS" else "")
        + "geo_idx,is_adj,val"
    )
    dimensions = "1,1,1," + ("0," if program == "MARTS" else "") + "1,1,"
    text = f"""CATEGORIES
cat_idx,cat_code,cat_desc,cat_indent
1,{category},Total,0

DATA TYPES
dt_idx,dt_code,dt_desc,dt_unit
1,{kind},Monthly percent change,{units}

GEO LEVELS
geo_idx,geo_code,geo_desc
1,US,U.S. Total

TIME PERIODS
per_idx,per_name
1,{period}

DATA
{header}
{dimensions}{value}
"""
    if duplicate:
        text += dimensions + value + "\n"
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr(program + "-mf.csv", text)
    return out.getvalue()


@pytest.mark.parametrize(
    "program,series", [("MARTS", "44X72_MPCSM_SA"), ("M3ADV", "MDM_MPCNO_SA")]
)
def test_census_demand_uses_source_percent_changes_not_level_as_surprise(
    tmp_path, program, series
):
    from app.adapters.census_demand import CensusDemandAdapter

    result = CensusDemandAdapter(
        tmp_path / "demand.db", program=program, fetch=lambda _: bulk(program)
    ).refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    point = result["observations"][0]
    assert point["series_id"] == series
    assert point["units"] == "PERCENT_MOM_SA"
    assert point["value"] == 0.4
    assert point["release_time_utc"] is None
    assert point["known_at_utc"] == NOW.isoformat()
    assert point["data_class"] == "PUBLISHED_REFERENCE"


@pytest.mark.parametrize(
    "changes",
    [
        {"units": "K"},
        {"value": "NaN"},
        {"value": "Infinity"},
        {"period": "Dec-2026"},
        {"duplicate": True},
    ],
)
def test_census_invalid_contract_cannot_be_current(tmp_path, changes):
    from app.adapters.census_demand import CensusDemandAdapter

    adapter = CensusDemandAdapter(
        tmp_path / "demand.db", program="MARTS", fetch=lambda _: bulk(**changes)
    )
    assert adapter.refresh_if_due(now=NOW)["state"] == "UNAVAILABLE"


def test_census_missing_is_not_zero_and_wrong_archive_is_rejected(tmp_path):
    from app.adapters.census_demand import CensusDemandAdapter

    adapter = CensusDemandAdapter(tmp_path / "demand.db", program="MARTS")
    points, missing = adapter.parse(bulk(value="NA"), NOW)
    assert missing and not points
    with pytest.raises(ValueError):
        adapter.parse(bulk("M3ADV"), NOW)


def test_census_demand_cannot_select_an_unreviewed_bulk_program(tmp_path):
    from app.adapters.census_demand import CensusDemandAdapter

    with pytest.raises(ValueError):
        CensusDemandAdapter(tmp_path / "demand.db", program="UNKNOWN")


def test_retail_statistical_error_rows_have_no_data_type_and_are_not_sales(tmp_path):
    from app.adapters.census_demand import CensusDemandAdapter
    original = bulk()
    out = BytesIO()
    with ZipFile(BytesIO(original)) as archive:
        text = archive.read("MARTS-mf.csv").decode()
    # Real MARTS standard-error rows use dt_idx=0, et_idx>0.
    text += "1,1,0,1,1,1,99\n"
    with ZipFile(out, "w") as archive:
        archive.writestr("MARTS-mf.csv", text)
    points, _ = CensusDemandAdapter(tmp_path / "demand.db", program="MARTS").parse(out.getvalue(), NOW)
    assert len(points) == 1 and points[0]["value"] == 0.4
