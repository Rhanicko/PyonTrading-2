"""SOFR/EFFR published funding references, never live Treasury yields or votes."""
import json
import re
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.adapters.official_context import MAX_BYTES, _CachedReference, _observation

URLS = {"SOFR": "https://markets.newyorkfed.org/api/rates/secured/sofr/last/3.json",
        "EFFR": "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/3.json"}
DOCS = "https://markets.newyorkfed.org/static/docs/markets-api.html"
TERMS = "https://www.newyorkfed.org/privacy/termsofuse"
REFERENCE_NOTICE = ("The SOFR and EFFR data are subject to the Terms of Use posted at newyorkfed.org. "
    "The New York Fed is not responsible for publication of the SOFR and EFFR data by PyonTrading, "
    "does not endorse any particular republication, and has no liability for your use.")


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("NYFED_REDIRECT_REJECTED")


def fetch_rate(url):
    if url not in URLS.values():
        raise ValueError("NYFED_URL_NOT_ALLOWED")
    request = Request(url, headers={"User-Agent": "PyonTrading2/research", "Accept": "application/json"})
    with build_opener(_NoRedirect()).open(request, timeout=8) as response:
        if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise ValueError("NYFED_CONTENT_TYPE_INVALID")
        raw = response.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("NYFED_RESPONSE_TOO_LARGE")
    return raw


class NYFedRateAdapter(_CachedReference):
    kind = "OVERNIGHT_FUNDING_REFERENCE_NOT_LIVE_YIELD"
    cadence = "BUSINESS_DAY_EFFECTIVE_DATE_NOT_PUBLICATION_TIME"
    documentation_url = DOCS
    max_age_days = 7
    ttl = timedelta(hours=1)
    parser_version = "nyfed-refrates-percentRate-v1"

    def __init__(self, database_path, *, rate, fetch=fetch_rate):
        if rate not in URLS:
            raise ValueError("NYFED_RATE_NOT_ALLOWED")
        self.rate, self.source = rate, "NYFED_" + rate
        super().__init__(database_path, fetch=fetch)

    def url(self, now):
        return URLS[self.rate]

    def parse(self, raw, now):
        try:
            payload = json.loads(raw)
            rows = payload["refRates"]
            if not isinstance(rows, list) or not 1 <= len(rows) <= 3:
                raise ValueError("NYFED_ROWS_EMPTY_OR_EXCESSIVE")
            observations, dates = [], set()
            for row in rows:
                period = row["effectiveDate"]
                if (not isinstance(period, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", period)
                        or date.fromisoformat(period) > now.date() or period in dates or row["type"] != self.rate):
                    raise ValueError("NYFED_SERIES_OR_DATE_INVALID")
                dates.add(period)
                if isinstance(row["percentRate"], bool):
                    raise ValueError("NYFED_RATE_INVALID")
                value = Decimal(str(row["percentRate"]))
                revision = row["revisionIndicator"]
                if not value.is_finite() or not -10 <= value <= 100 or revision not in {"", "Y"}:
                    raise ValueError("NYFED_RATE_OR_REVISION_INVALID")
                observation = _observation(self.rate, f"{self.rate} overnight reference rate", period, float(value), "PERCENT_PER_ANNUM")
                observation.update(revision_indicated=revision == "Y", revision_indicator=revision,
                    effective_date=period, data_class="PUBLISHED_REFERENCE", upstream_origin="FEDERAL_RESERVE_BANK_OF_NEW_YORK",
                    attribution=f"© {now.year} Federal Reserve Bank of New York. Content from the New York Fed subject to the Terms of Use at newyorkfed.org.",
                    reference_rate_disclaimer=REFERENCE_NOTICE, terms_url=TERMS)
                observations.append(observation)
            return observations, False
        except (KeyError, TypeError, InvalidOperation) as error:
            raise ValueError("NYFED_RATE_RESPONSE_INVALID") from error


def funding_context(references, *, now=None):
    now = now or datetime.now(UTC)
    base = {"state": "UNAVAILABLE", "data_class": "DERIVED_REFERENCE", "signal_authority": False,
        "effective_date": None, "previous_effective_date": None, "sofr_percent": None, "effr_percent": None,
        "spread_basis_points": None, "sofr_change_basis_points": None, "effr_change_basis_points": None,
        "observed_at_utc": now.isoformat(), "sources": [], "reason_codes": ["OVERNIGHT_RATES_NOT_REAL_YIELDS_OR_POLICY_PROBABILITIES"],
        "attribution": f"© {now.year} Federal Reserve Bank of New York. Content from the New York Fed subject to the Terms of Use at newyorkfed.org.",
        "terms_url": TERMS, "reference_rate_disclaimer": REFERENCE_NOTICE,
        "calculation_author": "PyonTrading; spread/changes are derived, not New York Fed forecasts"}
    selected = []
    try:
        for rate in ("SOFR", "EFFR"):
            matches = [source for source in references if source.get("source") == "NYFED_"+rate]
            if len(matches) != 1:
                return {**base, "reason_codes": [*base["reason_codes"], "FUNDING_SOURCE_MISSING_OR_DUPLICATE"]}
            source = matches[0]
            base["sources"].append({key: source.get(key) for key in ("source", "source_url", "state", "retrieved_at_utc")})
            retrieved = datetime.fromisoformat(source["retrieved_at_utc"]) if source.get("retrieved_at_utc") else None
            if source.get("state") != "READY" or not retrieved or retrieved.utcoffset() is None or not timedelta(0) <= now-retrieved <= timedelta(hours=1):
                return {**base, "state": "DELAYED", "reason_codes": [*base["reason_codes"], "FUNDING_SOURCE_NOT_FRESH"]}
            points = {}
            for row in source["observations"]:
                period = date.fromisoformat(row["period"])
                known = datetime.fromisoformat(row["known_at_utc"])
                if (row["series_id"] != rate or row["units"] != "PERCENT_PER_ANNUM" or period > now.date()
                        or period in points or isinstance(row["value"], bool) or known.utcoffset() is None or not known <= retrieved <= now):
                    raise ValueError("FUNDING_OBSERVATION_INVALID")
                value = Decimal(str(row["value"]))
                if not value.is_finite() or not -10 <= value <= 100:
                    raise ValueError("FUNDING_VALUE_INVALID")
                points[period] = value
            selected.append(points)
        common = sorted(selected[0].keys() & selected[1].keys())
        if not common:
            return {**base, "reason_codes": [*base["reason_codes"], "MATCHED_EFFECTIVE_DATE_REQUIRED"]}
        last = common[-1]
        if (now.date()-last).days > 7:
            return {**base, "state": "DELAYED", "reason_codes": [*base["reason_codes"], "FUNDING_EFFECTIVE_DATE_OLD"]}
        base.update(state="REFERENCE_ONLY", effective_date=last.isoformat(), sofr_percent=float(selected[0][last]),
                    effr_percent=float(selected[1][last]), spread_basis_points=float((selected[0][last]-selected[1][last])*100))
        if any(max(points) != last for points in selected):
            base["reason_codes"].append("COMMON_DATE_OLDER_THAN_LATEST_SOURCE")
        if len(common) >= 2 and (last-common[-2]).days <= 7:
            previous = common[-2]
            base.update(previous_effective_date=previous.isoformat(),
                sofr_change_basis_points=float((selected[0][last]-selected[0][previous])*100),
                effr_change_basis_points=float((selected[1][last]-selected[1][previous])*100))
        return base
    except (KeyError, TypeError, ValueError, InvalidOperation, OverflowError):
        return {**base, "reason_codes": [*base["reason_codes"], "FUNDING_CONTRACT_INVALID"]}
