import json
from datetime import UTC, datetime, timedelta

import pytest

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)


def rates(rate="SOFR", value=3.91, **changes):
    return json.dumps({"refRates": [{"effectiveDate": "2026-11-19", "type": rate, "percentRate": value,
        "percentPercentile1": 3.85, "percentPercentile25": 3.88, "percentPercentile75": 3.95,
        "percentPercentile99": 3.98, "volumeInBillions": 3161, "revisionIndicator": "", **changes},
        {"effectiveDate": "2026-11-18", "type": rate, "percentRate": 3.90 if rate == "SOFR" else 3.88,
         "revisionIndicator": ""}]}).encode()


@pytest.mark.parametrize("changes", [
    {"type": "DXY"}, {"effectiveDate": "2026-11-23"}, {"effectiveDate": "20261119"},
    {"percentRate": "NaN"}, {"percentRate": True}, {"revisionIndicator": "unreviewed"},
])
def test_nyfed_rejects_wrong_series_dates_and_invalid_numeric_payloads(tmp_path, changes):
    from app.adapters.nyfed_rates import NYFedRateAdapter
    with pytest.raises(ValueError):
        NYFedRateAdapter(tmp_path / "rates.db", rate="SOFR").parse(rates(**changes), NOW)


def test_rate_units_and_revisions_keep_first_observed_time(tmp_path):
    from app.adapters.nyfed_rates import NYFedRateAdapter
    path = tmp_path / "rates.db"
    first = NYFedRateAdapter(path, rate="SOFR", fetch=lambda _: rates()).refresh_if_due(now=NOW)
    assert first["state"] == "READY"
    latest = next(row for row in first["observations"] if row["period"] == "2026-11-19")
    assert latest["value"] == 3.91
    assert latest["units"] == "PERCENT_PER_ANNUM"
    assert latest["release_time_utc"] is None
    assert latest["known_at_utc"] == NOW.isoformat()
    revised = NYFedRateAdapter(path, rate="SOFR", fetch=lambda _: rates(value=3.93, revisionIndicator="Y")).refresh_if_due(now=NOW+timedelta(hours=2))
    latest = next(row for row in revised["observations"] if row["period"] == "2026-11-19")
    assert latest["revision_indicated"] is True
    assert latest["distinct_values_observed"] == 2
    assert latest["earlier_observed_values"] == [{"value": 3.91, "first_observed_at_utc": NOW.isoformat()}]


def test_matched_funding_spread_and_changes_use_basis_points_not_percent(tmp_path):
    from app.adapters.nyfed_rates import NYFedRateAdapter, funding_context
    sources = [NYFedRateAdapter(tmp_path / "rates.db", rate=rate, fetch=lambda _, r=rate: rates(r, 3.91 if r == "SOFR" else 3.88)).refresh_if_due(now=NOW) for rate in ("SOFR", "EFFR")]
    result = funding_context(sources, now=NOW)
    assert result["state"] == "REFERENCE_ONLY"
    assert result["effective_date"] == "2026-11-19"
    assert result["spread_basis_points"] == 3
    assert result["sofr_change_basis_points"] == 1
    assert result["effr_change_basis_points"] == 0
    assert result["signal_authority"] is False
    assert "not responsible for publication" in result["reference_rate_disclaimer"]


def test_corrupt_finite_rate_cannot_overflow_the_derived_spread(tmp_path):
    from app.adapters.nyfed_rates import NYFedRateAdapter, funding_context
    sources = [NYFedRateAdapter(tmp_path / "rates.db", rate=rate, fetch=lambda _, r=rate: rates(r)).refresh_if_due(now=NOW) for rate in ("SOFR", "EFFR")]
    sources[0]["observations"][0]["value"] = 1e308
    result = funding_context(sources, now=NOW)
    assert result["state"] == "UNAVAILABLE"
    assert result["spread_basis_points"] is None


def test_mixed_dates_and_delayed_sources_produce_no_spread(tmp_path):
    from app.adapters.nyfed_rates import NYFedRateAdapter, funding_context
    sofr = NYFedRateAdapter(tmp_path / "rates.db", rate="SOFR", fetch=lambda _: rates()).refresh_if_due(now=NOW)
    effr = {**sofr, "source": "NYFED_EFFR", "observations": [{**row, "series_id": "EFFR", "period": "2026-11-17"} for row in sofr["observations"][:1]]}
    assert funding_context([sofr, effr], now=NOW)["spread_basis_points"] is None
    effr["state"] = "DELAYED"
    assert funding_context([sofr, effr], now=NOW)["state"] == "DELAYED"


def test_funding_context_is_part_of_the_single_research_snapshot(tmp_path):
    from types import SimpleNamespace
    from app.adapters.nyfed_rates import NYFedRateAdapter
    from app.adapters.official_context import OfficialContextAdapter
    as_of = datetime.now(UTC)
    current_date = as_of.date()
    latest_date = current_date.isoformat().encode()
    prior_date = (current_date - timedelta(days=1)).isoformat().encode()
    readers = [
        NYFedRateAdapter(
            tmp_path / "rates.db",
            rate=rate,
            fetch=lambda _, r=rate: rates(
                r, 3.91 if r == "SOFR" else 3.88
            ).replace(b"2026-11-19", latest_date).replace(b"2026-11-18", prior_date),
        )
        for rate in ("SOFR", "EFFR")
    ]
    for reader in readers:
        reader.refresh_if_due(now=as_of)
    result = OfficialContextAdapter(SimpleNamespace(snapshot=lambda: {"observations": []}), readers).snapshot()
    assert result["funding_context"]["spread_basis_points"] == 3
    assert result["observations"] == []
