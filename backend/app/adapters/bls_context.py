"""Reviewed BLS v1 monthly levels. Not original releases or consensus."""
import json
import re
from datetime import UTC, date, datetime
from decimal import Decimal
from urllib.request import HTTPRedirectHandler, Request, build_opener

from app.adapters.official_context import MAX_BYTES, _CachedReference, _observation

BLS_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
# BLS CPI item/adjustment definitions, CES total nonfarm, CPS unemployment rate.
SERIES = {
    "CUSR0000SA0": ("CPI all items, seasonally adjusted", "INDEX_1982_84_100_SA", 100_000),
    "CUSR0000SA0L1E": ("CPI less food and energy, seasonally adjusted", "INDEX_1982_84_100_SA", 100_000),
    "CES0000000001": ("Total nonfarm employees, seasonally adjusted", "THOUSANDS_OF_EMPLOYEES_SA", 1_000_000),
    "LNS14000000": ("Civilian unemployment rate, seasonally adjusted", "PERCENT_SA", 100),
}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("BLS_REDIRECT_REJECTED")


def fetch_bls_context(url):
    if url != BLS_URL:
        raise ValueError("BLS_URL_NOT_ALLOWED")
    year = datetime.now(UTC).year
    body = json.dumps({"seriesid": list(SERIES), "startyear": str(year-1), "endyear": str(year)}).encode()
    request = Request(url, data=body, headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "PyonTrading2/research"})
    with build_opener(_NoRedirect()).open(request, timeout=8) as response:
        if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            raise ValueError("BLS_CONTENT_TYPE_INVALID")
        raw = response.read(MAX_BYTES+1)
    if len(raw) > MAX_BYTES:
        raise ValueError("BLS_RESPONSE_TOO_LARGE")
    return raw


class BLSMacroAdapter(_CachedReference):
    source = "BLS_REVIEWED_MONTHLY_SERIES"
    kind = "OFFICIAL_MONTHLY_LEVELS_NOT_ORIGINAL_RELEASES_OR_SURPRISES"
    cadence = "MONTHLY_REVISABLE_6_HOUR_CACHE_CHECK_ONE_BATCH"
    documentation_url = "https://www.bls.gov/developers/api_faqs.htm"
    max_age_days = 100
    parser_version = "bls-reviewed-four-series-v1"

    def __init__(self, path, *, fetch=fetch_bls_context):
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return BLS_URL

    def parse(self, raw, now):
        try:
            payload = json.loads(raw)
            rows = payload["Results"]["series"]
            if (payload["status"] != "REQUEST_SUCCEEDED" or len(rows) != len(SERIES)
                    or {r["seriesID"] for r in rows} != SERIES.keys()):
                raise ValueError("BLS_SERIES_OR_STATUS_INVALID")
            result, missing, identities = [], False, set()
            for row in rows:
                code = row["seriesID"]
                label, units, maximum = SERIES[code]
                if not isinstance(row["data"], list) or not 1 <= len(row["data"]) <= 26:
                    raise ValueError("BLS_ROWS_EMPTY_OR_EXCESSIVE")
                accepted = 0
                for point in row["data"]:
                    if not re.fullmatch(r"\d{4}", str(point["year"])) or not re.fullmatch(r"M(?:0[1-9]|1[0-3])", point["period"]):
                        raise ValueError("BLS_MONTH_INVALID")
                    if point["period"] == "M13":
                        missing = True
                        continue
                    period = date(int(point["year"]), int(point["period"][1:]), 1)
                    if period >= now.date().replace(day=1):
                        raise ValueError("BLS_UNFINISHED_MONTH")
                    if period.year < now.year-1:
                        continue
                    identity = code, period
                    if identity in identities:
                        raise ValueError("BLS_DUPLICATE_PERIOD")
                    identities.add(identity)
                    value = point["value"]
                    if value in ("-", "", "."):
                        missing = True
                        continue
                    if not isinstance(value, str) or not re.fullmatch(r"\d+(?:\.\d+)?", value):
                        raise ValueError("BLS_VALUE_INVALID")
                    numeric = Decimal(value)
                    if not 0 <= numeric <= maximum:
                        raise ValueError("BLS_VALUE_OUT_OF_RANGE")
                    footnotes = point.get("footnotes", [])
                    if not isinstance(footnotes, list) or len(footnotes) > 5 or any(not isinstance(note, dict) for note in footnotes):
                        raise ValueError("BLS_FOOTNOTES_INVALID")
                    observation = _observation(code, label, period.isoformat(), float(numeric), units)
                    observation.update(data_class="PUBLISHED_REFERENCE", upstream_origin="BUREAU_OF_LABOR_STATISTICS",
                        seasonal_adjustment="SEASONALLY_ADJUSTED", measurement="LEVEL_NOT_MONTHLY_CHANGE",
                        footnotes=[{"code": str(note.get("code", ""))[:20], "text": str(note.get("text", ""))[:300]} for note in footnotes if note])
                    result.append(observation)
                    accepted += 1
                if not accepted:
                    raise ValueError("BLS_SERIES_WITHOUT_USABLE_MONTHS")
            return result, missing
        except (KeyError, TypeError) as error:
            raise ValueError("BLS_RESPONSE_CONTRACT_INVALID") from error
