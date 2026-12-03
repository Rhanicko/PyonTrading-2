from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError
import pytest

from app.adapters.cleveland_nowcast import ClevelandFedInflationNowcastAdapter


PAGE = b"""
<html><body>
<table>
<caption>Inflation, month-over-month percent change</caption>
<thead><tr><th>Month</th><th>CPI</th><th>Core CPI</th><th>PCE</th><th>Core PCE</th><th>Updated</th></tr></thead>
<tbody><tr><td>November 2026</td><td>0.2</td><td>0.1</td><td>0.3</td><td>0.2</td><td>11/25</td></tr></tbody>
<tfoot><tr><td colspan="6">Note: If the cell is blank, it implies that the actual data corresponding to the month for that inflation measure have already been released.</td></tr></tfoot>
</table>
<table>
<caption>Inflation, year-over-year percent change</caption>
<thead><tr><th>Month</th><th>CPI</th><th>Core CPI</th><th>PCE</th><th>Core PCE</th><th>Updated</th></tr></thead>
<tbody><tr><td>November 2026</td><td>3.2</td><td>2.8</td><td>3.1</td><td>2.7</td><td>11/25</td></tr></tbody>
</table>
<table>
<caption>Quarterly annualized percent change</caption>
<thead><tr><th>Quarter</th><th>CPI</th><th>Core CPI</th><th>PCE</th><th>Core PCE</th><th>Updated</th></tr></thead>
<tbody><tr><td>2026:Q4</td><td>4.0</td><td>3.0</td><td>3.8</td><td>3.2</td><td>11/25</td></tr></tbody>
</table>
</body></html>
"""


def test_parser_returns_current_period_values_as_model_forecasts_not_actuals():
    adapter = ClevelandFedInflationNowcastAdapter.__new__(ClevelandFedInflationNowcastAdapter)
    rows, missing = adapter.parse(PAGE, datetime(2026, 11, 27, 16, tzinfo=UTC))

    assert not missing
    assert len(rows) == 12
    core_cpi = next(row for row in rows if row["series_id"] == "CORE_CPI_MOM")
    assert core_cpi["period"] == "2026-11-01"
    assert core_cpi["value"] == 0.1
    assert core_cpi["units"] == "PERCENT_MOM_SA_NONANNUALIZED"
    assert core_cpi["data_class"] == "CURRENT_PERIOD_MODEL_NOWCAST_NOT_OFFICIAL_ACTUAL"


def test_parser_does_not_fill_blank_measures_or_import_previous_periods():
    html = PAGE.replace(b"<td>0.3</td>", b"<td></td>", 1).replace(
        b"</tbody>", b"<tr><td>October 2026</td><td>0.1</td><td>0.1</td><td>0.2</td><td>0.1</td><td>10/25</td></tr></tbody>", 1
    )
    adapter = ClevelandFedInflationNowcastAdapter.__new__(ClevelandFedInflationNowcastAdapter)
    rows, missing = adapter.parse(html, datetime(2026, 11, 27, 16, tzinfo=UTC))

    assert missing
    assert len(rows) == 11
    assert {row["period"] for row in rows} == {"2026-11-01", "2026-10-01"}
    assert not any(row["series_id"] == "PCE_MOM" for row in rows)


def test_parser_uses_new_york_date_for_current_target_period():
    adapter = ClevelandFedInflationNowcastAdapter.__new__(ClevelandFedInflationNowcastAdapter)
    october_page = PAGE.replace(b"November 2026", b"October 2026")
    rows, _ = adapter.parse(october_page, datetime(2026, 11, 1, 1, tzinfo=UTC))

    assert {row["period"] for row in rows if row["units"].startswith("PERCENT_MOM")} == {"2026-10-01"}


def test_parser_rejects_unrecognized_or_duplicate_table_contracts():
    adapter = ClevelandFedInflationNowcastAdapter.__new__(ClevelandFedInflationNowcastAdapter)

    with pytest.raises(ValueError, match="CLEVELAND_NOWCAST_TABLE_NOT_FOUND"):
        adapter.parse(b"<html><table><tr><td>Changed layout</td></tr></table></html>", datetime(2026, 11, 27, tzinfo=UTC))
    with pytest.raises(ValueError, match="CLEVELAND_NOWCAST_DUPLICATE_TABLE"):
        adapter.parse(PAGE + PAGE, datetime(2026, 11, 27, tzinfo=UTC))


def test_refresh_archives_observed_forecast_changes_without_claiming_release_time(tmp_path):
    now = datetime(2026, 11, 27, 16, tzinfo=UTC)
    calls = []
    adapter = ClevelandFedInflationNowcastAdapter(
        tmp_path / "nowcast.db", fetch=lambda url: calls.append(url) or PAGE
    )

    first = adapter.refresh_if_due(now=now)
    assert first["state"] == "READY"
    assert first["source"] == "CLEVELAND_FED_INFLATION_NOWCAST"
    assert first["terms_url"] == "https://www.clevelandfed.org/privacy"
    assert len(first["observations"]) == 12
    initial = next(row for row in first["observations"] if row["series_id"] == "PCE_MOM")
    assert initial["known_at_utc"] == now.isoformat()
    assert initial["release_time_utc"] is None
    assert initial["data_class"] == "CURRENT_PERIOD_MODEL_NOWCAST_NOT_OFFICIAL_ACTUAL"

    adapter.fetch = lambda url: calls.append(url) or PAGE.replace(b"<td>0.3</td>", b"<td>0.4</td>", 1)
    later = adapter.refresh_if_due(now=now + timedelta(hours=19))
    updated = next(row for row in later["observations"] if row["series_id"] == "PCE_MOM")
    assert later["state"] == "READY"
    assert updated["value"] == 0.4
    assert updated["known_at_utc"] == (now + timedelta(hours=19)).isoformat()
    assert updated["distinct_values_observed"] == 2
    assert updated["earlier_observed_values"] == [{"value": 0.3, "first_observed_at_utc": now.isoformat()}]
    assert calls == ["https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting"] * 2


def test_nowcast_ledger_reports_actual_consumer_not_an_unimplemented_analyst():
    from app.analysis.source_evidence import source_evidence_ledger

    now = datetime(2026, 11, 27, 16, tzinfo=UTC)
    source = {
        "source": "CLEVELAND_FED_INFLATION_NOWCAST",
        "state": "READY",
        "source_url": "https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting",
        "retrieved_at_utc": now.isoformat(),
        "observations": [{"series_id": "CORE_CPI_MOM", "known_at_utc": now.isoformat()}],
    }

    item = source_evidence_ledger({"reference_sources": [source]}, now=now)["items"][0]

    assert item["data_class"] == "MODEL_NOWCAST_NOT_CONSENSUS_OR_ACTUAL"
    assert item["consumer_ids"] == ["source_coverage"]
    assert item["policy_effect"] == "NONE_ADVISORY_ONLY"
    assert item["signal_authority"] is False


def test_provider_timeout_keeps_the_source_unavailable_without_inventing_values(tmp_path):
    def timeout(_url):
        raise TimeoutError("upstream timed out")

    adapter = ClevelandFedInflationNowcastAdapter(tmp_path / "timeout.db", fetch=timeout)
    result = adapter.refresh_if_due(now=datetime(2026, 11, 27, 16, tzinfo=UTC))

    assert result["state"] == "UNAVAILABLE"
    assert result["observations"] == []
    assert "REFERENCE_REFRESH_FAILED" in result["reason_codes"]
    assert "TimeoutError" in result["reason_codes"]


def test_transient_failure_retries_without_waiting_for_full_success_cache_ttl(tmp_path):
    now = datetime(2026, 11, 27, 16, tzinfo=UTC)
    calls = []

    def flaky(_url):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError("upstream timed out")
        return PAGE

    adapter = ClevelandFedInflationNowcastAdapter(tmp_path / "retry.db", fetch=flaky)
    assert adapter.refresh_if_due(now=now)["state"] == "UNAVAILABLE"
    assert adapter.refresh_if_due(now=now + timedelta(minutes=6))["state"] == "READY"
    assert len(calls) == 2


def test_rate_limit_cooldown_is_not_shortened_by_transient_failure_retry(tmp_path):
    now = datetime(2026, 11, 27, 16, tzinfo=UTC)
    calls = []

    def rate_limited(url):
        calls.append(1)
        if len(calls) == 1:
            raise HTTPError(url, 429, "rate limited", {"Retry-After": "86400"}, None)
        return PAGE

    adapter = ClevelandFedInflationNowcastAdapter(tmp_path / "rate-limit.db", fetch=rate_limited)
    assert "RATE_LIMITED" in adapter.refresh_if_due(now=now)["reason_codes"]
    assert adapter.refresh_if_due(now=now + timedelta(hours=19))["state"] == "UNAVAILABLE"
    assert len(calls) == 1
    assert adapter.refresh_if_due(now=now + timedelta(hours=25))["state"] == "READY"


@pytest.mark.parametrize("observed_at, checked_at", [
    (datetime(2026, 11, 30, 22, tzinfo=UTC), datetime(2026, 12, 1, 6, tzinfo=UTC)),
    (datetime(2026, 12, 31, 22, tzinfo=UTC), datetime(2027, 1, 1, 6, tzinfo=UTC)),
])
def test_cached_previous_period_is_delayed_at_new_york_period_rollover(tmp_path, observed_at, checked_at):
    page = PAGE
    if observed_at.month == 12:
        page = page.replace(b"November 2026", b"December 2026")
    adapter = ClevelandFedInflationNowcastAdapter(tmp_path / "rollover.db", fetch=lambda _url: page)
    assert adapter.refresh_if_due(now=observed_at)["state"] == "READY"

    result = adapter.snapshot(now=checked_at)

    assert result["state"] == "DELAYED"
    assert "NOWCAST_TARGET_PERIOD_OUTDATED" in result["reason_codes"]
    assert result["observations"]
