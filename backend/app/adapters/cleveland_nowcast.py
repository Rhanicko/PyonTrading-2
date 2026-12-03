"""Cleveland Fed current-period inflation nowcasts; advisory forecast context only."""
from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from math import isfinite
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from app.adapters.official_context import MAX_BYTES, _CachedReference


PAGE_URL = "https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting"
TERMS_URL = "https://www.clevelandfed.org/privacy"
ET = ZoneInfo("America/New_York")
TABLES = {
    "Inflation, month-over-month percent change": ("month", "MOM", "PERCENT_MOM_SA_NONANNUALIZED", "%B %Y"),
    "Inflation, year-over-year percent change": ("month", "YOY", "PERCENT_YOY_AS_PUBLISHED", "%B %Y"),
    "Quarterly annualized percent change": ("quarter", "QOQ_SAAR", "PERCENT_QOQ_SAAR", None),
}
MEASURES = (("CPI", "CPI"), ("Core CPI", "CORE_CPI"), ("PCE", "PCE"), ("Core PCE", "CORE_PCE"))
BLANK_NOTE = "actual data corresponding to the"  # Issuer notes that blank cells mean the actual has been released.


def fetch_cleveland_page(url: str) -> bytes:
    """Fetch only the fixed Cleveland Fed page with a bounded, verified response."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.hostname != "www.clevelandfed.org" or parsed.path != "/indicators-and-data/inflation-nowcasting" or parsed.query or parsed.fragment:
        raise ValueError("CLEVELAND_NOWCAST_URL_NOT_ALLOWED")
    request = Request(url, headers={"User-Agent": "PyonTrading2/research", "Accept": "text/html"})
    with urlopen(request, timeout=8) as response:
        final = urlsplit(response.geturl())
        if final.scheme != "https" or final.hostname != "www.clevelandfed.org":
            raise ValueError("CLEVELAND_NOWCAST_REDIRECT_NOT_ALLOWED")
        content_type = (response.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if content_type != "text/html":
            raise ValueError("CLEVELAND_NOWCAST_CONTENT_TYPE_INVALID")
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("CLEVELAND_NOWCAST_PAGE_TOO_LARGE")
    return raw


class _TableParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables: list[dict] = []
        self.table: dict | None = None
        self.section: str | None = None
        self.row: list[str] | None = None
        self.cell: list[str] | None = None
        self.caption: list[str] | None = None

    @staticmethod
    def _text(parts: list[str]) -> str:
        return " ".join(" ".join(parts).split())

    def handle_starttag(self, tag, _attrs):
        if tag == "table":
            if self.table is not None:
                raise ValueError("CLEVELAND_NOWCAST_NESTED_TABLE")
            self.table = {"caption": "", "headers": [], "rows": [], "footers": []}
        elif self.table is not None and tag in {"thead", "tbody", "tfoot"}:
            self.section = tag
        elif self.table is not None and tag == "caption":
            self.caption = []
        elif self.table is not None and tag == "tr":
            self.row = []
        elif self.table is not None and tag in {"td", "th"}:
            self.cell = []

    def handle_data(self, data):
        if self.cell is not None:
            self.cell.append(data)
        elif self.caption is not None:
            self.caption.append(data)

    def handle_endtag(self, tag):
        if self.table is None:
            return
        if tag in {"td", "th"} and self.cell is not None:
            if self.row is not None:
                self.row.append(self._text(self.cell))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if self.section == "thead":
                self.table["headers"].extend([self.row])
            elif self.section == "tfoot":
                self.table["footers"].append(" ".join(self.row))
            else:
                self.table["rows"].append(self.row)
            self.row = None
        elif tag == "caption" and self.caption is not None:
            self.table["caption"] = self._text(self.caption)
            self.caption = None
        elif tag in {"thead", "tbody", "tfoot"}:
            self.section = None
        elif tag == "table":
            self.tables.append(self.table)
            self.table = None


class ClevelandFedInflationNowcastAdapter(_CachedReference):
    source = "CLEVELAND_FED_INFLATION_NOWCAST"
    kind = "CURRENT_PERIOD_MODEL_NOWCAST_NOT_OFFICIAL_ACTUAL"
    cadence = "BUSINESS_DAILY_AROUND_10AM_ET"
    max_age_days = 120  # The target period is the current month/quarter, not a release date.
    documentation_url = PAGE_URL
    ttl = timedelta(hours=18)
    failure_ttl = timedelta(minutes=5)
    missing_reason_code = "BLANK_NOWCAST_CELL_MEANS_ACTUAL_RELEASED_PER_ISSUER_NOTE"
    parser_version = "cleveland-html-nowcast-v1"

    def __init__(self, database_path: Path, *, fetch=None) -> None:
        super().__init__(database_path, fetch=fetch or fetch_cleveland_page)

    def url(self, _now: datetime) -> str:
        return PAGE_URL

    def snapshot(self, *, now: datetime | None = None) -> dict:
        now = now or datetime.now(UTC)
        result = super().snapshot(now=now)
        local = now.astimezone(ET)
        current_month = date(local.year, local.month, 1).isoformat()
        current_quarter = date(local.year, ((local.month - 1) // 3) * 3 + 1, 1).isoformat()
        expected = {"CURRENT_MONTH": current_month, "CURRENT_QUARTER": current_quarter}
        if result["observations"] and any(
            item.get("period") != expected.get(item.get("forecast_horizon"))
            for item in result["observations"]
        ):
            result["state"] = "DELAYED"
            result["reason_codes"].append("NOWCAST_TARGET_PERIOD_OUTDATED")
        result["terms_url"] = TERMS_URL
        result["attribution"] = (
            "Federal Reserve Bank of Cleveland current-period model estimates. They are not market consensus or official actuals, "
            "not a gold-direction forecast and not a signal vote. First-observed history begins only when this reader collects it."
        )
        return result

    def parse(self, raw: bytes, now: datetime) -> tuple[list[dict], bool]:
        if len(raw) > MAX_BYTES:
            raise ValueError("CLEVELAND_NOWCAST_PAGE_TOO_LARGE")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("CLEVELAND_NOWCAST_AS_OF_TIMEZONE_REQUIRED")
        try:
            page = raw.decode("utf-8-sig")
        except UnicodeDecodeError as error:
            raise ValueError("CLEVELAND_NOWCAST_PAGE_ENCODING_INVALID") from error

        parser = _TableParser()
        parser.feed(page)
        parser.close()
        by_caption: dict[str, dict] = {}
        for table in parser.tables:
            caption = table["caption"]
            if caption not in TABLES:
                continue
            if caption in by_caption:
                raise ValueError("CLEVELAND_NOWCAST_DUPLICATE_TABLE")
            by_caption[caption] = table
        if set(by_caption) != set(TABLES):
            raise ValueError("CLEVELAND_NOWCAST_TABLE_NOT_FOUND")

        local = now.astimezone(ET)
        current_month = date(local.year, local.month, 1)
        quarter_month = ((local.month - 1) // 3) * 3 + 1
        current_quarter = date(local.year, quarter_month, 1)
        observations, missing = [], False
        for caption, (period_kind, suffix, units, month_format) in TABLES.items():
            table = by_caption[caption]
            expected_first = "Quarter" if period_kind == "quarter" else "Month"
            expected_headers = [expected_first, "CPI", "Core CPI", "PCE", "Core PCE", "Updated"]
            if table["headers"] != [expected_headers]:
                raise ValueError("CLEVELAND_NOWCAST_HEADER_SCHEMA_CHANGED")
            matches = []
            for row in table["rows"]:
                if len(row) != len(expected_headers):
                    continue
                try:
                    if period_kind == "quarter":
                        match = re.fullmatch(r"(\d{4}):Q([1-4])", row[0])
                        if not match:
                            continue
                        period = date(int(match[1]), (int(match[2]) - 1) * 3 + 1, 1)
                    else:
                        period = datetime.strptime(row[0], month_format).date().replace(day=1)
                except (ValueError, OverflowError):
                    continue
                target = current_quarter if period_kind == "quarter" else current_month
                if period == target:
                    matches.append((period, row))
            if len(matches) != 1:
                raise ValueError("CLEVELAND_NOWCAST_CURRENT_PERIOD_MISSING_OR_DUPLICATE")
            period, row = matches[0]
            for index, (column, series_prefix) in enumerate(MEASURES, start=1):
                raw_value = row[index].strip()
                if not raw_value:
                    missing = True
                    footer = " ".join(table["footers"]).casefold()
                    if BLANK_NOTE not in footer or "already been released" not in footer:
                        raise ValueError("CLEVELAND_NOWCAST_BLANK_CELL_NOTE_MISSING")
                    continue
                try:
                    number = Decimal(raw_value)
                    value = float(number)
                except (InvalidOperation, ValueError, OverflowError) as error:
                    raise ValueError("CLEVELAND_NOWCAST_VALUE_INVALID") from error
                if not number.is_finite() or not isfinite(value) or abs(value) > 1000:
                    raise ValueError("CLEVELAND_NOWCAST_VALUE_OUT_OF_RANGE")
                label = f"{column} {suffix.replace('_', ' ').lower()} inflation model nowcast for {row[0]}"
                observations.append({
                    "series_id": f"{series_prefix}_{suffix}", "label": label,
                    "period": period.isoformat(), "value": value, "units": units,
                    "release_time_utc": None,
                    "data_class": "CURRENT_PERIOD_MODEL_NOWCAST_NOT_OFFICIAL_ACTUAL",
                    "forecast_horizon": "CURRENT_MONTH" if period_kind == "month" else "CURRENT_QUARTER",
                    "page_update_label": row[-1],  # Display text only; not a source publication timestamp.
                })
        if not observations:
            raise ValueError("CLEVELAND_NOWCAST_NO_UNRELEASED_ESTIMATES")
        return observations, missing
