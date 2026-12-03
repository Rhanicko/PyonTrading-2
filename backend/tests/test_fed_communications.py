"""Offline fixtures: official documents are advisory, not economic actuals."""
from datetime import UTC, datetime, timedelta
from urllib.error import HTTPError

import pytest
from pydantic import ValidationError

NOW = datetime(2026, 11, 22, 1, tzinfo=UTC)
LINK = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm"


def feed(*, title="Federal Reserve issues FOMC statement", link=LINK, description="Policy statement.", date="Wed, 18 Nov 2026 19:00:00 GMT", channel="FRB: Press Release - Monetary Policy"):
    return (f'\ufeff<rss version="2.0"><channel><title>{channel}</title><item>'
            f'<title>{title}</title><link>{link}</link><description>{description}</description>'
            f'<pubDate>{date}</pubDate></item></channel></rss>').encode()


def test_document_contract_cannot_carry_numeric_actual_or_naive_time(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.schemas.evidence import OfficialDocument
    row = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary").parse(feed(), NOW)[0]
    assert row.data_class == "OFFICIAL_DOCUMENT"
    assert row.document_type == "POLICY_STATEMENT"
    assert row.signal_authority is False
    with pytest.raises(ValidationError):
        OfficialDocument.model_validate({**row.model_dump(), "actual": 1})
    with pytest.raises(ValidationError):
        OfficialDocument.model_validate({**row.model_dump(), "retrieved_at_utc": NOW.replace(tzinfo=None)})


@pytest.mark.parametrize("payload", [
    feed(link="https://evil.example/newsevents/pressreleases/a.htm"),
    feed(link="https://www.federalreserve.gov@evil.example/a.htm"),
    feed(link="http://www.federalreserve.gov/newsevents/pressreleases/a.htm"),
    feed(link="https://www.federalreserve.gov:8443/newsevents/pressreleases/a.htm"),
    feed(link="https://www.federalreserve.gov/newsevents/pressreleases/../a.htm"),
    feed(date="Mon, 23 Nov 2026 19:00:00 GMT"),
    feed(date="Wed, 18 Nov 2026 19:00:00"),
    feed(channel="Not the Federal Reserve"),
    b'<!DOCTYPE rss [<!ENTITY x "unsafe">]><rss><channel /></rss>',
    b'<rss><channel><item>broken',
])
def test_untrusted_malformed_and_future_documents_are_rejected(tmp_path, payload):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    with pytest.raises(ValueError):
        FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary").parse(payload, NOW)


def test_rss_is_deduplicated_and_markup_is_plain_text(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    raw = feed(description="&lt;p&gt;Policy &amp;amp; outlook&lt;/p&gt;")
    item = raw[raw.index(b"<item>"):raw.index(b"</item>") + 7]
    raw = raw.replace(b"</channel>", item + b"</channel>")
    rows = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary").parse(raw, NOW)
    assert len(rows) == 1
    assert rows[0].summary == "Policy & outlook"


def test_cached_reads_never_fetch_and_restart_keeps_retry_and_first_observed(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    path = tmp_path / "docs.db"
    calls = []
    def fetch(url):
        calls.append(url)
        return feed()
    adapter = FedCommunicationsAdapter(path, feed="monetary", fetch=fetch)
    assert adapter.snapshot(now=NOW)["state"] == "UNAVAILABLE"
    assert calls == []
    result = adapter.refresh_if_due(now=NOW)
    assert result["state"] == "READY"
    assert datetime.fromisoformat(result["documents"][0]["first_observed_at_utc"]) == NOW
    restarted = FedCommunicationsAdapter(path, feed="monetary", fetch=fetch)
    restarted.refresh_if_due(now=NOW + timedelta(minutes=1))
    assert len(calls) == 1
    result = restarted.refresh_if_due(now=NOW + timedelta(minutes=16))
    assert datetime.fromisoformat(result["documents"][0]["first_observed_at_utc"]) == NOW
    assert len(calls) == 2


def test_failure_retains_last_good_but_labels_delayed_and_honors_retry_after(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    path = tmp_path / "docs.db"
    FedCommunicationsAdapter(path, feed="monetary", fetch=lambda _: feed()).refresh_if_due(now=NOW)
    calls = []
    def fail(url):
        calls.append(url)
        raise HTTPError(url, 429, "throttled", {"Retry-After": "3600"}, None)
    result = FedCommunicationsAdapter(path, feed="monetary", fetch=fail).refresh_if_due(now=NOW + timedelta(minutes=16))
    assert result["state"] == "DELAYED"
    assert len(result["documents"]) == 1
    assert datetime.fromisoformat(result["retrieved_at_utc"]) == NOW
    assert "RATE_LIMITED" in result["reason_codes"]
    restarted = FedCommunicationsAdapter(path, feed="monetary", fetch=fail)
    restarted.refresh_if_due(now=NOW + timedelta(minutes=17))
    assert len(calls) == 1


def test_corrections_are_append_only_and_reverting_does_not_lose_versions(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.storage.official_documents import read_document_versions
    path = tmp_path / "docs.db"
    first = FedCommunicationsAdapter(path, feed="monetary", fetch=lambda _: feed()).refresh_if_due(now=NOW)
    revised = FedCommunicationsAdapter(path, feed="monetary", fetch=lambda _: feed(description="Corrected notice.")).refresh_if_due(now=NOW + timedelta(minutes=16))
    assert revised["documents"][0]["version_hash"] != first["documents"][0]["version_hash"]
    assert datetime.fromisoformat(revised["documents"][0]["first_observed_at_utc"]) == NOW + timedelta(minutes=16)
    FedCommunicationsAdapter(path, feed="monetary", fetch=lambda _: feed()).refresh_if_due(now=NOW + timedelta(minutes=32))
    versions = read_document_versions(path, first["source"], first["documents"][0]["document_id"])
    assert len(versions) == 2
    assert {row["summary"] for row in versions} == {"Policy statement.", "Corrected notice."}


def test_speech_source_and_policy_types_remain_separate(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    adapter = FedCommunicationsAdapter(tmp_path / "docs.db", feed="speeches")
    row = adapter.parse(feed(title="Governor speaks on inflation", link="https://www.federalreserve.gov/newsevents/speech/example.htm", channel="FRB: Speeches"), NOW)[0]
    assert row.document_type == "SPEECH"
    assert row.signal_authority is False
    assert adapter.source == "FED_SPEECHES_RSS"


def test_as_of_snapshot_excludes_not_yet_observed_documents(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    adapter = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary", fetch=lambda _: feed())
    adapter.refresh_if_due(now=NOW)
    assert adapter.snapshot(now=NOW - timedelta(seconds=1))["documents"] == []


def test_transport_is_bounded_and_never_follows_item_or_redirect_urls(monkeypatch):
    from io import BytesIO
    from app.adapters import fed_communications as module
    calls = []
    class Opener:
        def open(self, request, timeout):
            calls.append(request.full_url)
            assert timeout == 8
            assert request.get_header("User-agent") == "PyonTrading2/research"
            return BytesIO(b"x" * (module.MAX_BYTES + 1))
    monkeypatch.setattr(module, "build_opener", lambda handler: Opener())
    with pytest.raises(ValueError, match="TOO_LARGE"):
        module.fetch_feed(module.FED_FEEDS["monetary"][1])
    with pytest.raises(ValueError, match="NOT_ALLOWED"):
        module.fetch_feed("https://127.0.0.1/private")
    with pytest.raises(ValueError, match="REDIRECT_REJECTED"):
        module._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://127.0.0.1/private")
    assert calls == [module.FED_FEEDS["monetary"][1]]


def test_optional_documents_do_not_wait_for_slow_numeric_reference(tmp_path):
    import asyncio
    from threading import Event
    from types import SimpleNamespace
    from app.services.pipeline import ResearchPipeline
    entered, release, documents = Event(), Event(), Event()
    def slow_reference():
        entered.set()
        release.wait(timeout=3)
    source = SimpleNamespace(refresh_if_due=slow_reference, refresh_documents_if_due=documents.set)
    pipeline = ResearchPipeline(None, None, SimpleNamespace(public_macro=source), tmp_path / "pipeline.db", lambda: None)
    try:
        pipeline._schedule_optional_macro_refresh()
        assert entered.wait(timeout=1)
        assert documents.wait(timeout=1), "Fed refresh was starved by numeric reference work"
    finally:
        release.set()
        asyncio.run(pipeline.stop())


def test_document_sources_are_captured_separately_from_numeric_context(tmp_path):
    from types import SimpleNamespace
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.adapters.official_context import OfficialContextAdapter
    doc = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary", fetch=lambda _: feed())
    doc.refresh_if_due(now=NOW)
    primary = SimpleNamespace(snapshot=lambda: {"source": "BLS", "observations": []})
    snapshot = OfficialContextAdapter(primary, [], documents=[doc]).snapshot()
    assert snapshot["observations"] == []
    assert snapshot["reference_sources"] == []
    assert snapshot["document_sources"][0]["documents"][0]["signal_authority"] is False


def test_fed_documents_remain_visible_when_calendar_is_unavailable(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.schemas.market import DataStatus, EventsResponse
    from app.services.news_intelligence import build_news_intelligence
    source = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary", fetch=lambda _: feed()).refresh_if_due(now=NOW)
    calendar = EventsResponse(observed_at_utc=NOW, data_status=DataStatus.SOURCE_ERROR,
                              source_url="https://example.test/calendar")
    result = build_news_intelligence(calendar, now=NOW, official_documents=[source])
    assert result.data_status == DataStatus.SOURCE_ERROR
    assert result.official_documents[0].state == "READY"
    assert result.official_documents[0].documents[0].signal_authority is False


def test_broken_document_cache_cannot_hide_other_sources_or_numeric_evidence(tmp_path):
    from types import SimpleNamespace
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.adapters.official_context import OfficialContextAdapter
    def broken():
        raise OSError("unreadable cache")
    bad = SimpleNamespace(source="FED_MONETARY_RSS", source_url="https://www.federalreserve.gov/feeds/press_monetary.xml",
                          snapshot=broken, refresh_if_due=broken)
    good = FedCommunicationsAdapter(tmp_path / "docs.db", feed="speeches", fetch=lambda _: feed(
        title="Speech", link="https://www.federalreserve.gov/newsevents/speech/example.htm", channel="FRB: Speeches"))
    primary = SimpleNamespace(snapshot=lambda: {"source": "BLS", "observations": [{"value": 2}]})
    adapter = OfficialContextAdapter(primary, [], documents=[bad, good])
    with pytest.raises(RuntimeError, match="DOCUMENT_REFRESH_FAILED"):
        adapter.refresh_documents_if_due()
    snapshot = adapter.snapshot()
    assert snapshot["observations"] == [{"value": 2}]
    assert snapshot["document_sources"][0]["state"] == "UNAVAILABLE"
    assert snapshot["document_sources"][1]["state"] == "READY"


def test_repeated_cycles_do_not_queue_duplicate_document_jobs(tmp_path):
    import asyncio
    from threading import Event
    from types import SimpleNamespace
    from app.services.pipeline import ResearchPipeline
    entered, release = Event(), Event()
    calls = []
    def slow():
        calls.append(1)
        entered.set()
        release.wait(timeout=3)
    source = SimpleNamespace(refresh_documents_if_due=slow, refresh_if_due=lambda: None)
    pipeline = ResearchPipeline(None, None, SimpleNamespace(public_macro=source), tmp_path / "pipeline.db", lambda: None)
    try:
        pipeline._schedule_optional_macro_refresh()
        assert entered.wait(timeout=1)
        for _ in range(10):
            pipeline._schedule_optional_macro_refresh()
        assert calls == [1]
    finally:
        release.set()
        asyncio.run(pipeline.stop())


def test_revision_hash_covers_summary_beyond_display_excerpt(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    adapter = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary")
    first = adapter.parse(feed(description="a" * 601), NOW)[0]
    revised = adapter.parse(feed(description="a" * 600 + "b"), NOW)[0]
    assert first.summary == revised.summary
    assert first.version_hash != revised.version_hash


def test_news_api_reads_documents_without_transport_and_isolates_cache_failure(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from types import SimpleNamespace
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.api import routes
    from app.schemas.market import DataStatus, EventsResponse
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    monkeypatch.setattr(routes, "datetime", Clock)
    good = FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary", fetch=lambda _: feed())
    good.refresh_if_due(now=NOW)
    good.fetch = lambda _: pytest.fail("API reads must not fetch RSS")
    def broken(**_):
        raise OSError("unavailable cache")
    bad = SimpleNamespace(source="FED_SPEECHES_RSS", source_url="https://www.federalreserve.gov/feeds/speeches.xml", snapshot=broken)
    app = FastAPI()
    app.include_router(routes.router)
    app.state.calendar_service = SimpleNamespace(upcoming_usd_events=lambda **_: EventsResponse(
        observed_at_utc=NOW, data_status=DataStatus.SOURCE_ERROR, source_url="https://example.test/calendar"))
    app.state.live_service = SimpleNamespace(configured_symbol=None, adapter=None)
    app.state.official_document_sources = [good, bad]
    response = TestClient(app).get("/api/news/intelligence")
    assert response.status_code == 200
    payload = response.json()
    assert payload["data_status"] == "SOURCE_ERROR"
    assert [source["state"] for source in payload["official_documents"]] == ["READY", "UNAVAILABLE"]
    assert payload["signal_authority"] is False


def test_parser_upgrade_cannot_bypass_persisted_rate_limit_cooldown(tmp_path):
    import json
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.storage.connection import transaction
    path = tmp_path / "docs.db"
    calls = []
    def limited(url):
        calls.append(url)
        raise HTTPError(url, 429, "throttled", {"Retry-After": "3600"}, None)
    adapter = FedCommunicationsAdapter(path, feed="monetary", fetch=limited)
    adapter.refresh_if_due(now=NOW)
    with transaction(path) as db:
        payload = json.loads(db.execute("SELECT payload_json FROM calendar_cache WHERE provider=?", (adapter.source,)).fetchone()[0])
        payload["parser_version"] = "older-parser"
        db.execute("UPDATE calendar_cache SET payload_json=? WHERE provider=?", (json.dumps(payload), adapter.source))
    restarted = FedCommunicationsAdapter(path, feed="monetary", fetch=limited)
    assert restarted.snapshot(now=NOW + timedelta(minutes=1))["documents"] == []
    result = restarted.refresh_if_due(now=NOW + timedelta(minutes=1))
    assert "RATE_LIMITED" in result["reason_codes"]
    assert len(calls) == 1


def test_network_completion_time_is_used_for_newly_published_documents(tmp_path, monkeypatch):
    from app.adapters import fed_communications as module
    started = datetime(2026, 11, 22, 2, 59, 59, tzinfo=UTC)
    completed = started + timedelta(seconds=9)
    current = [started]
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return current[0]
    monkeypatch.setattr(module, "datetime", Clock)
    def fetch(_):
        current[0] = completed
        return feed(date="Sun, 22 Nov 2026 03:00:00 GMT")
    result = module.FedCommunicationsAdapter(tmp_path / "docs.db", feed="monetary", fetch=fetch).refresh_if_due()
    assert result["state"] == "READY"
    assert datetime.fromisoformat(result["retrieved_at_utc"]) == completed
    assert datetime.fromisoformat(result["documents"][0]["first_observed_at_utc"]) == completed
