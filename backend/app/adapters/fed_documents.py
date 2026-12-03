"""Bounded issuer text and deterministic comparisons; no sentiment scoring."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from difflib import SequenceMatcher
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.request import Request, build_opener

from app.adapters.fed_communications import MAX_BYTES, _NoRedirect, _stamp
from app.schemas.evidence import DocumentComparison, DocumentTextEvidence, OfficialDocument, fed_document_url
from app.storage.connection import transaction
from app.storage.database import initialize_database, read_calendar_cache
from app.storage.official_documents import record_attention

TEXT_TTL = timedelta(hours=6)
PARSER = "fed-article-text-v1"


def fetch_article(url: str) -> bytes:
    fed_document_url(url)
    request = Request(url, headers={"User-Agent": "PyonTrading2/research", "Accept": "text/html"})
    with build_opener(_NoRedirect()).open(request, timeout=8) as response:
        if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "text/html":
            raise ValueError("FED_ARTICLE_CONTENT_TYPE_INVALID")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("FED_ARTICLE_TOO_LARGE")
    return raw


class _ArticleParser(HTMLParser):
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth, self.articles, self.skip_depth = 0, 0, 0
        self.paragraph_depth = 0
        self.parts, self.paragraphs = [], []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("id") == "article":
            self.articles += 1
            if self.articles > 1:
                raise ValueError("FED_ARTICLE_AMBIGUOUS")
            self.depth = 1
        elif self.depth and tag not in self.void:
            self.depth += 1
        if not self.depth:
            return
        if tag in {"script", "style", "nav", "aside"} and not self.skip_depth:
            self.skip_depth = self.depth
        if tag == "p" and "article__time" not in (attributes.get("class") or "") and not self.skip_depth:
            self.paragraph_depth, self.parts = self.depth, []

    def handle_endtag(self, tag):
        if not self.depth or tag in self.void:
            return
        if tag == "p" and self.paragraph_depth == self.depth:
            paragraph = " ".join("".join(self.parts).split())
            if paragraph:
                self.paragraphs.append(paragraph)
            self.paragraph_depth, self.parts = 0, []
        if self.skip_depth == self.depth:
            self.skip_depth = 0
        self.depth -= 1

    def handle_data(self, data):
        if self.paragraph_depth and not self.skip_depth:
            self.parts.append(data)


def parse_article(raw: bytes) -> dict:
    if len(raw) > MAX_BYTES:
        raise ValueError("FED_ARTICLE_TOO_LARGE")
    parser = _ArticleParser()
    parser.feed(raw.decode("utf-8-sig"))
    parser.close()
    paragraphs = parser.paragraphs
    if (parser.articles != 1 or parser.depth or not paragraphs or len(paragraphs) > 160
            or any(len(row) > 6000 for row in paragraphs) or sum(map(len, paragraphs)) > 100_000):
        raise ValueError("FED_ARTICLE_TEXT_INVALID")
    return {"paragraphs": paragraphs, "body_hash": hashlib.sha256("\n".join(paragraphs).encode()).hexdigest()}


def _comparison(before: dict, after: dict, now: datetime) -> dict:
    changes = []
    matcher = SequenceMatcher(None, before["paragraphs"], after["paragraphs"], autojunk=False)
    for tag, i, j, a, b in matcher.get_opcodes():
        if tag != "equal" and len(changes) < 4:
            changes.append({"before": " ".join(before["paragraphs"][i:j])[:600], "after": " ".join(after["paragraphs"][a:b])[:600]})
    return DocumentComparison(state="TEXT_CHANGES_OBSERVED" if changes else "NO_TEXT_CHANGE",
        before_url=before["url"], after_url=after["url"], before_hash=before["body_hash"], after_hash=after["body_hash"],
        compared_at_utc=now, changes=changes).model_dump(mode="json")


class FedDocumentReader:
    def __init__(self, path: Path, *, fetch=fetch_article):
        self.database_path, self.fetch, self._lock = path, fetch, Lock()

    def _cache(self, document: OfficialDocument):
        cache = read_calendar_cache(self.database_path, "FED_ARTICLE:" + document.document_id)
        if cache and cache[1].get("url") == document.url and cache[1].get("source") == document.source:
            return cache[1]
        return None

    def snapshot(self, document: OfficialDocument, *, now: datetime | None = None) -> dict:
        now = now or datetime.now(UTC)
        cached = self._cache(document)
        result = DocumentTextEvidence(state="UNAVAILABLE", reason_codes=["DOCUMENT_TEXT_PENDING"])
        if cached and cached.get("parser_version") == PARSER:
            try:
                retrieved = _stamp(cached["retrieved_at_utc"]) if cached.get("retrieved_at_utc") else None
                if retrieved and _stamp(cached["first_observed_at_utc"]) <= retrieved <= now:
                    result = DocumentTextEvidence(state="AVAILABLE" if cached["fetch_status"] == "SUCCESS" and now-retrieved <= TEXT_TTL else "DELAYED",
                        body_hash=cached["body_hash"], retrieved_at_utc=retrieved, first_observed_at_utc=cached["first_observed_at_utc"],
                        next_attempt_at_utc=cached["next_attempt_at_utc"], paragraph_count=len(cached["paragraphs"]),
                        excerpt=" ".join(cached["paragraphs"])[:800], comparison=cached.get("comparison"), reason_codes=cached["reason_codes"])
                elif not retrieved:
                    result.next_attempt_at_utc = _stamp(cached["next_attempt_at_utc"])
                    result.reason_codes = cached["reason_codes"]
            except (KeyError, TypeError, ValueError):
                result = DocumentTextEvidence(state="UNAVAILABLE", reason_codes=["DOCUMENT_TEXT_CACHE_INVALID"])
        return result.model_dump(mode="json")

    def refresh_if_due(self, document: OfficialDocument, *, now: datetime | None = None) -> dict:
        fixed_clock = now is not None
        now = now or datetime.now(UTC)
        with self._lock:
            cached = self._cache(document)
            try:
                if cached and (cached.get("parser_version") == PARSER or "RATE_LIMITED" in cached.get("reason_codes", [])) and now < _stamp(cached["next_attempt_at_utc"]):
                    return self.snapshot(document, now=now)
            except (KeyError, TypeError, ValueError):
                cached = None
            parsed, success, reasons = {}, False, ["DOCUMENT_TEXT_NOT_A_SIGNAL"]
            retry = now + timedelta(minutes=15)
            try:
                parsed = parse_article(self.fetch(document.url))
                now = now if fixed_clock else datetime.now(UTC)
                success, retry = True, now + TEXT_TTL
            except HTTPError as error:
                reasons.append("RATE_LIMITED" if error.code in {429, 503} else "DOCUMENT_TEXT_FETCH_FAILED")
                if error.code in {429, 503}:
                    value = error.headers.get("Retry-After", "") if error.headers else ""
                    try:
                        stamp = now+timedelta(seconds=int(value)) if value.isdigit() else parsedate_to_datetime(value)
                        if stamp.utcoffset() is not None:
                            retry = max(retry, min(stamp, now+timedelta(days=7)))
                    except (TypeError, ValueError, OverflowError):
                        pass
            except (OSError, TypeError, ValueError):
                reasons.append("DOCUMENT_TEXT_FETCH_FAILED")
            initialize_database(self.database_path)
            with transaction(self.database_path) as db:
                payload = {**(cached or {}), "parser_version": PARSER, "source": document.source, "url": document.url,
                    "fetch_status": "SUCCESS" if success else "FAILED", "next_attempt_at_utc": retry.isoformat(), "reason_codes": reasons}
                if success:
                    payload.update(parsed, retrieved_at_utc=now.isoformat(), first_observed_at_utc=now.isoformat(), comparison=None,
                                   rss_version_hash=document.version_hash)
                    previous = db.execute("SELECT payload_json FROM official_document_bodies WHERE source=? AND document_id=? AND body_hash<>? AND first_observed_at_utc<=? ORDER BY first_observed_at_utc DESC LIMIT 1",
                        (document.source, document.document_id, parsed["body_hash"], now.isoformat())).fetchone()
                    if previous:
                        payload["comparison"] = _comparison(json.loads(previous[0]), payload, now)
                    if cached and cached.get("body_hash") and cached["body_hash"] != parsed["body_hash"]:
                        attention_version = document.version_hash if cached.get("rss_version_hash") != document.version_hash else hashlib.sha256(
                            f"{document.version_hash}|{parsed['body_hash']}".encode()).hexdigest()
                        record_attention(db, document, observed_at=now, kind="REVISED_DOCUMENT", version_hash=attention_version)
                    db.execute("INSERT OR IGNORE INTO official_document_bodies VALUES (?,?,?,?,?)", (
                        document.source, document.document_id, payload["body_hash"], now.isoformat(), json.dumps(payload, allow_nan=False)))
                    payload["first_observed_at_utc"] = db.execute("SELECT first_observed_at_utc FROM official_document_bodies WHERE source=? AND document_id=? AND body_hash=?",
                        (document.source, document.document_id, payload["body_hash"])).fetchone()[0]
                db.execute("INSERT INTO calendar_cache VALUES (?,?,?) ON CONFLICT(provider) DO UPDATE SET fetched_at_utc=excluded.fetched_at_utc,payload_json=excluded.payload_json",
                    ("FED_ARTICLE:"+document.document_id, now.isoformat(), json.dumps(payload, allow_nan=False)))
        return self.snapshot(document, now=now)

    def compare(self, current: OfficialDocument, previous: OfficialDocument, *, now: datetime | None = None) -> dict | None:
        now = now or datetime.now(UTC)
        if (current.document_type != "POLICY_STATEMENT" or previous.document_type != "POLICY_STATEMENT"
                or current.source != previous.source or current.published_at_utc <= previous.published_at_utc):
            return None
        if any(self.snapshot(row, now=now)["state"] != "AVAILABLE" for row in (current, previous)):
            return None
        return _comparison(self._cache(previous), self._cache(current), now)
