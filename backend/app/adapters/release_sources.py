"""Optional official release facts/notices. No consensus or trading authority.

Public URLs never contain credentials. Requests run only on the optional worker,
with the existing persistent cooldown, size cap, timeout and revision ledger.
"""
import hashlib
import json
import re
from datetime import UTC, date, datetime, timedelta
from email.utils import parsedate_to_datetime
from io import BytesIO
from math import isfinite
from urllib.parse import urlencode, urlparse
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from app.adapters.official_context import _CachedReference, _observation, fetch_reference

DOL_URL = "https://www.dol.gov/ui/data.pdf"
BEA_RSS = "https://apps.bea.gov/rss/rss.xml"
FRED_URL = "https://api.stlouisfed.org/fred/series/observations"


def fetch_claims(url):
    return fetch_reference(url, accept="application/pdf")


def fetch_bea_notice(url):
    return fetch_reference(url, accept="application/rss+xml,text/xml,application/xml")


def parse_claims_text(text, now):
    if len(text) > 150000:
        raise ValueError("CLAIMS_TEXT_EXCESSIVE")
    text = re.sub(r"\s+", " ", text)
    header = re.search(r"EMBARGOED UNTIL (\d{1,2}):(\d{2}) A\.M\. \(Eastern\) \w+, (\w+ \d{1,2}, \d{4})", text)
    if not header or "UNEMPLOYMENT INSURANCE WEEKLY CLAIMS" not in text:
        raise ValueError("CLAIMS_RELEASE_HEADER_INVALID")
    release = datetime.strptime(header[3], "%B %d, %Y").replace(hour=int(header[1]), minute=int(header[2]), tzinfo=ZoneInfo("America/New_York")).astimezone(UTC)
    if release > now:
        raise ValueError("CLAIMS_RELEASE_NOT_YET_PUBLIC")
    initial = re.search(r"In the week ending (\w+ \d{1,2}), the advance figure for seasonally adjusted initial claims was ([\d,]+)", text)
    continuing = re.search(r"advance number for seasonally adjusted insured unemployment during the week ending (\w+ \d{1,2}) was ([\d,]+)", text)
    if not initial or not continuing:
        raise ValueError("CLAIMS_FIELDS_CHANGED")
    observations = []
    for match, series, label in ((initial, "INITIAL_CLAIMS_SA", "Initial claims, seasonally adjusted"),
                                  (continuing, "CONTINUING_CLAIMS_SA", "Continuing claims, seasonally adjusted")):
        period = datetime.strptime(f"{match[1]} {release.year}", "%B %d %Y").date()
        if period > release.date():
            period = period.replace(year=period.year-1)
        value = int(match[2].replace(",", ""))
        if not 0 < value < 50000000 or not 0 <= (release.date()-period).days <= 14:
            raise ValueError("CLAIMS_PERIOD_OR_VALUE_INVALID")
        observation = _observation(series, label, period.isoformat(), value, "COUNT")
        observation["release_time_utc"] = release.isoformat()
        observations.append(observation)
    revision = re.search(r"previous week's level was revised (?:up|down) by [\d,]+ from ([\d,]+) to ([\d,]+)", text)
    if revision:
        observations[0].update(previous_original_value=int(revision[1].replace(",", "")), previous_revised_value=int(revision[2].replace(",", "")))
    return observations


class DOLClaimsAdapter(_CachedReference):
    source = "DOL_WEEKLY_CLAIMS"
    kind = "OFFICIAL_RELEASE_FACT_REVISABLE_NOT_CONSENSUS"
    cadence = "WEEKLY_RELEASE_15_MINUTE_CACHE_CHECK"
    max_age_days = 21
    ttl = timedelta(minutes=15)
    documentation_url = DOL_URL

    def __init__(self, path, *, fetch=fetch_claims):
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return DOL_URL

    def parse(self, raw, now):
        from pypdf import PdfReader
        if not raw.startswith(b"%PDF-"):
            raise ValueError("CLAIMS_NOT_PDF")
        reader = PdfReader(BytesIO(raw), strict=True)
        if reader.is_encrypted or not 1 <= len(reader.pages) <= 20:
            raise ValueError("CLAIMS_PDF_UNSUPPORTED")
        text = " ".join(page.extract_text() or "" for page in reader.pages[:2])
        return parse_claims_text(text, now), []


class BEAReleaseAdapter(_CachedReference):
    source = "BEA_RELEASE_NOTICES"
    kind = "OFFICIAL_RELEASE_DISCOVERY_NOT_ACTUAL_OR_CONSENSUS"
    cadence = "ISSUER_RSS_30_MINUTE_CACHE_CHECK"
    max_age_days = 90
    ttl = timedelta(minutes=30)
    documentation_url = "https://www.bea.gov/resources/for-developers"

    def __init__(self, path, *, fetch=fetch_bea_notice):
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return BEA_RSS

    def parse(self, raw, now):
        if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():
            raise ValueError("RSS_ENTITY_DECLARATION_REJECTED")
        root = ET.fromstring(raw)
        if root.findtext("channel/title") != "U.S. Bureau of Economic Analysis":
            raise ValueError("BEA_RSS_IDENTITY_CHANGED")
        items = root.findall("channel/item")
        if len(items) > 100:
            raise ValueError("BEA_RSS_EXCESSIVE_ITEMS")
        observations = []
        for item in items:
            title, url = item.findtext("title"), (item.findtext("link") or "").strip()
            if url.startswith("www.bea.gov/"):
                url = "https://" + url
            if not title or not url or urlparse(url).scheme != "https" or urlparse(url).hostname not in {"www.bea.gov", "bea.gov", "apps.bea.gov"}:
                raise ValueError("BEA_NOTICE_IDENTITY_INVALID")
            release = parsedate_to_datetime(item.findtext("pubDate") or "")
            if release.tzinfo is None or release > now:
                raise ValueError("BEA_RELEASE_TIME_INVALID")
            row = _observation("BEA_"+hashlib.sha256(url.encode()).hexdigest()[:16], title, release.date().isoformat(), 1, "RELEASE_NOTICE_NOT_ECONOMIC_ACTUAL")
            row.update(release_time_utc=release.astimezone(UTC).isoformat(), release_url=url)
            observations.append(row)
        return observations, []


class FredVintageAdapter(_CachedReference):
    source = "FRED_ALFRED"
    kind = "DAILY_REAL_YIELD_DATE_VINTAGE_NOT_INTRADAY"
    cadence = "DAILY_REFERENCE_6_HOUR_CACHE_CHECK"
    max_age_days = 10
    documentation_url = "https://fred.stlouisfed.org/docs/api/fred/realtime_period.html"

    def __init__(self, path, *, api_key=None, fetch=fetch_reference):
        self._api_key, self._transport = api_key, fetch
        super().__init__(path, fetch=self._authenticated_fetch)

    def url(self, now):
        return FRED_URL+"?"+urlencode({"series_id": "DFII10", "file_type": "json", "realtime_start": now.date().isoformat(),
            "realtime_end": now.date().isoformat(), "observation_start": (now.date()-timedelta(days=90)).isoformat(),
            "limit": 90, "sort_order": "desc"})

    def _authenticated_fetch(self, public_url):
        return self._transport(public_url+"&"+urlencode({"api_key": self._api_key}))

    def snapshot(self, *, now=None):
        if not self._api_key:
            return {"source": self.source, "kind": self.kind, "cadence": self.cadence, "source_url": self.documentation_url,
                    "documentation_url": self.documentation_url, "state": "NOT_CONFIGURED", "observations": [],
                    "retrieved_at_utc": None, "reason_codes": ["SERVER_SIDE_FRED_API_KEY_REQUIRED", "NOT_AN_INTRADAY_SOURCE"]}
        return super().snapshot(now=now)

    def refresh_if_due(self, *, now=None):
        if not self._api_key:
            return self.snapshot(now=now)
        return super().refresh_if_due(now=now)

    def parse(self, raw, now):
        payload = json.loads(raw)
        vintage = now.date().isoformat()
        if payload.get("realtime_start") != vintage or payload.get("realtime_end") != vintage or not isinstance(payload.get("observations"), list) or len(payload["observations"]) > 90:
            raise ValueError("FRED_VINTAGE_CONTRACT_INVALID")
        result, missing = [], []
        for item in payload["observations"]:
            period = date.fromisoformat(item["date"])
            if period > now.date() or item.get("realtime_start") != vintage or item.get("realtime_end") != vintage:
                raise ValueError("FRED_FUTURE_OR_VINTAGE_MISMATCH")
            if item["value"] == ".":
                missing.append(item["date"])
                continue
            value = float(item["value"])
            if not isfinite(value) or not -20 <= value <= 100:
                raise ValueError("FRED_YIELD_VALUE_INVALID")
            row = _observation("DFII10", "10-year inflation-indexed Treasury yield (date vintage)", item["date"], value, "PERCENT_PER_ANNUM")
            row["vintage_as_of"] = vintage
            result.append(row)
        return result, missing


def claims_release_fact(event, snapshot, *, now):
    if event.title.casefold() not in {"unemployment claims", "initial jobless claims", "initial unemployment claims"}:
        return None
    item = next((r for r in snapshot.get("observations", []) if r["series_id"] == "INITIAL_CLAIMS_SA"), None)
    release = datetime.fromisoformat(item["release_time_utc"]) if item else None
    known = datetime.fromisoformat(item["known_at_utc"]) if item and item.get("known_at_utc") else None
    valid = bool(item and snapshot.get("state") == "READY" and release and known and abs((release-event.event_time_utc).total_seconds()) <= 60 and release <= known <= now)
    return {"source": DOLClaimsAdapter.source, "source_url": DOL_URL, "methodology_url": DOL_URL,
            "state": "PUBLISHED_REFERENCE" if valid else "AWAITING_VERIFIED_PERIOD", "period": item["period"] if item else "UNKNOWN",
            "actual": item["value"] if valid else None, "consensus": None, "units": "COUNT",
            "previous_period_value": item.get("previous_revised_value") if valid else None,
            "known_at_utc": item["known_at_utc"] if valid else None, "release_time_utc": release.isoformat() if valid else None,
            "retrieved_at_utc": snapshot.get("retrieved_at_utc"), "distinct_values_observed": item.get("distinct_values_observed", 1) if valid else 0,
            "earlier_observed_values": item.get("earlier_observed_values", []) if valid else [],
            "reason_codes": ["OFFICIAL_INITIAL_CLAIMS_COUNT_NOT_CONSENSUS", "FIRST_OBSERVED_VINTAGES_ONLY", "NOT_A_TRADING_TRIGGER"]}
