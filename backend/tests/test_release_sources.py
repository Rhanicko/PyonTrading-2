import json
from datetime import UTC, datetime
from urllib.error import HTTPError

import pytest

NOW = datetime(2026, 11, 20, 5, tzinfo=UTC)
CLAIMS = """TRANSMISSION OF MATERIALS IN THIS RELEASE IS EMBARGOED UNTIL
8:30 A.M. (Eastern) Thursday, November 19, 2026
UNEMPLOYMENT INSURANCE WEEKLY CLAIMS SEASONALLY ADJUSTED DATA
In the week ending November 14, the advance figure for seasonally adjusted initial claims was 203,000,
an increase of 1,000 from the previous week's revised level.
The previous week's level was revised up by 2,000 from 200,000 to 202,000.
The advance number for seasonally adjusted insured unemployment during the week ending November 7 was 1,763,000,
an increase of 70,000 from the previous week's revised level.
"""


def test_claims_parser_preserves_period_release_time_and_revised_previous():
    from app.adapters.release_sources import parse_claims_text
    rows = parse_claims_text(CLAIMS, NOW)
    initial = next(r for r in rows if r["series_id"] == "INITIAL_CLAIMS_SA")
    assert initial["value"] == 203000
    assert initial["period"] == "2026-11-14"
    assert initial["release_time_utc"] == "2026-11-19T13:30:00+00:00"
    assert initial["previous_revised_value"] == 202000
    assert initial["previous_original_value"] == 200000
    assert initial["units"] == "COUNT"
    assert next(r for r in rows if r["series_id"] == "CONTINUING_CLAIMS_SA")["period"] == "2026-11-07"
    with pytest.raises(ValueError):
        parse_claims_text(CLAIMS, datetime(2026, 11, 19, 12, tzinfo=UTC))
    with pytest.raises(ValueError):
        parse_claims_text(CLAIMS.replace("203,000", "NaN"), NOW)


def test_claims_transport_requests_pdf_not_json(monkeypatch):
    from io import BytesIO
    from app.adapters import official_context
    from app.adapters.release_sources import fetch_claims
    def open_pdf(request, timeout):
        assert "application/pdf" in request.get_header("Accept")
        assert timeout == 8
        return BytesIO(b"%PDF-fixture")
    monkeypatch.setattr(official_context, "urlopen", open_pdf)
    assert fetch_claims("https://www.dol.gov/ui/data.pdf") == b"%PDF-fixture"


def test_fred_key_is_never_cached_or_returned_and_missing_key_never_fetches(tmp_path):
    from app.adapters.release_sources import FredVintageAdapter
    def blocked(_url):
        raise AssertionError("No network when credentials are absent")
    assert FredVintageAdapter(tmp_path / "macro.db", api_key=None, fetch=blocked).refresh_if_due(now=NOW)["state"] == "NOT_CONFIGURED"
    def fetch(url):
        assert "api_key=test-secret" in url
        return json.dumps({"realtime_start": "2026-11-20", "realtime_end": "2026-11-20", "observations": [
            {"date": "2026-11-18", "value": "1.5", "realtime_start": "2026-11-20", "realtime_end": "2026-11-20"}]}).encode()
    adapter = FredVintageAdapter(tmp_path / "macro.db", api_key="test-secret", fetch=fetch)
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert result["observations"][0]["vintage_as_of"] == "2026-11-20"
    assert "test-secret" not in json.dumps(result)
    assert result["observations"][0]["known_at_utc"] == NOW.isoformat()
    assert adapter.snapshot(now=NOW)["source_url"].find("api_key") == -1


def test_fred_failure_backs_off_and_does_not_expose_key_in_error(tmp_path):
    from app.adapters.release_sources import FredVintageAdapter
    calls = []
    def fetch(url):
        calls.append(url)
        raise HTTPError(url, 429, "rate limit", {"Retry-After": "86400"}, None)
    adapter = FredVintageAdapter(tmp_path / "retry.db", api_key="secret", fetch=fetch)
    result = adapter.refresh_if_due(now=NOW)
    assert "RATE_LIMITED" in result["reason_codes"]
    assert "secret" not in json.dumps(result)
    adapter.refresh_if_due(now=NOW)
    assert len(calls) == 1


def test_bea_release_notices_are_not_fabricated_actual_values(tmp_path):
    from app.adapters.release_sources import BEAReleaseAdapter
    xml = b'''<rss><channel><title>U.S. Bureau of Economic Analysis</title><item>
      <title>Personal Income and Outlays</title><link>https://www.bea.gov/news/2026/personal-income-and-outlays</link>
      <pubDate>Thu, 19 Nov 2026 08:30:00 EST</pubDate></item></channel></rss>'''
    adapter = BEAReleaseAdapter(tmp_path / "bea.db", fetch=lambda _url: xml)
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert result["observations"][0]["units"] == "RELEASE_NOTICE_NOT_ECONOMIC_ACTUAL"
    assert result["observations"][0]["release_time_utc"] == "2026-11-19T13:30:00+00:00"
    with pytest.raises(ValueError):
        adapter.parse(xml.replace(b"www.bea.gov/news", b"untrusted.example/news"), NOW)


def test_bea_transport_negotiates_rss_content(monkeypatch):
    from io import BytesIO
    from app.adapters import official_context
    from app.adapters.release_sources import fetch_bea_notice
    def open_rss(request, timeout):
        assert "text/xml" in request.get_header("Accept")
        return BytesIO(b"<rss />")
    monkeypatch.setattr(official_context, "urlopen", open_rss)
    assert fetch_bea_notice("https://apps.bea.gov/rss/rss.xml") == b"<rss />"


def test_bea_official_archives_and_scheme_less_official_links_are_normalized(tmp_path):
    from app.adapters.release_sources import BEAReleaseAdapter
    xml = b'''<rss><channel><title>U.S. Bureau of Economic Analysis</title><item>
      <title>GDP</title><link>www.bea.gov/news/2026/gdp</link>
      <pubDate>Thu, 19 Nov 2026 08:30:00 EST</pubDate></item><item>
      <title>Archive</title><link>https://apps.bea.gov/newsreleases/archive.htm</link>
      <pubDate>Thu, 19 Nov 2026 08:30:00 EST</pubDate></item></channel></rss>'''
    rows, _ = BEAReleaseAdapter(tmp_path / "bea.db").parse(xml, NOW)
    assert rows[0]["release_url"] == "https://www.bea.gov/news/2026/gdp"
    assert rows[1]["release_url"].startswith("https://apps.bea.gov/")
