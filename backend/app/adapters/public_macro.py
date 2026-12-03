"""BLS v1 published CPI observations. Not a release-time/consensus feed.

Contract: https://www.bls.gov/developers/api_python.htm (v1 sample).
Limits: https://www.bls.gov/developers/api_faqs.htm. One bounded request/6h,
persistent cooldown, no inline retries and no credentials.
"""
from __future__ import annotations

import json
from app.storage.connection import transaction
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from math import isfinite
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from app.storage.database import initialize_database, read_calendar_cache

BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
CACHE_KEY = "BLS_PUBLISHED_CPI_V1"  # gitleaks:allow -- Public cache identifier, not a credential.
TTL = timedelta(hours=6)
PARSER_VERSION = "bls-monthly-published-v2"


def fetch_bls() -> dict:
    year = datetime.now(UTC).year
    body = json.dumps({"seriesid": ["CUUR0000SA0"], "startyear": str(year - 1), "endyear": str(year)}).encode()
    request = Request(BLS_URL, data=body, headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "PyonTrading2/research"})
    with urlopen(request, timeout=8) as response:
        raw = response.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("BLS_RESPONSE_TOO_LARGE")
    return json.loads(raw)


class PublicMacroAdapter:
    def __init__(self, database_path: Path, *, fetch=fetch_bls) -> None:
        self.database_path = database_path
        self.fetch = fetch
        self._lock = Lock()

    @staticmethod
    def _valid_cache(result) -> bool:
        """Treat unversioned/corrupt payloads as unavailable, never as facts."""
        try:
            if not isinstance(result, dict) or result.get("parser_version") != PARSER_VERSION:
                return False
            if not isinstance(result["observations"], list) or not isinstance(result["reason_codes"], list):
                return False
            for key in ("next_attempt_utc", "retrieved_at_utc"):
                if result.get(key) is not None and datetime.fromisoformat(result[key]).tzinfo is None:
                    return False
            for item in result["observations"]:
                if item["series_id"] != "CUUR0000SA0" or not isfinite(item["value"]) or item["value"] <= 0:
                    return False
                if not isinstance(item["period"], str) or not item.get("units"):
                    return False
            return bool(result.get("next_attempt_utc")) and all(isinstance(reason, str) for reason in result["reason_codes"])
        except (KeyError, ValueError, TypeError, OverflowError):
            return False

    def snapshot(self, *, now: datetime | None = None) -> dict:
        now = now or datetime.now(UTC)
        cache = read_calendar_cache(self.database_path, CACHE_KEY)
        if not cache or not self._valid_cache(cache[1]):
            return {"source": "BLS_PUBLIC_API_V1", "source_url": BLS_URL, "kind": "PUBLISHED_MACRO_NOT_TICK", "state": "UNAVAILABLE", "observations": [], "retrieved_at_utc": None, "reason_codes": ["PUBLIC_MACRO_CACHE_INVALID" if cache else "PUBLIC_MACRO_REFRESH_PENDING"]}
        result = dict(cache[1])
        retrieved = result.get("retrieved_at_utc")
        if result["observations"] and (result.get("fetch_status") != "SUCCESS" or not retrieved or now - datetime.fromisoformat(retrieved) >= TTL):
            result.update(state="DELAYED", reason_codes=[*result["reason_codes"], "PUBLISHED_DATA_CACHE_DELAYED"])
        return result

    def refresh_if_due(self, *, now: datetime | None = None) -> dict:
        now = now or datetime.now(UTC)
        with self._lock:
            cache = read_calendar_cache(self.database_path, CACHE_KEY)
            if cache and not self._valid_cache(cache[1]):
                cache = None
            if cache and now < datetime.fromisoformat(cache[1]["next_attempt_utc"]):
                reasons = cache[1].get("reason_codes", [])
                provider_backoff = any(reason == "RATE_LIMITED" or reason.startswith("PUBLIC_MACRO_HTTP_") for reason in reasons)
                if provider_backoff or cache[1].get("parser_version") == PARSER_VERSION:
                    return self.snapshot(now=now)
            previous = cache[1] if cache else {}
            result = {"source": "BLS_PUBLIC_API_V1", "source_url": BLS_URL, "kind": "PUBLISHED_MACRO_NOT_TICK", "state": "UNAVAILABLE", "observations": previous.get("observations", []), "retrieved_at_utc": previous.get("retrieved_at_utc"), "fetch_status": "SOURCE_ERROR", "reason_codes": [], "next_attempt_utc": (now + TTL).isoformat(), "parser_version": PARSER_VERSION}
            try:
                payload = self.fetch()
                if payload.get("status") != "REQUEST_SUCCEEDED":
                    raise ValueError("BLS_REQUEST_NOT_SUCCESSFUL")
                observations = []
                missing_periods = []
                for series in payload["Results"]["series"]:
                    if series["seriesID"] != "CUUR0000SA0":
                        raise ValueError("BLS_UNEXPECTED_SERIES")
                    for item in series["data"]:
                        period, year = item["period"], int(item["year"])
                        if period == "M13":
                            continue
                        if period not in {f"M{month:02d}" for month in range(1, 13)} or not 1900 <= year <= now.year:
                            raise ValueError("BLS_PERIOD_INVALID")
                        if item["value"] == "-":
                            missing_periods.append(f"{year}-{period}")
                            continue
                        value = float(item["value"])
                        if not isfinite(value) or value <= 0:
                            raise ValueError("BLS_VALUE_INVALID")
                        observations.append({"series_id": series["seriesID"], "period": f"{year}-{period}", "value": value, "units": "CPI_INDEX_1982_1984_100_NOT_SEASONALLY_ADJUSTED", "retrieved_at_utc": now.isoformat(), "release_time_utc": None, "footnotes": item.get("footnotes", [])})
                if not observations:
                    raise ValueError("BLS_OBSERVATIONS_EMPTY")
                result.update(state="READY", observations=observations, retrieved_at_utc=now.isoformat(), fetch_status="SUCCESS", reason_codes=["PUBLISHED_OBSERVATIONS_NOT_RELEASE_SURPRISE", "FIRST_OBSERVED_NOT_ORIGINAL_RELEASE_TIME", "NOT_A_TRADING_TRIGGER"])
                result["missing_periods"] = missing_periods
                if missing_periods:
                    result["reason_codes"].append("MISSING_PERIODS_NOT_FILLED")
            except HTTPError as error:
                result["reason_codes"] = ["RATE_LIMITED" if error.code == 429 else f"PUBLIC_MACRO_HTTP_{error.code}"]
                if error.code in {429, 503}:
                    retry = error.headers.get("Retry-After", "") if error.headers else ""
                    try:
                        retry_time = now + timedelta(seconds=int(retry)) if retry.isdigit() else parsedate_to_datetime(retry)
                        result["next_attempt_utc"] = max(now + TTL, retry_time).isoformat()
                    except (ValueError, TypeError, OverflowError):
                        pass
            except Exception as error:
                result["reason_codes"] = ["PUBLIC_MACRO_REFRESH_FAILED", type(error).__name__]
            initialize_database(self.database_path)
            with transaction(self.database_path) as db:
                for item in result["observations"] if result["fetch_status"] == "SUCCESS" else []:
                    db.execute("INSERT OR IGNORE INTO intelligence_macro_vintages VALUES (?, ?, ?, ?, ?, ?)", ("BLS_PUBLIC_API_V1", item["series_id"], item["period"], item["value"], now.isoformat(), json.dumps(item, sort_keys=True)))
                db.execute("INSERT INTO calendar_cache VALUES (?, ?, ?) ON CONFLICT(provider) DO UPDATE SET fetched_at_utc=excluded.fetched_at_utc, payload_json=excluded.payload_json", (CACHE_KEY, now.isoformat(), json.dumps(result, sort_keys=True, allow_nan=False)))
            return self.snapshot(now=now)
