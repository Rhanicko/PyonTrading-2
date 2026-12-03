import json
from datetime import UTC, datetime, timedelta

import pytest

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)
SERIES = ("CUSR0000SA0", "CUSR0000SA0L1E", "CES0000000001", "LNS14000000")


def payload():
    return {
        "status": "REQUEST_SUCCEEDED",
        "Results": {
            "series": [
                {
                    "seriesID": code,
                    "data": [
                        {
                            "year": "2026",
                            "period": "M10",
                            "value": str(value),
                            "footnotes": [{}],
                        },
                        {
                            "year": "2026",
                            "period": "M09",
                            "value": str(value - 0.1),
                            "footnotes": [{"code": "P", "text": "Preliminary"}],
                        },
                    ],
                }
                for code, value in zip(SERIES, (325.1, 330.2, 159000, 4.2))
            ]
        },
    }


def test_bls_reviewed_series_keep_level_units_and_first_observed_time(tmp_path):
    from app.adapters.bls_context import BLSMacroAdapter

    calls = []
    adapter = BLSMacroAdapter(
        tmp_path / "bls.db",
        fetch=lambda url: calls.append(url) or json.dumps(payload()).encode(),
    )
    assert adapter.snapshot(now=NOW)["state"] == "UNAVAILABLE"
    assert not calls
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    latest = {
        r["series_id"]: r for r in result["observations"] if r["period"] == "2026-10-01"
    }
    assert latest["CUSR0000SA0"]["units"] == "INDEX_1982_84_100_SA"
    assert latest["CES0000000001"]["units"] == "THOUSANDS_OF_EMPLOYEES_SA"
    assert latest["LNS14000000"]["units"] == "PERCENT_SA"
    assert all(
        r["known_at_utc"] == NOW.isoformat() and r["release_time_utc"] is None
        for r in latest.values()
    )
    assert latest["CES0000000001"]["measurement"] == "LEVEL_NOT_MONTHLY_CHANGE"
    adapter.refresh_if_due(now=NOW + timedelta(hours=1))
    assert len(calls) == 1


@pytest.mark.parametrize(
    "fault",
    [
        "wrong_series",
        "duplicate_series",
        "missing_series",
        "nan",
        "boolean",
        "future",
        "duplicate_period",
        "rate_limit",
    ],
)
def test_bls_invalid_or_partial_contract_is_rejected(tmp_path, fault):
    from app.adapters.bls_context import BLSMacroAdapter

    data = payload()
    first = data["Results"]["series"][0]
    if fault == "wrong_series":
        first["seriesID"] = "CUUR0000SA0"
    elif fault == "duplicate_series":
        data["Results"]["series"][1] = first
    elif fault == "missing_series":
        data["Results"]["series"].pop()
    elif fault == "nan":
        first["data"][0]["value"] = "NaN"
    elif fault == "boolean":
        first["data"][0]["value"] = True
    elif fault == "future":
        first["data"][0]["period"] = "M12"
    elif fault == "duplicate_period":
        first["data"][1] = first["data"][0]
    else:
        data["status"] = "REQUEST_NOT_PROCESSED"
    with pytest.raises(ValueError):
        BLSMacroAdapter(tmp_path / "bls.db").parse(json.dumps(data).encode(), NOW)


def test_bls_missing_and_annual_average_values_are_not_zero_or_monthly_data(tmp_path):
    from app.adapters.bls_context import BLSMacroAdapter

    data = payload()
    data["Results"]["series"][0]["data"].extend(
        [
            {"year": "2025", "period": "M13", "value": "999"},
            {"year": "2025", "period": "M01", "value": "-"},
        ]
    )
    points, missing = BLSMacroAdapter(tmp_path / "bls.db").parse(
        json.dumps(data).encode(), NOW
    )
    assert missing
    assert len(points) == 8
    assert not any(r["value"] in {0, 999} for r in points)
