"""Free official reference context; never a broker-price/flow replacement.

Contracts and publication timing are documented in docs/FREE_OFFICIAL_SOURCES.md.
Network work runs on the optional macro worker. Snapshot reads only local cache.
"""
from __future__ import annotations

import json
import logging
from app.storage.connection import transaction
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from email.utils import parsedate_to_datetime
from math import isfinite
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from app.storage.database import initialize_database, read_calendar_cache

logger = logging.getLogger(__name__)
TREASURY_URL = "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml"
CFTC_URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
TTL = timedelta(hours=6)
MAX_BYTES = 1_000_000
NS = {"a": "http://www.w3.org/2005/Atom", "d": "http://schemas.microsoft.com/ado/2007/08/dataservices", "m": "http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"}


def fetch_reference(url: str, *, accept: str = "application/xml,application/json,text/csv") -> bytes:
    request = Request(url, headers={"User-Agent": "PyonTrading2/research", "Accept": accept})
    with urlopen(request, timeout=8) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("REFERENCE_RESPONSE_TOO_LARGE")
    return raw


def _period(value: str, now: datetime) -> str:
    # Provider fields are dates encoded as midnight, not actual publication times.
    stamp = datetime.fromisoformat(value)
    if stamp.time().replace(tzinfo=None) != datetime.min.time() or not date(1900, 1, 1) <= stamp.date() <= now.date():
        raise ValueError("REFERENCE_PERIOD_INVALID")
    return stamp.date().isoformat()


def _observation(series: str, label: str, period: str, value: float | int, units: str) -> dict:
    return {"series_id": series, "label": label, "period": period, "value": value, "units": units,
            "release_time_utc": None}


class _CachedReference:
    """Shared bounded cache contract; each provider keeps its own failure/backoff."""
    source: str
    kind: str
    cadence: str
    max_age_days: int
    documentation_url: str
    ttl = TTL
    failure_ttl = None
    parser_version = "official-reference-v1"

    def __init__(self, database_path: Path, *, fetch=fetch_reference) -> None:
        self.database_path, self.fetch = database_path, fetch
        self._lock = Lock()

    def _retry_interval(self, payload):
        protected = any(code in {"RATE_LIMITED", "REFERENCE_HTTP_503"} for code in payload.get("reason_codes", []))
        return self.failure_ttl if self.failure_ttl and payload.get("fetch_status") != "SUCCESS" and not protected else self.ttl

    def _next_attempt(self, cache):
        scheduled = datetime.fromisoformat(cache[1]["next_attempt_utc"])
        interval = self._retry_interval(cache[1])
        if interval < self.ttl:
            try:
                fetched = cache[0]
                if isinstance(fetched, str):
                    fetched = datetime.fromisoformat(fetched)
                if fetched.utcoffset() is not None:
                    return min(scheduled, fetched+interval)
            except (TypeError, ValueError):
                pass
        return scheduled

    def _valid_cache(self, payload) -> bool:
        try:
            if not isinstance(payload, dict) or payload["parser_version"] != self.parser_version or payload["source"] != self.source:
                return False
            if not isinstance(payload["observations"], list) or not isinstance(payload["reason_codes"], list):
                return False
            for key in ("next_attempt_utc", "retrieved_at_utc"):
                if payload.get(key) is not None and datetime.fromisoformat(payload[key]).tzinfo is None:
                    return False
            for item in payload["observations"]:
                date.fromisoformat(item["period"])
                if not isfinite(item["value"]) or not item["series_id"] or not item["units"]:
                    return False
                if item.get("known_at_utc") and datetime.fromisoformat(item["known_at_utc"]).tzinfo is None:
                    return False
            return bool(payload.get("next_attempt_utc")) and all(isinstance(reason, str) for reason in payload["reason_codes"])
        except (KeyError, TypeError, ValueError, OverflowError):
            return False

    def snapshot(self, *, now: datetime | None = None) -> dict:
        now = now or datetime.now(UTC)
        cache = read_calendar_cache(self.database_path, self.source)
        if not cache or not self._valid_cache(cache[1]):
            return {"source": self.source, "source_url": self.url(now), "documentation_url": self.documentation_url,
                    "kind": self.kind, "cadence": self.cadence, "state": "UNAVAILABLE", "observations": [],
                    "retrieved_at_utc": None, "reason_codes": ["REFERENCE_CACHE_INVALID" if cache else "REFERENCE_REFRESH_PENDING"]}
        result = dict(cache[1])
        result["next_attempt_utc"] = self._next_attempt(cache).isoformat()
        reasons = list(result["reason_codes"])
        result["state"] = "UNAVAILABLE"
        if result["observations"]:
            result["state"] = "READY"
            retrieved = datetime.fromisoformat(result["retrieved_at_utc"])
            if result["fetch_status"] != "SUCCESS" or not timedelta(0) <= now - retrieved < self.ttl:
                result["state"] = "DELAYED"
                reasons.append("REFERENCE_CACHE_DELAYED")
            latest = max(item["period"] for item in result["observations"])
            age = (now.date() - date.fromisoformat(latest)).days
            if not 0 <= age <= self.max_age_days:
                result["state"] = "DELAYED"
                reasons.append("LATEST_PUBLISHED_PERIOD_OLD")
            result["latest_period"] = latest
            result["period_age_days"] = age
        result["reason_codes"] = list(dict.fromkeys(reasons))
        return result

    def refresh_if_due(self, *, now: datetime | None = None) -> dict:
        fixed_clock = now is not None
        now = now or datetime.now(UTC)
        with self._lock:
            cache = read_calendar_cache(self.database_path, self.source)
            if cache and not self._valid_cache(cache[1]):
                # A parser/transport upgrade must not bypass an issuer's cooldown.
                previous = cache[1]
                try:
                    if (isinstance(previous, dict) and previous.get("source") == self.source
                        and any(code in {"RATE_LIMITED", "REFERENCE_HTTP_503"} for code in previous.get("reason_codes", []))
                        and now < datetime.fromisoformat(previous["next_attempt_utc"])):
                        result = self.snapshot(now=now)
                        result["reason_codes"].append("SOURCE_RETRY_COOLDOWN_PRESERVED")
                        return result
                except (KeyError, TypeError, ValueError):
                    pass
                cache = None
            if cache and now < self._next_attempt(cache):
                return self.snapshot(now=now)
            previous = cache[1] if cache else {}
            url = self.url(now)
            result = {"source": self.source, "source_url": url, "documentation_url": self.documentation_url,
                      "kind": self.kind, "cadence": self.cadence, "state": "UNAVAILABLE",
                      "observations": previous.get("observations", []), "retrieved_at_utc": previous.get("retrieved_at_utc"),
                      "fetch_status": "SOURCE_ERROR", "next_attempt_utc": (now + self.ttl).isoformat(), "reason_codes": [],
                      "parser_version": self.parser_version, "use": "SHADOW_CONTEXT_ONLY_NO_VOTES_OR_CONFIDENCE"}
            try:
                raw = self.fetch(url)
                if not fixed_clock:
                    now = datetime.now(UTC)
                if len(raw) > MAX_BYTES:
                    raise ValueError("REFERENCE_RESPONSE_TOO_LARGE")
                observations, missing = self.parse(raw, now)
                if not observations or len(observations) > 1000:
                    raise ValueError("REFERENCE_OBSERVATIONS_EMPTY_OR_EXCESSIVE")
                identities = {(item["series_id"], item["period"]) for item in observations}
                if len(identities) != len(observations):
                    raise ValueError("REFERENCE_DUPLICATE_PERIOD")
                observations.sort(key=lambda item: (item["period"], item["series_id"]))
                result.update(observations=observations, retrieved_at_utc=now.isoformat(), fetch_status="SUCCESS",
                              reason_codes=["PUBLISHED_REFERENCE_NOT_TICK", "FIRST_OBSERVED_NOT_ORIGINAL_RELEASE_TIME", "NOT_A_TRADING_TRIGGER"])
                if missing:
                    result["reason_codes"].append("MISSING_VALUES_NOT_FILLED")
                    missing_reason = getattr(self, "missing_reason_code", None)
                    if isinstance(missing_reason, str) and missing_reason:
                        result["reason_codes"].append(missing_reason)
            except HTTPError as error:
                if not fixed_clock:
                    now = datetime.now(UTC)
                result["reason_codes"] = ["RATE_LIMITED" if error.code == 429 else f"REFERENCE_HTTP_{error.code}"]
                if error.code in {429, 503}:
                    retry = error.headers.get("Retry-After", "") if error.headers else ""
                    try:
                        until = now + timedelta(seconds=int(retry)) if retry.isdigit() else parsedate_to_datetime(retry)
                        result["next_attempt_utc"] = max(now + self.ttl, until).isoformat()
                    except (ValueError, TypeError, OverflowError):
                        pass
            except Exception as error:
                result["reason_codes"] = ["REFERENCE_REFRESH_FAILED", type(error).__name__]
            interval = self._retry_interval(result)
            if interval < self.ttl:
                result["next_attempt_utc"] = min(datetime.fromisoformat(result["next_attempt_utc"]), now+interval).isoformat()
            if not fixed_clock:
                now = datetime.now(UTC)
                result["next_attempt_utc"] = max(datetime.fromisoformat(result["next_attempt_utc"]), now + interval).isoformat()
                if result["fetch_status"] == "SUCCESS":
                    result["retrieved_at_utc"] = now.isoformat()
            initialize_database(self.database_path)
            with transaction(self.database_path) as db:
                if result["fetch_status"] == "SUCCESS":
                    for item in result["observations"]:
                        item["retrieved_at_utc"] = now.isoformat()
                        identity = (self.source, item["series_id"], item["period"], item["value"])
                        db.execute("INSERT OR IGNORE INTO intelligence_macro_vintages VALUES (?, ?, ?, ?, ?, ?)",
                                   (*identity, now.isoformat(), json.dumps(item, sort_keys=True, allow_nan=False)))
                        item["known_at_utc"] = db.execute("SELECT first_observed_at_utc FROM intelligence_macro_vintages WHERE provider=? AND series_id=? AND period=? AND value=?", identity).fetchone()[0]
                        vintages = db.execute("SELECT value, first_observed_at_utc FROM intelligence_macro_vintages WHERE provider=? AND series_id=? AND period=? ORDER BY first_observed_at_utc, value", identity[:3]).fetchall()
                        item["distinct_values_observed"] = len(vintages)
                        item["earlier_observed_values"] = [{"value": value, "first_observed_at_utc": seen} for value, seen in vintages if value != item["value"]]
                db.execute("INSERT INTO calendar_cache VALUES (?, ?, ?) ON CONFLICT(provider) DO UPDATE SET fetched_at_utc=excluded.fetched_at_utc, payload_json=excluded.payload_json",
                           (self.source, now.isoformat(), json.dumps(result, sort_keys=True, allow_nan=False)))
            return self.snapshot(now=now)


class TreasuryRealYieldAdapter(_CachedReference):
    source = "US_TREASURY_REAL_YIELDS"
    kind = "DAILY_REAL_YIELD_NOT_BROKER_PRICE"
    cadence = "DAILY_BUSINESS_DAYS"
    max_age_days = 7
    documentation_url = "https://home.treasury.gov/treasury-daily-interest-rate-xml-feed"

    def url(self, now: datetime) -> str:
        return TREASURY_URL + "?" + urlencode({"data": "daily_treasury_real_yield_curve", "field_tdr_date_value": now.year})

    def parse(self, raw: bytes, now: datetime) -> tuple[list[dict], bool]:
        # The official feed is UTF-8. Decode before checking declarations so
        # UTF-16/32 cannot disguise an entity declaration with embedded NULs.
        xml = raw.decode("utf-8-sig")
        if "<!DOCTYPE" in xml.upper() or "<!ENTITY" in xml.upper():
            raise ValueError("REFERENCE_XML_DECLARATION_REJECTED")
        feed = ET.fromstring(xml)
        if feed.tag != f"{{{NS['a']}}}feed" or feed.findtext("a:title", namespaces=NS) != "DailyTreasuryRealYieldCurveRateData":
            raise ValueError("TREASURY_UNEXPECTED_FEED")
        result, missing = [], False
        for props in feed.findall("a:entry/a:content/m:properties", NS):
            period = _period(props.findtext("d:NEW_DATE", namespaces=NS), now)
            for field, label in (("TC_5YEAR", "5-year real yield"), ("TC_10YEAR", "10-year real yield")):
                node = props.find(f"d:{field}", NS)
                if node is None or node.attrib.get(f"{{{NS['m']}}}null") == "true" or not node.text or node.text in {"N/A", "-"}:
                    missing = True
                    continue
                value = float(node.text)
                if not isfinite(value) or abs(value) > 100:
                    raise ValueError("TREASURY_YIELD_INVALID")
                result.append(_observation(field, label, period, value, "PERCENT_PER_ANNUM"))
        return result, missing


class CFTCPositioningAdapter(_CachedReference):
    source = "CFTC_COT"
    kind = "FUTURES_POSITIONING_NOT_LIVE_FLOW"
    cadence = "WEEKLY_LAGGED"
    max_age_days = 10
    documentation_url = "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"

    def url(self, now: datetime) -> str:
        return CFTC_URL + "?" + urlencode({
            "$where": "cftc_contract_market_code = '088691'", "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": "52",
            "$select": "market_and_exchange_names,cftc_contract_market_code,report_date_as_yyyy_mm_dd,open_interest_all,m_money_positions_long_all,m_money_positions_short_all",
        })

    def parse(self, raw: bytes, now: datetime) -> tuple[list[dict], bool]:
        rows = json.loads(raw)
        if not isinstance(rows, list) or len(rows) > 52:
            raise ValueError("CFTC_UNEXPECTED_RESPONSE")
        result = []
        for row in rows:
            if row["cftc_contract_market_code"] != "088691" or row["market_and_exchange_names"] != "GOLD - COMMODITY EXCHANGE INC.":
                raise ValueError("CFTC_UNEXPECTED_MARKET")
            period = _period(row["report_date_as_yyyy_mm_dd"], now)
            counts = [Decimal(row[key]) for key in ("open_interest_all", "m_money_positions_long_all", "m_money_positions_short_all")]
            if any(not value.is_finite() or value < 0 or value != value.to_integral_value() for value in counts):
                raise ValueError("CFTC_POSITION_INVALID")
            interest, long, short = map(int, counts)
            if interest <= 0 or max(long, short) > interest:
                raise ValueError("CFTC_POSITION_EXCEEDS_OPEN_INTEREST")
            for series, label, value in (("GOLD_OPEN_INTEREST", "Gold open interest", interest),
                                         ("GOLD_MANAGED_MONEY_LONG", "Managed money long", long),
                                         ("GOLD_MANAGED_MONEY_SHORT", "Managed money short", short),
                                         ("GOLD_MANAGED_MONEY_NET", "Managed money net (long minus short)", long - short)):
                result.append(_observation(series, label, period, value, "FUTURES_CONTRACTS"))
        return result, False


class OfficialContextAdapter:
    """Extends the existing CPI envelope without rewriting frozen older records."""
    def __init__(self, published_macro, references: list, *, documents: list | None = None, auctions=None) -> None:
        self.published_macro, self.references = published_macro, references
        self.documents = documents or []
        self.auctions = auctions

    def snapshot(self) -> dict:
        def read(source, *, primary=False):
            try:
                return source.snapshot()
            except Exception as error:
                return {"source": getattr(source, "source", "BLS_PUBLIC_API_V1" if primary else "OPTIONAL_REFERENCE"),
                    "source_url": getattr(source, "documentation_url", "https://www.bls.gov/developers/"),
                    "kind": getattr(source, "kind", "PUBLISHED_MACRO_NOT_TICK"), "cadence": getattr(source, "cadence", "PUBLISHED_REFERENCE"),
                    "state": "UNAVAILABLE", "observations": [], "retrieved_at_utc": None,
                    "reason_codes": ["OPTIONAL_SOURCE_UNAVAILABLE", type(error).__name__]}
        from app.analysis.reference_validation import reference_context
        references = [read(source) for source in self.references]
        result = {**read(self.published_macro, primary=True), "reference_sources": references,
                  "context_validation": reference_context(references)}
        if any(source.get("source") in {"NYFED_SOFR", "NYFED_EFFR"} for source in references):
            from app.adapters.nyfed_rates import funding_context
            result["funding_context"] = funding_context(references)
        if self.documents:
            from app.schemas.evidence import DocumentSourceSnapshot
            result["document_sources"] = []
            for source in self.documents:
                try:
                    snapshot = DocumentSourceSnapshot.model_validate(source.snapshot())
                except Exception:
                    snapshot = DocumentSourceSnapshot(source=source.source, source_url=source.source_url,
                        state="UNAVAILABLE", reason_codes=["DOCUMENT_CACHE_UNAVAILABLE"])
                result["document_sources"].append(snapshot.model_dump(mode="json"))
        if self.auctions:
            from app.schemas.auction_evidence import AuctionContext
            try:
                result["auction_context"] = AuctionContext.model_validate(self.auctions.snapshot()).model_dump(mode="json")
            except Exception:
                result["auction_context"] = AuctionContext(reason_codes=["AUCTION_CACHE_UNAVAILABLE"]).model_dump(mode="json")
        return result

    def refresh_documents_if_due(self) -> None:
        failed = False
        for source in self.documents:
            try:
                source.refresh_if_due()
            except Exception:
                logger.exception("Optional official document refresh failed")
                failed = True
        if failed:
            raise RuntimeError("DOCUMENT_REFRESH_FAILED")

    def refresh_if_due(self) -> dict:
        for source in [self.published_macro, *self.references, *([self.auctions] if self.auctions else [])]:
            try:
                source.refresh_if_due()
            except Exception:
                # One source/storage failure must not starve other optional feeds.
                logger.exception("Optional official context refresh failed")
        return self.snapshot()
