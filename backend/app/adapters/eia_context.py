"""Keyless official EIA weekly stock table. Not a release wire or oil/gold vote."""
import re
from datetime import datetime, timedelta
from html.parser import HTMLParser
from time import monotonic
from urllib.error import HTTPError

import httpx

from app.adapters.official_context import MAX_BYTES, _CachedReference, _observation

URL = "https://www.eia.gov/dnav/pet/hist/LeafHandler.ashx?f=W&n=PET&s=WCESTUS1"
TITLE = "Weekly U.S. Ending Stocks excluding SPR of Crude Oil (Thousand Barrels)"


def fetch_stocks(url):
    if url != URL:
        raise ValueError("EIA_STOCK_URL_NOT_ALLOWED")
    started, raw = monotonic(), bytearray()
    try:
        with httpx.stream("GET", url, headers={"User-Agent": "PyonTrading2/research", "Accept": "text/html"},
                          timeout=httpx.Timeout(8, connect=3), follow_redirects=False) as response:
            if response.status_code != 200:
                raise HTTPError(url, response.status_code, "EIA_HTTP_FAILURE", response.headers, None)
            if response.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "text/html":
                raise ValueError("EIA_CONTENT_TYPE_INVALID")
            for chunk in response.iter_bytes():
                if monotonic()-started > 8:
                    raise TimeoutError("EIA_DOWNLOAD_DEADLINE")
                if len(raw)+len(chunk) > MAX_BYTES:
                    raise ValueError("EIA_RESPONSE_TOO_LARGE")
                raw.extend(chunk)
    except httpx.RequestError as error:
        raise TimeoutError("EIA_NETWORK_TIMEOUT_OR_FAILURE") from error
    return bytes(raw)


class _StockTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth, self.tables, self.in_title = 0, 0, False
        self.rows, self.row, self.cell, self.title, self.text = [], [], None, [], []

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag == "table":
            if "FloatTitle" in dict(attrs).get("class", "").split():
                self.tables += 1
                self.depth = 1
            elif self.depth:
                raise ValueError("EIA_NESTED_DATA_TABLE")
        if self.depth and tag == "tr":
            self.row = []
        if self.depth and tag in {"td", "th"}:
            self.cell = []

    def handle_data(self, data):
        self.text.append(data)
        if self.in_title:
            self.title.append(data)
        if self.depth and self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.depth and tag in {"td", "th"} and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        if self.depth and tag == "tr" and self.row:
            self.rows.append(self.row)
            self.row = []
        if self.depth and tag == "table":
            self.depth = 0


class EIAStocksAdapter(_CachedReference):
    source = "EIA_WEEKLY_CRUDE_STOCKS"
    kind = "OFFICIAL_WEEKLY_STOCK_LEVEL_AND_DERIVED_CHANGE_NOT_RELEASE_WIRE"
    cadence = "WEEKLY_REVISABLE_TABLE_6_HOUR_CACHE_CHECK"
    documentation_url = URL
    max_age_days = 21
    failure_ttl = timedelta(minutes=5)
    parser_version = "eia-wcestus1-weekly-table-v1"

    def __init__(self, path, *, fetch=fetch_stocks):
        super().__init__(path, fetch=fetch)

    def url(self, now):
        return URL

    def parse(self, raw, now):
        parser = _StockTable()
        parser.feed(raw.decode("utf-8-sig"))
        parser.close()
        header = ["Year-Month", "Week 1", "Week 2", "Week 3", "Week 4", "Week 5"]
        if (parser.tables != 1 or parser.depth or " ".join("".join(parser.title).split()) != TITLE
                or not 2 <= len(parser.rows) <= 1000 or parser.rows[0] != header):
            raise ValueError("EIA_WEEKLY_SERIES_OR_TABLE_CHANGED")
        releases = re.findall(r"(?<!Next )Release Date:\s*(\d{2}/\d{2}/\d{4})", " ".join(parser.text))
        if len(releases) != 1:
            raise ValueError("EIA_RELEASE_DATE_MISSING_OR_DUPLICATE")
        released = datetime.strptime(releases[0], "%m/%d/%Y").date()
        if released > now.date():
            raise ValueError("EIA_FUTURE_RELEASE_DATE")
        points, missing = {}, False
        for row in parser.rows[1:]:
            if not any(row) or row == ["End Date", "Value"]*5:
                continue
            if len(row) != 11:
                raise ValueError("EIA_WEEKLY_COLUMNS_CHANGED")
            month = datetime.strptime(row[0], "%Y-%b").date()
            if month.year < now.year-1:
                continue
            for date_text, value in zip(row[1::2], row[2::2]):
                if not date_text and not value:
                    continue
                period = datetime.strptime(f"{month.year}/{date_text}", "%Y/%m/%d").date()
                if period.month != month.month or period > released or period > now.date() or period in points:
                    raise ValueError("EIA_PERIOD_INVALID_OR_DUPLICATE")
                if value in {"-", "--", "NA", "W", ""}:
                    missing = True
                    continue
                if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)", value):
                    raise ValueError("EIA_STOCK_VALUE_INVALID")
                numeric = int(value.replace(",", ""))
                if not 0 < numeric <= 100_000_000:
                    raise ValueError("EIA_STOCK_VALUE_OUT_OF_RANGE")
                if now.date()-period <= timedelta(days=180):
                    points[period] = numeric
        result = []
        ordered = sorted(points)
        for index, period in enumerate(ordered):
            base = {"publication_date": released.isoformat(), "publication_precision": "DATE_ONLY",
                "upstream_origin": "US_EIA_WEEKLY_PETROLEUM_STATUS_REPORT", "original_release_vintage_verified": False}
            level = _observation("WCESTUS1", "US crude stocks excluding SPR, weekly level", period.isoformat(), points[period], "THOUSAND_BARRELS")
            level.update(base, data_class="PUBLISHED_REFERENCE")
            result.append(level)
            if index and period-ordered[index-1] == timedelta(days=7):
                change = _observation("WCESTUS1_CHANGE_WOW", "Crude stocks calculated weekly change", period.isoformat(), points[period]-points[ordered[index-1]], "THOUSAND_BARRELS_CHANGE_WOW")
                change.update(base, data_class="DERIVED_REFERENCE", calculation="CURRENT_FILE_CONSECUTIVE_WEEK_DIFFERENCE_NOT_ORIGINAL_RELEASE_SURPRISE")
                result.append(change)
        return result, missing
