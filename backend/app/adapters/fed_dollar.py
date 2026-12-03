"""Free Federal Reserve H.10 broad USD reference, not ICE DXY or live FX."""
from datetime import date
from html.parser import HTMLParser
from math import isfinite
import re

from app.adapters.official_context import _CachedReference, _observation, fetch_reference

FED_BROAD_URL = "https://www.federalreserve.gov/releases/h10/summary/jrxwtfb_nb.htm"
MONTHS = {name: i for i, name in enumerate(("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"), 1)}


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.text, self.row, self.cell = [], [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"td", "th"} and self.row is not None:
            self.cell = []

    def handle_data(self, data):
        self.text.append(data)
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row, self.cell = None, None


def fetch_fed_broad(url):
    return fetch_reference(url, accept="text/html")


class FedBroadDollarAdapter(_CachedReference):
    source = "FED_H10_BROAD_DOLLAR"
    kind = "BROAD_TRADE_WEIGHTED_USD_NOT_DXY_OR_LIVE_FX"
    cadence = "DAILY_OBSERVATIONS_WEEKLY_PUBLICATION"
    max_age_days = 10
    documentation_url = "https://www.federalreserve.gov/releases/h10/summary/default.htm"
    parser_version = "fed-h10-broad-html-v2"

    def __init__(self, path, *, fetch=fetch_fed_broad):
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return FED_BROAD_URL

    def parse(self, raw, now):
        page = _Rows()
        page.feed(raw.decode("utf-8-sig"))
        text = " ".join(" ".join(page.text).split())
        if "Nominal Broad Dollar Index - Daily Index" not in text:
            raise ValueError("FED_BROAD_UNEXPECTED_SERIES")
        match = re.search(r"Release Date:\s+\w+,\s+(\w+)\s+(\d{1,2}),\s+(\d{4})", text)
        if not match or match[1] not in MONTHS:
            raise ValueError("FED_BROAD_RELEASE_DATE_MISSING")
        published = date(int(match[3]), MONTHS[match[1]], int(match[2]))
        if published > now.date():
            raise ValueError("FED_BROAD_FUTURE_RELEASE")
        short_months = {name[:3].upper(): number for name, number in MONTHS.items()}
        values, seen, missing = [], set(), False
        for cells in page.rows:
            if not cells or not re.fullmatch(r"\d{1,2}-[A-Z]{3}-\d{2}", cells[0]):
                continue
            if len(cells) != 2:
                raise ValueError("FED_BROAD_ROW_INVALID")
            day, month, year = cells[0].split("-")
            period = date(2000+int(year), short_months[month], int(day))
            if not date(2006, 1, 1) <= period <= published or period in seen:
                raise ValueError("FED_BROAD_PERIOD_INVALID_OR_DUPLICATE")
            seen.add(period)
            if cells[1] == "ND":
                missing = True
                continue
            value = float(cells[1])
            if not isfinite(value) or value <= 0:
                raise ValueError("FED_BROAD_VALUE_INVALID")
            item = _observation("JRXWTFB_N", "Fed nominal broad dollar index (not DXY)", period.isoformat(), value, "INDEX_JANUARY_2006_100")
            item["published_release_date"] = published.isoformat()
            values.append(item)
        if not values:
            raise ValueError("FED_BROAD_OBSERVATIONS_EMPTY")
        return sorted(values, key=lambda item: item["period"])[-60:], missing
