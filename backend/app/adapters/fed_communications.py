"""Official Fed RSS, cached off the request path; no sentiment vote or actuals."""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

from app.schemas.evidence import DocumentSourceSnapshot, FED_FEEDS, OfficialDocument, fed_document_url
from app.storage.connection import transaction
from app.storage.database import initialize_database, read_calendar_cache
from app.storage.official_documents import read_attention, record_attention

MAX_BYTES = 1_000_000
TTL = timedelta(minutes=15)
PARSER_VERSION = "fed-rss-documents-v1"
logger = logging.getLogger(__name__)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("FED_FEED_REDIRECT_REJECTED")


def fetch_feed(url: str) -> bytes:
    # Only fixed issuer feeds are fetched, never URLs supplied by RSS items/users.
    if url not in {row[1] for row in FED_FEEDS.values()}:
        raise ValueError("FED_FEED_URL_NOT_ALLOWED")
    request = Request(url, headers={"User-Agent": "PyonTrading2/research", "Accept": "application/rss+xml,text/xml"})
    with build_opener(_NoRedirect()).open(request, timeout=8) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("FED_FEED_TOO_LARGE")
    return raw


def _text(value: str) -> str:
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(unescape(value))).split())


def _stamp(value: str) -> datetime:
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("DOCUMENT_TIMEZONE_REQUIRED")
    return stamp.astimezone(UTC)


class FedCommunicationsAdapter:
    def __init__(self, database_path: Path, *, feed: str, fetch=fetch_feed, articles=None) -> None:
        self.source, self.source_url, self.channel = FED_FEEDS[feed]
        self.feed = feed
        self.database_path, self.fetch = database_path, fetch
        self._lock = Lock()
        self.articles = articles

    def parse(self, raw: bytes, now: datetime) -> list[OfficialDocument]:
        if len(raw) > MAX_BYTES:
            raise ValueError("FED_FEED_TOO_LARGE")
        text = raw.decode("utf-8-sig")
        if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", text, re.I):
            raise ValueError("FED_FEED_UNSAFE_XML")
        try:
            root = ET.fromstring(text)
        except ET.ParseError as error:
            raise ValueError("FED_FEED_INVALID_XML") from error
        if root.tag != "rss" or root.findtext("channel/title") != self.channel:
            raise ValueError("FED_FEED_IDENTITY_MISMATCH")
        items = root.findall("channel/item")
        if len(items) > 50:
            raise ValueError("FED_FEED_TOO_MANY_ITEMS")
        documents = {}
        for item in items:
            title = _text(item.findtext("title") or "")
            url = fed_document_url((item.findtext("link") or "").strip())
            stamp = parsedate_to_datetime(item.findtext("pubDate") or "")
            if stamp.utcoffset() is None or stamp > now or stamp.year < 1990:
                raise ValueError("FED_PUBLICATION_TIME_INVALID")
            stamp = stamp.astimezone(UTC)
            full_summary = _text(item.findtext("description") or "")
            summary = full_summary[:600]
            kind = ("SPEECH" if self.feed == "speeches" else "MINUTES" if "minutes" in title.casefold()
                    else "POLICY_STATEMENT" if "fomc statement" in title.casefold() else "POLICY_NOTICE")
            identity = hashlib.sha256(url.encode()).hexdigest()
            version = hashlib.sha256(json.dumps([title, full_summary, stamp.isoformat()], ensure_ascii=False).encode()).hexdigest()
            row = OfficialDocument(source=self.source, source_url=self.source_url, document_id=identity,
                                   version_hash=version, url=url, title=title, summary=summary, document_type=kind,
                                   published_at_utc=stamp, first_observed_at_utc=now, retrieved_at_utc=now)
            if identity in documents and documents[identity].version_hash != version:
                raise ValueError("FED_FEED_CONFLICTING_DUPLICATE")
            documents[identity] = row
        return sorted(documents.values(), key=lambda row: (row.published_at_utc, row.document_id), reverse=True)

    def _cache(self) -> dict | None:
        cached = read_calendar_cache(self.database_path, self.source)
        if not cached:
            return None
        payload = cached[1]
        try:
            if payload.get("parser_version") != PARSER_VERSION:
                # A parser update can invalidate evidence, but must not erase a
                # provider's persisted Retry-After boundary and hammer its feed.
                if (payload.get("source") == self.source and payload.get("source_url") == self.source_url
                        and "RATE_LIMITED" in payload.get("reason_codes", []) and payload.get("next_attempt_at_utc")):
                    retry = DocumentSourceSnapshot(source=self.source, source_url=self.source_url, state="UNAVAILABLE",
                        next_attempt_at_utc=_stamp(payload["next_attempt_at_utc"]),
                        reason_codes=["RATE_LIMITED", "PARSER_RECOVERY_PENDING", "DOCUMENTS_NOT_ACTUALS_OR_SIGNALS"])
                    return {"parser_version": PARSER_VERSION, **retry.model_dump(mode="json")}
                return None
            snapshot = DocumentSourceSnapshot.model_validate({key: value for key, value in payload.items() if key != "parser_version"})
            if snapshot.source != self.source or snapshot.source_url != self.source_url:
                return None
            if any(row.source != self.source or row.retrieved_at_utc != snapshot.retrieved_at_utc for row in snapshot.documents):
                return None
            return payload
        except (TypeError, ValueError):
            return None

    def snapshot(self, *, now: datetime | None = None) -> dict:
        now = now or datetime.now(UTC)
        cached = self._cache()
        result = {"source": self.source, "source_url": self.source_url, "state": "UNAVAILABLE",
                  "retrieved_at_utc": None, "next_attempt_at_utc": None, "documents": [],
                  "reason_codes": ["REFRESH_PENDING", "DOCUMENTS_NOT_ACTUALS_OR_SIGNALS"]}
        if cached:
            retrieved = _stamp(cached["retrieved_at_utc"]) if cached["retrieved_at_utc"] else None
            if retrieved and retrieved <= now:
                result.update({key: cached[key] for key in ("retrieved_at_utc", "next_attempt_at_utc", "documents", "reason_codes")})
                result["state"] = "READY" if cached["state"] == "READY" and now - retrieved <= TTL else "DELAYED"
                if result["state"] == "DELAYED" and "FEED_DELAYED" not in result["reason_codes"]:
                    result["reason_codes"] = [*result["reason_codes"], "FEED_DELAYED"]
            elif not retrieved:
                result.update(next_attempt_at_utc=cached["next_attempt_at_utc"], reason_codes=cached["reason_codes"])
        result["attention"] = read_attention(self.database_path, self.source, now=now)
        if self.articles:
            for row in result["documents"]:
                document = OfficialDocument.model_validate(row)
                try:
                    row["text_evidence"] = self.articles.snapshot(document, now=now)
                except (OSError, ValueError, sqlite3.Error):
                    row["text_evidence"] = {"state": "UNAVAILABLE", "reason_codes": ["DOCUMENT_TEXT_CACHE_UNAVAILABLE"]}
            statements = [row for row in result["documents"] if row["document_type"] == "POLICY_STATEMENT"]
            if len(statements) >= 2:
                try:
                    comparison = self.articles.compare(OfficialDocument.model_validate(statements[0]), OfficialDocument.model_validate(statements[1]), now=now)
                    if comparison:
                        statements[0]["text_evidence"]["comparison"] = comparison
                except (OSError, ValueError, sqlite3.Error):
                    statements[0]["text_evidence"]["reason_codes"].append("POLICY_COMPARISON_UNAVAILABLE")
        return DocumentSourceSnapshot.model_validate(result).model_dump(mode="json")

    def refresh_if_due(self, *, now: datetime | None = None) -> dict:
        self._refresh_feed_if_due(now=now)
        if self.articles:
            snapshot = self.snapshot(now=now)
            targets = [row for row in snapshot["documents"] if row["document_type"] == "POLICY_STATEMENT"][:2] if self.feed == "monetary" else snapshot["documents"][:1]
            for row in targets:
                try:
                    self.articles.refresh_if_due(OfficialDocument.model_validate(row), now=now)
                except (OSError, ValueError, sqlite3.Error):
                    logger.exception("Optional Fed document text refresh failed")
        return self.snapshot(now=now)

    def _refresh_feed_if_due(self, *, now: datetime | None = None) -> dict:
        fixed_clock = now is not None
        now = now or datetime.now(UTC)
        with self._lock:
            cached = self._cache()
            if cached and cached["next_attempt_at_utc"] and now < _stamp(cached["next_attempt_at_utc"]):
                return self.snapshot(now=now)
            rows = []
            reasons = ["DOCUMENTS_NOT_ACTUALS_OR_SIGNALS"]
            next_attempt = now + TTL
            success = False
            try:
                raw = self.fetch(self.source_url)
                now = now if fixed_clock else datetime.now(UTC)
                next_attempt = now + TTL
                rows = self.parse(raw, now)
                success = True
            except HTTPError as error:
                now = now if fixed_clock else datetime.now(UTC)
                next_attempt = now + TTL
                reasons.append("RATE_LIMITED" if error.code in {429, 503} else "REFRESH_FAILED")
                if error.code in {429, 503}:
                    retry = error.headers.get("Retry-After", "") if error.headers else ""
                    try:
                        retry_at = now + timedelta(seconds=int(retry)) if retry.isdigit() else parsedate_to_datetime(retry)
                        if retry_at.utcoffset() is not None:
                            next_attempt = max(next_attempt, min(retry_at, now + timedelta(days=7)))
                    except (TypeError, ValueError, OverflowError):
                        pass
            except (OSError, ValueError, TypeError):
                now = now if fixed_clock else datetime.now(UTC)
                next_attempt = now + TTL
                reasons.append("REFRESH_FAILED")
            initialize_database(self.database_path)
            with transaction(self.database_path) as db:
                documents = []
                for row in rows:
                    existed = db.execute("SELECT 1 FROM official_document_versions WHERE source=? AND document_id=? LIMIT 1", (self.source, row.document_id)).fetchone()
                    inserted = db.execute("INSERT OR IGNORE INTO official_document_versions VALUES (?,?,?,?,?)", (
                        self.source, row.document_id, row.version_hash, now.isoformat(), row.model_dump_json())).rowcount > 0
                    if inserted and cached and (existed or now-row.published_at_utc <= timedelta(days=1)):
                        record_attention(db, row, observed_at=now, kind="REVISED_DOCUMENT" if existed else "NEW_DOCUMENT")
                    first = db.execute("SELECT first_observed_at_utc FROM official_document_versions WHERE source=? AND document_id=? AND version_hash=?",
                                       (self.source, row.document_id, row.version_hash)).fetchone()[0]
                    documents.append(row.model_copy(update={"first_observed_at_utc": _stamp(first)}).model_dump(mode="json"))
                payload = {"parser_version": PARSER_VERSION, "source": self.source, "source_url": self.source_url,
                           "state": "READY" if success else "DELAYED" if cached and cached["retrieved_at_utc"] else "UNAVAILABLE",
                           "retrieved_at_utc": now.isoformat() if success else cached["retrieved_at_utc"] if cached else None,
                           "next_attempt_at_utc": next_attempt.isoformat(), "documents": documents if success else cached["documents"] if cached else [],
                           "reason_codes": reasons}
                db.execute("INSERT INTO calendar_cache VALUES (?,?,?) ON CONFLICT(provider) DO UPDATE SET fetched_at_utc=excluded.fetched_at_utc,payload_json=excluded.payload_json",
                           (self.source, now.isoformat(), json.dumps(payload, allow_nan=False)))
        return self.snapshot(now=now)
