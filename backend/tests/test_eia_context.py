from datetime import UTC, datetime, timedelta

import pytest

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)


def page(
    *,
    title="Weekly U.S. Ending Stocks excluding SPR of Crude Oil (Thousand Barrels)",
    latest="417,797",
    release="11/18/2026",
    date="11/13",
):
    return f"""<html><head><title>{title}</title></head><body><table class="FloatTitle">
    <tr><th>Year-Month</th><th>Week 1</th><th>Week 2</th><th>Week 3</th><th>Week 4</th><th>Week 5</th></tr>
    <tr><td>2026-Nov</td><td>11/06</td><td>414,417</td><td>{date}</td><td>{latest}</td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
    </table><p>Release Date: {release}</p><p>Next Release Date: 11/25/2026</p></body></html>""".encode()


def test_eia_stock_level_and_derived_weekly_change_are_not_original_release_actuals(
    tmp_path,
):
    from app.adapters.eia_context import EIAStocksAdapter

    calls = []
    reader = EIAStocksAdapter(
        tmp_path / "eia.db", fetch=lambda url: calls.append(url) or page()
    )
    assert reader.snapshot(now=NOW)["state"] == "UNAVAILABLE" and not calls
    result = reader.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    latest = {
        row["series_id"]: row
        for row in result["observations"]
        if row["period"] == "2026-11-13"
    }
    assert latest["WCESTUS1"]["value"] == 417797
    assert latest["WCESTUS1"]["units"] == "THOUSAND_BARRELS"
    assert latest["WCESTUS1_CHANGE_WOW"]["value"] == 3380
    assert latest["WCESTUS1_CHANGE_WOW"]["data_class"] == "DERIVED_REFERENCE"
    assert latest["WCESTUS1"]["release_time_utc"] is None
    assert latest["WCESTUS1"]["publication_date"] == "2026-11-18"
    assert latest["WCESTUS1"]["known_at_utc"] == NOW.isoformat()
    reader.refresh_if_due(now=NOW + timedelta(hours=1))
    assert len(calls) == 1


@pytest.mark.parametrize(
    "changes",
    [
        {
            "title": "Monthly U.S. Ending Stocks excluding SPR of Crude Oil (Thousand Barrels)"
        },
        {
            "title": "Weekly U.S. Ending Stocks including SPR of Crude Oil (Thousand Barrels)"
        },
        {"latest": "NaN"},
        {"latest": "-100"},
        {"release": "11/23/2026"},
        {"date": "11/20"},
    ],
)
def test_wrong_series_units_or_impossible_dates_do_not_supply_context(
    tmp_path, changes
):
    from app.adapters.eia_context import EIAStocksAdapter

    assert (
        EIAStocksAdapter(
            tmp_path / "eia.db", fetch=lambda _: page(**changes)
        ).refresh_if_due(now=NOW)["state"]
        == "UNAVAILABLE"
    )


def test_missing_week_does_not_become_zero_or_a_multiweek_weekly_change(tmp_path):
    from app.adapters.eia_context import EIAStocksAdapter

    rows, missing = EIAStocksAdapter(tmp_path / "eia.db").parse(page(latest="W"), NOW)
    assert missing
    assert [row["value"] for row in rows] == [414417]
    assert not any(row["series_id"] == "WCESTUS1_CHANGE_WOW" for row in rows)


def test_real_table_secondary_date_headers_and_blank_separator_rows_are_not_values(
    tmp_path,
):
    from app.adapters.eia_context import EIAStocksAdapter

    secondary = (
        "<tr>"
        + "<th>End Date</th><th>Value</th>" * 5
        + "</tr><tr><td colspan='11'>&nbsp;</td></tr>"
    )
    raw = page().replace(b"<tr><td>2026-Nov", secondary.encode() + b"<tr><td>2026-Nov")
    rows, _ = EIAStocksAdapter(tmp_path / "eia.db").parse(raw, NOW)
    assert rows[-1]["value"] == 3380


@pytest.mark.parametrize("failure", ["rate_limit", "too_large", "redirect"])
def test_eia_streaming_transport_preserves_cooldown_and_rejects_excess_or_redirects(
    monkeypatch, failure
):
    from contextlib import contextmanager
    from urllib.error import HTTPError
    import httpx
    from app.adapters import eia_context

    monkeypatch.setattr(
        eia_context,
        "build_opener",
        lambda *args: pytest.fail("Unbounded legacy transport used"),
        raising=False,
    )

    @contextmanager
    def stream(method, url, **kwargs):
        assert (
            method == "GET"
            and url == eia_context.URL
            and kwargs["follow_redirects"] is False
        )
        response = httpx.Response(
            429 if failure == "rate_limit" else 302 if failure == "redirect" else 200,
            headers={
                "Content-Type": "text/html",
                "Retry-After": "7200",
                "Location": "https://attacker.invalid/",
            },
            content=b"x" * 1_000_001 if failure == "too_large" else b"unavailable",
            request=httpx.Request("GET", url),
        )
        yield response

    monkeypatch.setattr(httpx, "stream", stream)
    with pytest.raises(ValueError if failure == "too_large" else HTTPError) as error:
        eia_context.fetch_stocks(eia_context.URL)
    if failure == "rate_limit":
        assert error.value.headers.get("Retry-After") == "7200"


def test_eia_transient_failure_retries_after_five_minutes_not_six_hours(tmp_path):
    from app.adapters.eia_context import EIAStocksAdapter

    def unavailable(_):
        raise TimeoutError("Temporary EIA failure")

    path = tmp_path / "recovery.db"
    failed = EIAStocksAdapter(path, fetch=unavailable).refresh_if_due(now=NOW)
    assert datetime.fromisoformat(failed["next_attempt_utc"]) == NOW + timedelta(
        minutes=5
    )
    recovered = EIAStocksAdapter(path, fetch=lambda _: page()).refresh_if_due(
        now=NOW + timedelta(minutes=6)
    )
    assert recovered["state"] == "READY"


def test_short_transient_retry_does_not_bypass_an_eia_provider_rate_limit(tmp_path):
    from urllib.error import HTTPError
    from app.adapters.eia_context import EIAStocksAdapter

    def limited(_):
        raise HTTPError(
            "https://www.eia.gov/", 429, "limit", {"Retry-After": "7200"}, None
        )

    path = tmp_path / "limited.db"
    EIAStocksAdapter(path, fetch=limited).refresh_if_due(now=NOW)
    restored = EIAStocksAdapter(
        path, fetch=lambda _: pytest.fail("Explicit rate limit must survive restart")
    )
    assert (
        restored.refresh_if_due(now=NOW + timedelta(minutes=6))["state"]
        == "UNAVAILABLE"
    )


def test_old_non_rate_limited_failure_cache_can_recover_after_retry_policy_upgrade(
    tmp_path,
):
    from app.adapters.eia_context import EIAStocksAdapter

    def failed(_):
        raise TimeoutError("Old transient failure")

    path = tmp_path / "old-retry.db"
    old = EIAStocksAdapter(path, fetch=failed)
    old.failure_ttl = None
    assert datetime.fromisoformat(
        old.refresh_if_due(now=NOW)["next_attempt_utc"]
    ) == NOW + timedelta(hours=6)
    assert (
        EIAStocksAdapter(path, fetch=lambda _: page()).refresh_if_due(
            now=NOW + timedelta(minutes=6)
        )["state"]
        == "READY"
    )
