"""Controlled official-feed fixtures, never market quotes or published signals."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from io import BytesIO
from urllib.error import HTTPError

import pytest

NOW = datetime(2026, 11, 16, 20, tzinfo=UTC)
HTML = b'''<html><h3>Nominal Broad Dollar Index - Daily Index</h3>
<p>Release Date: Monday, November 16, 2026</p><table><tr><th>Date</th><th>Rate</th></tr>
<tr><th id="r1">12-NOV-26 </th><td>100.0</td></tr>
<tr><th id="r1">13-NOV-26 </th><td>102.0</td></tr>
<tr><th>11-NOV-26</th><td>ND</td></tr></table></html>'''


def sources():
    known = NOW.isoformat()
    return [{"source": name, "state": "READY", "retrieved_at_utc": known,
             "source_url": url, "observations": [{"series_id": series, "period": day,
             "value": value, "units": units, "known_at_utc": known} for day, value in zip(("2026-11-12", "2026-11-13"), values)]}
            for name, series, values, units, url in (
                ("FED_H10_BROAD_DOLLAR", "JRXWTFB_N", (100., 102.), "INDEX_JANUARY_2006_100", "https://www.federalreserve.gov/releases/h10/summary/jrxwtfb_nb.htm"),
                ("US_TREASURY_REAL_YIELDS", "TC_10YEAR", (2., 2.1), "PERCENT_PER_ANNUM", "https://home.treasury.gov/treasury-daily-interest-rate-xml-feed"))]


def test_fed_broad_dollar_keeps_official_identity_missing_values_and_lagged_units(tmp_path):
    from app.adapters.fed_dollar import FedBroadDollarAdapter
    calls = []
    def fetch(url):
        calls.append(url)
        return HTML
    adapter = FedBroadDollarAdapter(tmp_path / "fed.db", fetch=fetch)
    assert adapter.snapshot(now=NOW)["state"] == "UNAVAILABLE"
    assert calls == []
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert result["cadence"] == "DAILY_OBSERVATIONS_WEEKLY_PUBLICATION"
    assert [(x["period"], x["value"]) for x in result["observations"]] == [("2026-11-12", 100.), ("2026-11-13", 102.)]
    assert result["observations"][-1]["units"] == "INDEX_JANUARY_2006_100"
    assert result["observations"][-1]["published_release_date"] == "2026-11-16"
    assert result["observations"][-1]["release_time_utc"] is None
    assert result["observations"][-1]["known_at_utc"] == NOW.isoformat()
    adapter.refresh_if_due(now=NOW+timedelta(minutes=1))
    assert len(calls) == 1


def test_fed_html_transport_uses_its_real_content_contract(tmp_path, monkeypatch):
    from app.adapters import official_context
    from app.adapters.fed_dollar import FedBroadDollarAdapter
    def transport(request, **kwargs):
        if request.get_header("Accept") != "text/html":
            raise HTTPError(request.full_url, 406, "HTML required", {}, None)
        return BytesIO(HTML)
    monkeypatch.setattr(official_context, "urlopen", transport)
    result = FedBroadDollarAdapter(tmp_path / "html.db").refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert result["observations"][-1]["value"] == 102.


def test_new_fed_transport_contract_can_recover_an_old_406_cache(tmp_path):
    from app.adapters.fed_dollar import FedBroadDollarAdapter
    class OldContract(FedBroadDollarAdapter):
        parser_version = "official-reference-v1"
    def unacceptable(url):
        raise HTTPError(url, 406, "HTML required", {}, None)
    path = tmp_path / "upgrade.db"
    OldContract(path, fetch=unacceptable).refresh_if_due(now=NOW)
    result = FedBroadDollarAdapter(path, fetch=lambda url: HTML).refresh_if_due(now=NOW+timedelta(minutes=1))
    assert result["state"] == "READY"


def test_contract_upgrade_does_not_bypass_an_existing_provider_rate_limit(tmp_path):
    from app.adapters.fed_dollar import FedBroadDollarAdapter
    class OldContract(FedBroadDollarAdapter):
        parser_version = "official-reference-v1"
    def limited(url):
        raise HTTPError(url, 429, "Rate limited", {"Retry-After": "86400"}, None)
    path = tmp_path / "limited.db"
    OldContract(path, fetch=limited).refresh_if_due(now=NOW)
    result = FedBroadDollarAdapter(path, fetch=lambda url: HTML).refresh_if_due(now=NOW+timedelta(minutes=1))
    assert result["state"] == "UNAVAILABLE"
    assert result["observations"] == []


@pytest.mark.parametrize("payload", [
    HTML.replace(b"102.0", b"NaN"), HTML.replace(b"13-NOV-26", b"17-NOV-26"),
    HTML.replace(b"Broad Dollar", b"Other Dollar"), HTML.replace(b"102.0", b"0"),
    HTML.replace(b"13-NOV-26", b"12-NOV-26"), b"<html>gateway failure</html>",
])
def test_fed_bad_contract_never_creates_ready_context(tmp_path, payload):
    from app.adapters.fed_dollar import FedBroadDollarAdapter
    result = FedBroadDollarAdapter(tmp_path / "bad.db", fetch=lambda url: payload).refresh_if_due(now=NOW)
    assert result["state"] == "UNAVAILABLE"
    assert result["observations"] == []


def test_common_period_dollar_and_real_yield_math_is_context_not_a_signal():
    from app.analysis.reference_validation import reference_context
    result = reference_context(sources(), now=NOW)
    assert result["state"] == "REFERENCE_ONLY"
    assert result["comparison"]["dollar_change_percent"] == pytest.approx(2.)
    assert result["comparison"]["real_yield_change_basis_points"] == pytest.approx(10.)
    assert result["comparison"]["periods"] == ["2026-11-12", "2026-11-13"]
    assert result["channel_state"] == "BOTH_RISING"
    assert result["live_probability"] is None
    assert result["signal_authority"] is False
    assert "BROAD_USD_NOT_DXY" in result["reason_codes"]


def test_one_reference_outage_retains_both_independent_source_statuses():
    from app.analysis.reference_validation import reference_context
    refs = sources()
    refs[0].update(state="UNAVAILABLE", retrieved_at_utc=None, reason_codes=["REFERENCE_HTTP_406"])
    result = reference_context(refs, now=NOW)
    assert [s["state"] for s in result["sources"]] == ["UNAVAILABLE", "READY"]
    assert result["sources"][0]["reason_codes"] == ["REFERENCE_HTTP_406"]
    assert result["channel_state"] == "UNAVAILABLE"


@pytest.mark.parametrize("change", ["future", "naive", "duplicate", "units", "stale", "nonfinite", "no_common"])
def test_reference_review_withholds_unusable_or_misaligned_confirmation(change):
    from app.analysis.reference_validation import reference_context
    refs = deepcopy(sources())
    item = refs[0]["observations"][-1]
    if change == "future":
        item["known_at_utc"] = (NOW+timedelta(hours=1)).isoformat()
    elif change == "naive":
        item["known_at_utc"] = NOW.replace(tzinfo=None).isoformat()
    elif change == "duplicate":
        refs[0]["observations"].append(dict(item))
    elif change == "units":
        item["units"] = "PERCENT"
    elif change == "stale":
        refs[0]["state"] = "DELAYED"
    elif change == "nonfinite":
        item["value"] = float("nan")
    else:
        refs[0]["observations"] = [{**x, "period": "2026-11-10"} for x in refs[0]["observations"][:1]]
    result = reference_context(refs, now=NOW)
    assert result["state"] != "REFERENCE_ONLY"
    assert result["channel_state"] == "UNAVAILABLE"
    assert result["live_probability"] is None


def test_context_review_is_connected_to_official_envelope_and_frozen_replay(tmp_path):
    from app.adapters.official_context import OfficialContextAdapter
    from app.services.intelligence import replay_snapshot
    from app.services.research import ResearchCoordinator
    from test_research_service import FakeAdapter, FakeCalendar, fresh_multi_timeframe_candles
    context = OfficialContextAdapter(SimpleNamespace(snapshot=lambda: {"source": "BLS_PUBLIC_API_V1", "observations": []}),
        [SimpleNamespace(snapshot=lambda item=item: item) for item in sources()])
    envelope = context.snapshot()
    assert "context_validation" in envelope
    capture = {}
    result = ResearchCoordinator(FakeAdapter(fresh_multi_timeframe_candles()), FakeCalendar(), tmp_path / "coordinator.db",
        public_macro=context).snapshot("XAUUSD", capture=capture)
    assert result.published_macro["context_validation"]["signal_authority"] is False
    assert replay_snapshot(capture).model_dump(mode="json") == result.model_dump(mode="json")
