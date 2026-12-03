"""Philadelphia Fed MBOS published reference facts, not an instant news wire.

CSV contract and revision method verified 2026-11-19; see FREE_OFFICIAL_SOURCES.
Never supplies consensus, original release timestamps or signal authority.
"""
import csv
from datetime import date, datetime, timedelta
from io import StringIO
from math import isfinite

from app.adapters.official_context import _CachedReference, _observation

URL = "https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/MBOS/Historical-Data/Diffusion-Indexes/bos_dif.csv?sc_lang=en"
DOCUMENTATION = "https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-methodology"


class ManufacturingOutlookAdapter(_CachedReference):
    source = "PHILADELPHIA_FED_MBOS"
    kind = "PUBLISHED_SURVEY_REVISABLE_NOT_RELEASE_WIRE"
    cadence = "MONTHLY_PUBLISHED_15_MINUTE_CACHE_CHECK"
    max_age_days = 62
    ttl = timedelta(minutes=15)
    documentation_url = DOCUMENTATION

    def url(self, now):
        return URL

    def parse(self, raw: bytes, now: datetime):
        reader = csv.DictReader(StringIO(raw.decode("utf-8-sig")))
        series = {"GAC": "Current general activity", "NOC": "Current new orders", "PPC": "Current prices paid"}
        if not {"DATE", *series}.issubset(reader.fieldnames or []):
            raise ValueError("MBOS_COLUMNS_CHANGED")
        records, periods, missing = [], set(), []
        for index, row in enumerate(reader):
            if index >= 2000:
                raise ValueError("MBOS_EXCESSIVE_ROWS")
            month, year = row["DATE"].strip().split("-")
            # The official history starts May 1968. Avoid strptime's 2068 pivot.
            year_number = int(year) + (1900 if int(year) >= 68 else 2000)
            period = date(year_number, datetime.strptime(month, "%b").month, 1)
            if period > now.date() or period in periods:
                raise ValueError("MBOS_FUTURE_OR_DUPLICATE_PERIOD")
            periods.add(period)
            for key, label in series.items():
                text = row[key].strip()
                if text in {"", "NA", "N/A", "-"}:
                    missing.append(f"{key}:{period}")
                    continue
                value = float(text)
                if not isfinite(value) or not -100 <= value <= 100:
                    raise ValueError("MBOS_DIFFUSION_INDEX_INVALID")
                records.append(_observation(key, label, period.isoformat(), value, "SEASONALLY_ADJUSTED_DIFFUSION_INDEX"))
        latest_periods = set(sorted(periods)[-24:])
        return [item for item in records if date.fromisoformat(item["period"]) in latest_periods], missing


def release_fact(event, snapshot: dict, *, now: datetime) -> dict | None:
    if event.title.casefold() not in {"philly fed manufacturing index", "philadelphia fed manufacturing index"}:
        return None
    period = event.event_time_utc.strftime("%Y-%m-01")
    facts = [item for item in snapshot.get("observations", []) if item["series_id"] == "GAC"]
    actual = next((item for item in facts if item["period"] == period), None)
    # A newer public file cannot be applied to an earlier simulated review.
    available = actual and now >= event.event_time_utc and snapshot.get("state") == "READY" and datetime.fromisoformat(actual["known_at_utc"]) <= now
    previous = max((item for item in facts if item["period"] < period), key=lambda item: item["period"], default=None)
    return {"source": ManufacturingOutlookAdapter.source, "source_url": URL, "methodology_url": DOCUMENTATION,
        "state": "PUBLISHED_REFERENCE" if available else "AWAITING_VERIFIED_PERIOD", "period": period,
        "actual": actual["value"] if available else None, "consensus": None,
        "previous_period_value": previous["value"] if previous and available else None,
        "units": "SEASONALLY_ADJUSTED_DIFFUSION_INDEX", "known_at_utc": actual.get("known_at_utc") if available else None,
        "release_time_utc": None, "retrieved_at_utc": snapshot.get("retrieved_at_utc"),
        "distinct_values_observed": actual.get("distinct_values_observed", 1) if available else 0,
        "earlier_observed_values": actual.get("earlier_observed_values", []) if available else [],
        "reason_codes": ["CURRENT_REVISABLE_FILE_NOT_ORIGINAL_RELEASE_VINTAGE", "CONSENSUS_NOT_SUPPLIED_BY_OFFICIAL_SOURCE", "NOT_A_TRADING_TRIGGER"]}
