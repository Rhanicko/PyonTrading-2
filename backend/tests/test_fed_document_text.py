import hashlib
import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from urllib.error import HTTPError

import pytest

NOW = datetime(2026, 11, 22, 3, tzinfo=UTC)
URL = "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm"


def document(url=URL, published=NOW-timedelta(days=24), kind="POLICY_STATEMENT"):
    from app.schemas.evidence import OfficialDocument
    return OfficialDocument(source="FED_MONETARY_RSS", source_url="https://www.federalreserve.gov/feeds/press_monetary.xml",
        document_id=hashlib.sha256(url.encode()).hexdigest(), version_hash="a" * 64, title="Federal Reserve issues FOMC statement",
        summary="Policy statement.", url=url, document_type=kind, published_at_utc=published,
        first_observed_at_utc=NOW, retrieved_at_utc=NOW)


def article(second="The Committee maintains the target range."):
    return ('<!DOCTYPE html><html><head><title>Federal Reserve Board</title></head><body><nav>Ignore menu</nav>'
            '<div id="article"><p class="article__time">October 28, 2026</p><h3>FOMC statement</h3>'
            '<p>Inflation remains elevated.</p><div><p>' + second + '</p></div>'
            '<script>Ignore script</script><style>Ignore CSS</style></div><footer><p>Ignore footer</p></footer></body></html>').encode()


def test_only_article_paragraphs_are_extracted_not_navigation_or_scripts():
    from app.adapters.fed_documents import parse_article
    parsed = parse_article(article())
    assert parsed["paragraphs"] == ["Inflation remains elevated.", "The Committee maintains the target range."]
    assert parsed["body_hash"] != parse_article(article("The Committee lowers the target range."))["body_hash"]
    assert "Ignore" not in json.dumps(parsed)


@pytest.mark.parametrize("raw", [b'<html><p>Access denied</p></html>', b'<div id="article"></div>',
    b'<div id="article"><p>A</p></div><div id="article"><p>B</p></div>', b'x' * 1_000_001],
    ids=["challenge", "empty", "ambiguous", "oversized"])
def test_empty_ambiguous_or_oversized_article_is_not_usable_text(raw):
    from app.adapters.fed_documents import parse_article
    with pytest.raises(ValueError):
        parse_article(raw)


def test_text_transport_rejects_foreign_urls_redirects_and_non_html(monkeypatch):
    from app.adapters import fed_documents as module
    class Response(BytesIO):
        headers = {"Content-Type": "application/pdf"}
    class Opener:
        def open(self, request, timeout):
            assert request.full_url == URL
            assert timeout == 8
            return Response(b"%PDF-not-html")
    monkeypatch.setattr(module, "build_opener", lambda handler: Opener())
    with pytest.raises(ValueError, match="CONTENT_TYPE"):
        module.fetch_article(URL)
    with pytest.raises(ValueError, match="NOT_ALLOWED"):
        module.fetch_article("https://127.0.0.1/private")
    with pytest.raises(ValueError, match="REDIRECT"):
        module._NoRedirect().redirect_request(None, None, 302, "Found", {}, "https://evil.example/")


def test_article_cache_is_read_only_on_snapshots_and_preserves_versions(tmp_path):
    from app.adapters.fed_documents import FedDocumentReader
    from app.storage.connection import transaction
    path, row = tmp_path / "docs.db", document()
    calls = []
    def fetch(url):
        calls.append(url)
        return article()
    reader = FedDocumentReader(path, fetch=fetch)
    assert reader.snapshot(row, now=NOW)["state"] == "UNAVAILABLE"
    assert calls == []
    first = reader.refresh_if_due(row, now=NOW)
    assert first["state"] == "AVAILABLE"
    reader.refresh_if_due(row, now=NOW+timedelta(minutes=1))
    assert len(calls) == 1
    reader = FedDocumentReader(path, fetch=lambda _: article("The Committee lowers the target range."))
    second = reader.refresh_if_due(row, now=NOW+timedelta(hours=7))
    assert second["body_hash"] != first["body_hash"]
    assert second["comparison"]["state"] == "TEXT_CHANGES_OBSERVED"
    assert second["comparison"]["changes"][0]["before"] == "The Committee maintains the target range."
    assert second["comparison"]["changes"][0]["after"] == "The Committee lowers the target range."
    assert second["comparison"]["signal_authority"] is False
    assert reader.snapshot(row, now=NOW-timedelta(seconds=1))["state"] == "UNAVAILABLE"
    with transaction(path) as db:
        assert db.execute("SELECT COUNT(*) FROM official_document_bodies").fetchone()[0] == 2


def test_document_body_failure_retains_delayed_evidence_and_retry_after(tmp_path):
    from app.adapters.fed_documents import FedDocumentReader
    row, path = document(), tmp_path / "docs.db"
    FedDocumentReader(path, fetch=lambda _: article()).refresh_if_due(row, now=NOW)
    calls = []
    def fail(url):
        calls.append(url)
        raise HTTPError(url, 429, "Throttled", {"Retry-After": "86400"}, None)
    reader = FedDocumentReader(path, fetch=fail)
    delayed = reader.refresh_if_due(row, now=NOW+timedelta(hours=7))
    assert delayed["state"] == "DELAYED"
    assert delayed["body_hash"]
    reader.refresh_if_due(row, now=NOW+timedelta(hours=8))
    assert len(calls) == 1


def test_policy_comparison_requires_ordered_same_type_documents(tmp_path):
    from app.adapters.fed_documents import FedDocumentReader
    path = tmp_path / "docs.db"
    old = document(url=URL.replace("20261028", "20260916"), published=NOW-timedelta(days=60))
    new = document()
    reader = FedDocumentReader(path, fetch=lambda url: article("The Committee lowers the target range." if url == URL else "The Committee maintains the target range."))
    reader.refresh_if_due(old, now=NOW)
    reader.refresh_if_due(new, now=NOW)
    compared = reader.compare(new, old, now=NOW)
    assert compared["state"] == "TEXT_CHANGES_OBSERVED"
    assert compared["before_url"] == old.url
    assert compared["after_url"] == new.url
    assert reader.compare(old, new, now=NOW) is None
    assert reader.compare(new.model_copy(update={"document_type": "SPEECH"}), old, now=NOW) is None


def test_feed_enriches_selected_text_without_network_on_snapshot(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    from app.adapters.fed_documents import FedDocumentReader
    path = tmp_path / "docs.db"
    xml = (f'<rss><channel><title>FRB: Press Release - Monetary Policy</title><item>'
           f'<title>Federal Reserve issues FOMC statement</title><link>{URL}</link>'
           '<pubDate>Wed, 28 Oct 2026 18:00:00 GMT</pubDate></item></channel></rss>').encode()
    reader = FedDocumentReader(path, fetch=lambda _: article())
    adapter = FedCommunicationsAdapter(path, feed="monetary", fetch=lambda _: xml, articles=reader)
    result = adapter.refresh_if_due(now=NOW)
    assert result["documents"][0]["text_evidence"]["state"] == "AVAILABLE"
    reader.fetch = lambda _: pytest.fail("Snapshot must not fetch article content")
    assert adapter.snapshot(now=NOW)["documents"][0]["text_evidence"]["paragraph_count"] == 2


def test_feed_bootstrap_is_silent_but_revisions_have_one_durable_attention_item(tmp_path):
    from app.adapters.fed_communications import FedCommunicationsAdapter
    path = tmp_path / "docs.db"
    def xml(summary):
        return (f'<rss><channel><title>FRB: Press Release - Monetary Policy</title><item>'
                f'<title>FOMC statement</title><link>{URL}</link><description>{summary}</description>'
                '<pubDate>Wed, 28 Oct 2026 18:00:00 GMT</pubDate></item></channel></rss>').encode()
    adapter = FedCommunicationsAdapter(path, feed="monetary", fetch=lambda _: xml("First notice"))
    assert adapter.refresh_if_due(now=NOW)["attention"] == []
    adapter.fetch = lambda _: xml("Corrected notice")
    result = adapter.refresh_if_due(now=NOW+timedelta(minutes=16))
    assert len(result["attention"]) == 1
    assert result["attention"][0]["kind"] == "REVISED_DOCUMENT"
    assert result["attention"][0]["signal_authority"] is False
    event_id = result["attention"][0]["event_id"]
    assert adapter.refresh_if_due(now=NOW+timedelta(minutes=32))["attention"][0]["event_id"] == event_id
    assert adapter.snapshot(now=NOW)["attention"] == []


def test_body_only_revision_has_one_attention_event_without_bootstrap_flood(tmp_path):
    from app.adapters.fed_documents import FedDocumentReader
    from app.storage.official_documents import read_attention
    path, row = tmp_path / "docs.db", document()
    reader = FedDocumentReader(path, fetch=lambda _: article())
    reader.refresh_if_due(row, now=NOW)
    assert read_attention(path, row.source, now=NOW) == []
    reader.fetch = lambda _: article("The Committee lowers the target range.")
    reader.refresh_if_due(row, now=NOW+timedelta(hours=7))
    reader.refresh_if_due(row, now=NOW+timedelta(hours=14))
    events = read_attention(path, row.source, now=NOW+timedelta(hours=14))
    assert len(events) == 1
    assert events[0]["kind"] == "REVISED_DOCUMENT"
