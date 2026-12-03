from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError


def payload(value="300.0"):
    return {"status": "REQUEST_SUCCEEDED", "Results": {"series": [{"seriesID": "CUUR0000SA0", "data": [{"year": "2026", "period": "M09", "value": value, "footnotes": []}]}]}}


def test_macro_fetch_is_cached_persisted_and_not_a_release_time_feed(tmp_path):
    from app.adapters.public_macro import PublicMacroAdapter
    calls = []
    now = datetime(2026, 11, 16, tzinfo=UTC)
    def fetch():
        calls.append(1)
        return payload()
    adapter = PublicMacroAdapter(tmp_path / "macro.db", fetch=fetch)
    first = adapter.refresh_if_due(now=now)
    assert first["state"] == "READY"
    assert first["kind"] == "PUBLISHED_MACRO_NOT_TICK"
    assert first["observations"][0]["value"] == 300
    assert first["observations"][0]["release_time_utc"] is None
    adapter.refresh_if_due(now=now + timedelta(minutes=1))
    restored = PublicMacroAdapter(tmp_path / "macro.db", fetch=fetch)
    restored.refresh_if_due(now=now + timedelta(minutes=2))
    assert len(calls) == 1
    assert restored.snapshot(now=now + timedelta(hours=7))["state"] == "DELAYED"


def test_invalid_and_rate_limited_macro_is_explicit_without_fabricated_values(tmp_path):
    from app.adapters.public_macro import PublicMacroAdapter
    now = datetime(2026, 11, 16, tzinfo=UTC)
    malformed = PublicMacroAdapter(tmp_path / "bad.db", fetch=lambda: payload("NaN"))
    assert malformed.refresh_if_due(now=now)["state"] == "UNAVAILABLE"
    assert malformed.snapshot(now=now)["observations"] == []
    calls = []
    def fetch():
        calls.append(1)
        raise HTTPError("https://api.bls.gov/", 429, "limited", {"Retry-After": "86400"}, None)
    limited = PublicMacroAdapter(tmp_path / "limited.db", fetch=fetch)
    result = limited.refresh_if_due(now=now)
    assert "RATE_LIMITED" in result["reason_codes"]
    limited.refresh_if_due(now=now + timedelta(hours=7))
    assert len(calls) == 1


def test_revisions_preserve_first_observed_vintage(tmp_path):
    import sqlite3
    from app.adapters.public_macro import PublicMacroAdapter
    now = datetime(2026, 11, 16, tzinfo=UTC)
    values = iter([payload("300"), payload("301")])
    path = tmp_path / "vintages.db"
    adapter = PublicMacroAdapter(path, fetch=lambda: next(values))
    adapter.refresh_if_due(now=now)
    adapter.refresh_if_due(now=now + timedelta(hours=7))
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT value FROM intelligence_macro_vintages ORDER BY first_observed_at_utc").fetchall() == [(300.0,), (301.0,)]


def test_missing_value_marker_does_not_discard_other_published_months(tmp_path):
    from app.adapters.public_macro import PublicMacroAdapter
    data = payload()
    data["Results"]["series"][0]["data"].append({"year": "2026", "period": "M10", "value": "-", "footnotes": []})
    result = PublicMacroAdapter(tmp_path / "missing-period.db", fetch=lambda: data).refresh_if_due(now=datetime(2026, 11, 16, tzinfo=UTC))
    assert result["state"] == "READY"
    assert len(result["observations"]) == 1
    assert result["missing_periods"] == ["2026-M10"]
    assert "MISSING_PERIODS_NOT_FILLED" in result["reason_codes"]
