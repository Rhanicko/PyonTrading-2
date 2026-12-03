"""Display-only recovery. Archived bars never enter a live provider/research path."""
import logging
from datetime import UTC, datetime
from math import isfinite
from pathlib import Path
import sqlite3
from contextlib import closing

from app.market.timeframes import TIMEFRAME_SECONDS
from app.schemas.market import Candle

logger = logging.getLogger(__name__)
M30_ARCHIVE_SOURCE = "MT5_LOCAL_ARCHIVE_M5_AGGREGATE"


def _aggregate_m30(bars: list[Candle], limit: int) -> list[Candle]:
    buckets: dict[int, list[Candle]] = {}
    for bar in bars:
        bucket = int(bar.open_time_utc.timestamp()) // 1800 * 1800
        buckets.setdefault(bucket, []).append(bar)
    result = []
    for bucket, group in buckets.items():
        if ([bar.open_time_utc.timestamp() for bar in group] != [bucket + index * 300 for index in range(6)]
            or len({(bar.broker_clock_offset_seconds, bar.timestamp_normalized) for bar in group}) != 1):
            continue
        first = group[0]
        result.append(Candle(open_time_utc=first.open_time_utc, open=first.open,
            high=max(bar.high for bar in group), low=min(bar.low for bar in group), close=group[-1].close,
            tick_volume=sum(bar.tick_volume for bar in group),
            real_volume=sum(bar.real_volume for bar in group) if all(bar.real_volume is not None for bar in group) else None,
            spread_points=None, completed=True, source=M30_ARCHIVE_SOURCE,
            raw_open_time_utc=first.raw_open_time_utc, broker_clock_offset_seconds=first.broker_clock_offset_seconds,
            timestamp_normalized=first.timestamp_normalized))
    return result[-limit:]


def recorded_chart(path: Path, *, broker: str, symbol: str, timeframe: str, limit: int, now: datetime) -> list[Candle]:
    """Read existing normalized, completed candles without creating/migrating a DB."""
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT open_time_utc,open,high,low,close,tick_volume,real_volume,spread_points,"
                "raw_open_time_utc,broker_clock_offset_seconds,timestamp_normalized FROM market_candles "
                "WHERE source='MT5' AND broker_server=? AND symbol=? AND timeframe=? "
                "ORDER BY open_time_utc DESC LIMIT ?", (broker, symbol, timeframe, limit),
            ).fetchall()
        bars = []
        for row in reversed(rows):
            values = dict(row)
            values["open_time_utc"] = datetime.fromisoformat(values["open_time_utc"])
            raw = values["raw_open_time_utc"]
            values["raw_open_time_utc"] = datetime.fromisoformat(raw) if raw else None
            bar = Candle(**values, completed=True)
            prices = (bar.open, bar.high, bar.low, bar.close)
            if (bar.open_time_utc.tzinfo is None
                or bar.open_time_utc.timestamp() + TIMEFRAME_SECONDS[timeframe] > now.astimezone(UTC).timestamp()
                or not all(isfinite(price) and price > 0 for price in prices)
                or not bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
                or bar.tick_volume < 0):
                return []
            bars.append(bar)
        if not bars and timeframe == "M30":
            # Native M30 was not part of the research archive. Derive only
            # complete, contiguous M5 buckets; never fill a missing five minutes.
            return _aggregate_m30(recorded_chart(path, broker=broker, symbol=symbol,
                timeframe="M5", limit=limit * 6 + 6, now=now), limit)
        return bars
    except (sqlite3.Error, ValueError, TypeError, OSError):
        logger.warning("Recorded chart unavailable for %s/%s/%s", broker, symbol, timeframe, exc_info=True)
        return []
