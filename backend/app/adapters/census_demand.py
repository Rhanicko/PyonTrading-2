"""Census advance retail/durables references with explicit adjustment and units."""
from datetime import datetime
from math import isfinite

from app.adapters.census_bulk import read_census_sections
from app.adapters.official_context import _CachedReference, _observation
from app.adapters.structured_releases import fetch_census_bulk

PROGRAMS = {
    "MARTS": {"source": "CENSUS_ADVANCE_RETAIL", "categories": {"44X72": "Retail and food services", "44Y72": "Retail and food services excluding autos"},
              "types": {"SM": "MILLIONS_USD_SA", "MPCSM": "PERCENT_MOM_SA"}},
    "M3ADV": {"source": "CENSUS_ADVANCE_DURABLES", "categories": {"MDM": "Durable goods", "DXT": "Durables excluding transportation"},
              "types": {"NO": "MILLIONS_USD_SA", "MPCNO": "PERCENT_MOM_SA"}},
}


class CensusDemandAdapter(_CachedReference):
    kind = "OFFICIAL_MONTHLY_REVISABLE_REFERENCE_NOT_RELEASE_WIRE"
    cadence = "MONTHLY_BULK_6_HOUR_CACHE_CHECK"
    documentation_url = "https://www.census.gov/econ_datasets/"
    max_age_days = 100
    parser_version = "census-demand-reviewed-series-v1"

    def __init__(self, path, *, program, fetch=fetch_census_bulk):
        if program not in PROGRAMS:
            raise ValueError("CENSUS_PROGRAM_NOT_REVIEWED")
        self.program, self.contract = program, PROGRAMS[program]
        self.source = self.contract["source"]
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return "https://www.census.gov/econ_getzippedfile/?programCode="+self.program

    def parse(self, raw, now):
        sections = read_census_sections(raw, self.program)
        def indexed(name, key):
            result = {row[key]: row for row in sections[name]}
            if len(result) != len(sections[name]):
                raise ValueError("CENSUS_DUPLICATE_DIMENSION")
            return result
        categories = indexed("CATEGORIES", "cat_idx")
        types = indexed("DATA TYPES", "dt_idx")
        geos = indexed("GEO LEVELS", "geo_idx")
        periods = indexed("TIME PERIODS", "per_idx")
        result, missing, identities = [], False, set()
        for row in sections["DATA"]:
            if self.program == "MARTS" and row["et_idx"] != "0":
                continue
            category = categories[row["cat_idx"]]["cat_code"]
            typ = types[row["dt_idx"]]
            kind = typ["dt_code"]
            if (category not in self.contract["categories"] or kind not in self.contract["types"]
                    or geos[row["geo_idx"]]["geo_code"] != "US" or row["is_adj"] != "1"):
                continue
            units = self.contract["types"][kind]
            if typ["dt_unit"] != ("PCT" if units == "PERCENT_MOM_SA" else "MLN$"):
                raise ValueError("CENSUS_DEMAND_UNITS_CHANGED")
            period = datetime.strptime(periods[row["per_idx"]]["per_name"], "%b-%Y").date()
            if period >= now.date().replace(day=1):
                raise ValueError("CENSUS_UNFINISHED_MONTH")
            if (now.date()-period).days > 730:
                continue
            identity = category, kind, period
            if identity in identities:
                raise ValueError("CENSUS_DUPLICATE_PERIOD")
            identities.add(identity)
            if row["val"] in {"NA", "N", "(NA)", ""}:
                missing = True
                continue
            value = float(row["val"])
            if not isfinite(value) or not (-100 <= value <= 10_000 if units == "PERCENT_MOM_SA" else 0 <= value <= 100_000_000):
                raise ValueError("CENSUS_DEMAND_VALUE_INVALID")
            observation = _observation(category+"_"+kind+"_SA", self.contract["categories"][category]+(" monthly change" if units == "PERCENT_MOM_SA" else " monthly sales/orders"), period.isoformat(), value, units)
            observation.update(data_class="PUBLISHED_REFERENCE", upstream_origin="US_CENSUS_BUREAU",
                seasonal_adjustment="SEASONALLY_ADJUSTED", price_basis="NOT_INFLATION_ADJUSTED", release_time_utc=None)
            result.append(observation)
        return result, missing
