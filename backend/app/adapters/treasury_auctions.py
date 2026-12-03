"""Bounded current Fiscal Data auction context, never a tail or signal vote."""
import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.schemas.auction_evidence import AuctionContext, AuctionEvidence
from app.storage.connection import transaction
from app.storage.database import initialize_database, read_calendar_cache

BASE = "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v1/accounting/od/treasury_securities_auctions_v2"
FIELDS = ("record_date", "cusip", "security_type", "security_desc", "security_term", "comp_auction_close_date",
    "comp_auction_close_time", "issue_date", "reopening", "offering_amt", "high_yield", "bid_to_cover_ratio", "xml_filenm_comp_results")
TTL, MAX_BYTES, PARSER = timedelta(minutes=15), 1_000_000, "fiscal-data-auctions-v2-contract-v1"
SOURCE = "US_TREASURY_AUCTIONS_V2"
LIMITS = ["DATE_PRECISION_NOT_INSTANT_RELEASE_TIME", "PROVIDER_RECORD_DATE_NOT_USED_AS_PUBLICATION_TIME",
    "NEW_DATASET_HISTORY_FROM_2026_10_01_NOT_FULL_LEGACY_HISTORY", "NO_WHEN_ISSUED_TAIL_OR_DIRECTIONAL_AUTHORITY"]


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("TREASURY_AUCTION_REDIRECT_REJECTED")


def fetch_auction_page(url):
    parsed, allowed = urlsplit(url), urlsplit(BASE)
    if parsed.scheme != "https" or parsed.netloc != allowed.netloc or parsed.path != allowed.path or parsed.fragment:
        raise ValueError("TREASURY_AUCTION_URL_INVALID")
    with build_opener(_NoRedirect()).open(Request(url, headers={"User-Agent": "PyonTrading2/research", "Accept": "application/json"}), timeout=8) as response:
        if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise ValueError("TREASURY_AUCTION_CONTENT_TYPE_INVALID")
        raw = response.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("TREASURY_AUCTION_RESPONSE_TOO_LARGE")
    return raw


class TreasuryAuctionAdapter:
    source = SOURCE

    def __init__(self, path: Path, *, fetch=fetch_auction_page):
        self.database_path, self.fetch, self._lock = path, fetch, Lock()

    def _cached(self):
        row = read_calendar_cache(self.database_path, SOURCE)
        return row[1] if row and isinstance(row[1], dict) and row[1].get("source") == SOURCE else None

    def snapshot(self, *, now=None):
        now = now or datetime.now(UTC)
        cached = self._cached()
        try:
            if not cached or cached.get("parser_version") != PARSER:
                raise ValueError("AUCTION_REFRESH_PENDING")
            result = AuctionContext.model_validate({k: v for k, v in cached.items() if k not in {"parser_version", "fetch_status"}})
            if result.retrieved_at_utc and result.retrieved_at_utc <= now and all(row.first_observed_at_utc <= row.retrieved_at_utc <= now for row in result.auctions):
                result.state = "READY" if cached["fetch_status"] == "SUCCESS" and now-result.retrieved_at_utc < TTL else "DELAYED"
            elif result.auctions:
                raise ValueError("AUCTION_SNAPSHOT_AFTER_AS_OF")
            return result.model_dump(mode="json")
        except (KeyError, TypeError, ValueError):
            return AuctionContext(reason_codes=[*LIMITS, "AUCTION_CACHE_UNAVAILABLE_OR_AFTER_AS_OF"]).model_dump(mode="json")

    def _url(self, now, page):
        return BASE+"?"+urlencode({"fields": ",".join(FIELDS), "filter": f"comp_auction_close_date:gte:{now.date()-timedelta(days=35)},comp_auction_close_date:lte:{now.date()+timedelta(days=14)}",
            "sort": "-comp_auction_close_date,cusip", "page[size]": 200, "page[number]": page})

    def _read(self, now):
        rows, total, pages = [], None, None
        for page in (1, 2):
            raw = self.fetch(self._url(now, page))
            if len(raw) > MAX_BYTES:
                raise ValueError("AUCTION_PAGE_TOO_LARGE")
            payload = json.loads(raw)
            meta, data = payload["meta"], payload["data"]
            current_pages, current_total = int(meta["total-pages"]), int(meta["total-count"])
            if (not isinstance(data, list) or len(data) > 200 or int(meta["count"]) != len(data)
                    or not 0 <= current_pages <= 2 or not 0 <= current_total <= 400
                    or page > 1 and (current_pages != pages or current_total != total)):
                raise ValueError("AUCTION_PAGINATION_INVALID_OR_EXCESSIVE")
            pages, total = current_pages, current_total
            rows.extend(data)
            if page >= pages:
                break
        if len(rows) != total:
            raise ValueError("AUCTION_PAGINATION_INCOMPLETE")
        return rows

    def _parse(self, rows, now):
        parsed, identities = [], set()
        for row in rows:
            at, issued = date.fromisoformat(row["comp_auction_close_date"]), date.fromisoformat(row["issue_date"])
            if not now.date()-timedelta(days=35) <= at <= now.date()+timedelta(days=14) or issued < at or row["reopening"] not in {"Yes", "No"}:
                raise ValueError("AUCTION_IDENTITY_OR_DATE_INVALID")
            filename = row["xml_filenm_comp_results"]
            available = filename not in (None, "", "null")
            if available and (at > now.date() or not re.fullmatch(r"R_\d{8}_\d+\.xml", filename)):
                raise ValueError("AUCTION_RESULT_INVALID_OR_FUTURE")
            def number(key):
                value = row[key]
                if isinstance(value, bool):
                    raise ValueError("AUCTION_BOOLEAN_NOT_NUMERIC")
                return None if value in (None, "", "null") else float(value)
            # Validate even unpublished numeric fields; never let NaN into cache.
            high, cover, amount = number("high_yield"), number("bid_to_cover_ratio"), number("offering_amt")
            identity = hashlib.sha256(f"{SOURCE}|{row['cusip']}|{issued}".encode()).hexdigest()
            version = hashlib.sha256(json.dumps({key: row[key] for key in FIELDS}, sort_keys=True, allow_nan=False).encode()).hexdigest()
            evidence = AuctionEvidence(auction_id=identity, version_hash=version, state="RESULT_AVAILABLE" if available else "ANNOUNCED",
                cusip=row["cusip"], security_type=row["security_type"], description=row["security_desc"], term=row["security_term"],
                auction_date=at, auction_close_time_text=row["comp_auction_close_time"], issue_date=issued,
                source_record_date=row["record_date"], reopening=row["reopening"] == "Yes", offering_usd=amount,
                high_yield_percent=high, bid_to_cover_ratio=cover, first_observed_at_utc=now, retrieved_at_utc=now)
            if not available:
                evidence.high_yield_percent, evidence.bid_to_cover_ratio = None, None
            if identity in identities:
                raise ValueError("AUCTION_DUPLICATE_IDENTITY")
            identities.add(identity)
            parsed.append(evidence)
        return parsed

    def refresh_if_due(self, *, now=None):
        fixed = now is not None
        now = now or datetime.now(UTC)
        with self._lock:
            cached = self._cached()
            try:
                if cached and (cached.get("parser_version") == PARSER or "RATE_LIMITED" in cached.get("reason_codes", [])) and now < datetime.fromisoformat(cached["next_attempt_at_utc"]):
                    return self.snapshot(now=now)
            except (KeyError, TypeError, ValueError):
                cached = None
            previous = self.snapshot(now=now)
            success, auctions, reasons, retry = False, [], list(LIMITS), now+TTL
            try:
                rows = self._read(now)
                now = now if fixed else datetime.now(UTC)
                auctions = self._parse(rows, now)
                success = True
            except HTTPError as error:
                now = now if fixed else datetime.now(UTC)
                reasons.append("RATE_LIMITED" if error.code in {429, 503} else "AUCTION_FETCH_FAILED")
                try:
                    value = error.headers.get("Retry-After", "") if error.headers else ""
                    until = now+timedelta(seconds=int(value)) if value.isdigit() else parsedate_to_datetime(value)
                    if until.utcoffset() is not None:
                        retry = max(now+TTL, min(until, now+timedelta(days=7)))
                except (TypeError, ValueError, OverflowError):
                    pass
            except (OSError, KeyError, TypeError, ValueError, OverflowError):
                reasons.append("AUCTION_FETCH_OR_CONTRACT_FAILED")
            now = now if fixed else datetime.now(UTC)
            retry = max(retry, now+TTL)
            initialize_database(self.database_path)
            with transaction(self.database_path) as db:
                for evidence in auctions:
                    evidence.first_observed_at_utc = evidence.retrieved_at_utc = now
                    raw = evidence.model_dump_json()
                    identity = SOURCE, evidence.auction_id, evidence.version_hash
                    db.execute("INSERT OR IGNORE INTO source_evidence_versions VALUES (?,?,?,?,?)", (*identity, now.isoformat(), raw))
                    evidence.first_observed_at_utc = datetime.fromisoformat(db.execute("SELECT first_observed_at_utc FROM source_evidence_versions WHERE source=? AND evidence_id=? AND version_hash=?", identity).fetchone()[0])
                    evidence.versions_observed = db.execute("SELECT COUNT(*) FROM source_evidence_versions WHERE source=? AND evidence_id=? AND first_observed_at_utc<=?", (SOURCE, evidence.auction_id, now.isoformat())).fetchone()[0]
                result = AuctionContext(state="READY" if success else "DELAYED" if previous["auctions"] else "UNAVAILABLE",
                    auctions=auctions if success else previous["auctions"], retrieved_at_utc=now if success else previous["retrieved_at_utc"],
                    next_attempt_at_utc=retry, reason_codes=reasons).model_dump(mode="json")
                result.update(parser_version=PARSER, fetch_status="SUCCESS" if success else "FAILED")
                db.execute("INSERT INTO calendar_cache VALUES (?,?,?) ON CONFLICT(provider) DO UPDATE SET fetched_at_utc=excluded.fetched_at_utc,payload_json=excluded.payload_json",
                    (SOURCE, now.isoformat(), json.dumps(result, allow_nan=False)))
            return self.snapshot(now=now)
