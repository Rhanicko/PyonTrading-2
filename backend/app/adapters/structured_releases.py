"""Official revisable numeric references; never original-vintage consensus."""
import json
import re
from datetime import date, datetime
from math import isfinite
from urllib.parse import urlencode

from app.adapters.census_bulk import read_census_sections
from app.adapters.official_context import _CachedReference, _observation, fetch_reference

CENSUS_BULK = "https://www.census.gov/econ_getzippedfile/?programCode=RESCONST"


def fetch_census_bulk(url):
    return fetch_reference(url, accept="application/zip,application/octet-stream")


class CensusConstructionAdapter(_CachedReference):
    source = "CENSUS_RESIDENTIAL_CONSTRUCTION"
    kind = "OFFICIAL_MONTHLY_REVISABLE_REFERENCE_NOT_RELEASE_WIRE"
    cadence = "MONTHLY_BULK_6_HOUR_CACHE_CHECK"
    max_age_days = 100
    documentation_url = "https://www.census.gov/econ_datasets/"

    def __init__(self, path, *, fetch=fetch_census_bulk):
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return CENSUS_BULK

    def parse(self, raw, now):
        sections = read_census_sections(raw, "RESCONST")
        categories = {r["cat_idx"]: r["cat_code"] for r in sections.get("CATEGORIES", [])}
        types = {r["dt_idx"]: r for r in sections.get("DATA TYPES", [])}
        geos = {r["geo_idx"]: r["geo_code"] for r in sections.get("GEO LEVELS", [])}
        periods = {r["per_idx"]: datetime.strptime(r["per_name"], "%b-%Y").date() for r in sections.get("TIME PERIODS", [])}
        result = []
        for row in sections.get("DATA", []):
            category, typ = categories.get(row["cat_idx"]), types.get(row["dt_idx"], {})
            if category not in {"APERMITS", "ASTARTS"} or typ.get("dt_code") != "TOTAL" or row["et_idx"] != "0" or geos.get(row["geo_idx"]) != "US" or row["is_adj"] != "1":
                continue
            if typ.get("dt_unit") != "K":
                raise ValueError("CENSUS_UNITS_CHANGED")
            period = periods[row["per_idx"]]
            if period >= now.date().replace(day=1) or (now.date()-period).days > 730:
                continue
            if row["val"] in {"NA", "N", "(NA)"}:
                continue
            value = float(row["val"])
            if not isfinite(value) or not 0 <= value <= 100000:
                raise ValueError("CENSUS_VALUE_INVALID")
            observation = _observation(category+"_TOTAL_SAAR", "US total annualized " + ("building permits" if category == "APERMITS" else "housing starts"), period.isoformat(), value, "THOUSANDS_OF_UNITS_SAAR")
            observation["release_time_utc"] = None
            result.append(observation)
        return result, []


class BEAGDPAdapter(_CachedReference):
    source = "BEA_NIPA_GDP"
    kind = "OFFICIAL_QUARTERLY_CURRENT_FILE_ACTUAL_NOT_ORIGINAL_RELEASE_VINTAGE"
    cadence = "QUARTERLY_REVISED_6_HOUR_CACHE_CHECK"
    max_age_days = 240
    documentation_url = "https://apps.bea.gov/API/docs/index.htm"

    def __init__(self, path, *, api_key=None, fetch=fetch_reference):
        self._api_key, self._transport = api_key, fetch
        super().__init__(path, fetch=self._authenticated_fetch)

    def url(self, now):
        return "https://apps.bea.gov/api/data/?"+urlencode({"method": "GetData", "DatasetName": "NIPA", "TableName": "T10101", "Frequency": "Q", "Year": f"{now.year-1},{now.year}", "ResultFormat": "JSON"})

    def _authenticated_fetch(self, public_url):
        return self._transport(public_url+"&"+urlencode({"UserID": self._api_key}))

    def snapshot(self, *, now=None):
        if not self._api_key:
            return {"source": self.source, "kind": self.kind, "cadence": self.cadence, "source_url": self.documentation_url,
                "documentation_url": self.documentation_url, "state": "NOT_CONFIGURED", "observations": [],
                "retrieved_at_utc": None, "reason_codes": ["SERVER_SIDE_BEA_API_KEY_REQUIRED", "ORIGINAL_RELEASE_VINTAGE_UNVERIFIED"]}
        return super().snapshot(now=now)

    def refresh_if_due(self, *, now=None):
        return super().refresh_if_due(now=now) if self._api_key else self.snapshot(now=now)

    def parse(self, raw, now):
        payload = json.loads(raw)
        results = payload.get("BEAAPI", {}).get("Results", {})
        data = results.get("Data")
        if not isinstance(data, list) or len(data) > 3000 or "Error" in results:
            raise ValueError("BEA_DATA_CONTRACT_INVALID")
        observations = []
        for row in data:
            if row.get("TableName") != "T10101":
                raise ValueError("BEA_TABLE_IDENTITY_CHANGED")
            if str(row.get("LineNumber")) != "1":
                continue
            if row.get("SeriesCode") != "A191RL" or row.get("CL_UNIT") != "Percent change, annual rate" or str(row.get("UNIT_MULT")) != "0":
                raise ValueError("BEA_GDP_SERIES_OR_UNITS_CHANGED")
            period = re.fullmatch(r"(\d{4})Q([1-4])", row.get("TimePeriod", ""))
            if not period:
                raise ValueError("BEA_GDP_PERIOD_INVALID")
            year, quarter = int(period[1]), int(period[2])
            start = date(year, 3*quarter-2, 1)
            end = date(year+int(quarter == 4), quarter*3+1 if quarter < 4 else 1, 1)
            if end > now.date():
                raise ValueError("BEA_FUTURE_QUARTER")
            value = float(row["DataValue"].replace(",", ""))
            if not isfinite(value) or not -100 <= value <= 100:
                raise ValueError("BEA_GDP_VALUE_INVALID")
            observation = _observation("REAL_GDP_ANNUALIZED_QOQ", "Real GDP, annualized quarterly change", start.isoformat(), value, "PERCENT_ANNUALIZED_QOQ")
            observation.update(release_time_utc=None, original_period=row["TimePeriod"])
            observations.append(observation)
        return observations, []


def structured_release_fact(event, snapshot, *, now):
    title = event.title.casefold().strip()
    source = snapshot.get("source")
    monthly = {
        ("CENSUS_ADVANCE_RETAIL", "retail sales m/m"): ("44X72_MPCSM_SA", "PERCENT_MOM_SA"),
        ("CENSUS_ADVANCE_RETAIL", "core retail sales m/m"): ("44Y72_MPCSM_SA", "PERCENT_MOM_SA"),
        ("CENSUS_ADVANCE_DURABLES", "durable goods orders m/m"): ("MDM_MPCNO_SA", "PERCENT_MOM_SA"),
        ("CENSUS_ADVANCE_DURABLES", "core durable goods orders m/m"): ("DXT_MPCNO_SA", "PERCENT_MOM_SA"),
        ("BLS_REVIEWED_MONTHLY_SERIES", "unemployment rate"): ("LNS14000000", "PERCENT_SA"),
    }
    if (source, title) in monthly:
        at = event.event_time_utc.date().replace(day=1)
        period = date(at.year-int(at.month == 1), at.month-1 if at.month > 1 else 12, 1).isoformat()
        series, units = monthly[source, title]
    elif source == CensusConstructionAdapter.source and title in {"building permits", "housing starts"}:
        at = event.event_time_utc.date().replace(day=1)
        period = date(at.year-int(at.month == 1), at.month-1 if at.month > 1 else 12, 1).isoformat()
        series = "APERMITS_TOTAL_SAAR" if title == "building permits" else "ASTARTS_TOTAL_SAAR"
        units = "THOUSANDS_OF_UNITS_SAAR"
    elif source == BEAGDPAdapter.source and title in {"advance gdp q/q", "prelim gdp q/q", "final gdp q/q"}:
        at = event.event_time_utc.date()
        quarter = (at.month-1)//3
        period = date(at.year-int(quarter == 0), (quarter-1)*3+1 if quarter else 10, 1).isoformat()
        series, units = "REAL_GDP_ANNUALIZED_QOQ", "PERCENT_ANNUALIZED_QOQ"
    else:
        return None
    observation, known, usable = None, None, False
    try:
        matches = [r for r in snapshot.get("observations", []) if r["series_id"] == series and r["period"] == period and r["units"] == units]
        observation = matches[0] if len(matches) == 1 else None
        known = datetime.fromisoformat(observation["known_at_utc"]) if observation and observation.get("known_at_utc") else None
        retrieved = datetime.fromisoformat(snapshot["retrieved_at_utc"]) if snapshot.get("retrieved_at_utc") else None
        usable = bool(observation and known and retrieved and known.utcoffset() is not None and retrieved.utcoffset() is not None
            and snapshot.get("state") == "READY" and not isinstance(observation["value"], bool) and isfinite(observation["value"])
            and event.event_time_utc <= known <= retrieved <= now)
    except (KeyError, TypeError, ValueError, OverflowError):
        pass
    return {"source": source, "source_url": snapshot.get("source_url"), "methodology_url": snapshot.get("documentation_url", snapshot.get("source_url")),
        "state": "PUBLISHED_REFERENCE" if usable else "AWAITING_VERIFIED_PERIOD", "period": period,
        "actual": observation["value"] if usable else None, "consensus": None, "units": units,
        "known_at_utc": known.isoformat() if usable else None, "retrieved_at_utc": snapshot.get("retrieved_at_utc"), "release_time_utc": None,
        "previous_period_value": None, "distinct_values_observed": observation.get("distinct_values_observed", 1) if usable else 0,
        "earlier_observed_values": observation.get("earlier_observed_values", []) if usable else [],
        "reason_codes": ["EXPECTED_PRIOR_PERIOD_CONVENTION_REJECT_MISSING_PERIOD", "CURRENT_REVISABLE_FILE_NOT_ORIGINAL_RELEASE_VINTAGE",
                         "FIRST_OBSERVATION_MUST_FOLLOW_RELEASE", "NO_ACTUAL_RELEASE_TIMESTAMP_OR_CONSENSUS", "NOT_A_TRADING_TRIGGER"]}
