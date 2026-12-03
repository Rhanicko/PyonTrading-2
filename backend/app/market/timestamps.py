from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta


MAX_FUTURE_SOURCE_SECONDS = 60
MIN_BROKER_CLOCK_OFFSET_SECONDS = 3_600
MAX_BROKER_CLOCK_OFFSET_SECONDS = 14 * 3_600


@dataclass(frozen=True)
class NormalizedTimestamp:
    raw_utc: datetime
    effective_utc: datetime
    broker_clock_offset_seconds: int
    normalized: bool


def normalize_broker_timestamp(raw_utc: datetime, *, observed_at_utc: datetime, broker_clock_offset_seconds: int = 0) -> NormalizedTimestamp:
    """Apply an already-confirmed offset; never infer a clock from a tick's age."""
    raw = raw_utc.astimezone(UTC)
    if not 0 <= broker_clock_offset_seconds <= MAX_BROKER_CLOCK_OFFSET_SECONDS or broker_clock_offset_seconds % MIN_BROKER_CLOCK_OFFSET_SECONDS:
        raise ValueError("INVALID_BROKER_CLOCK_OFFSET")
    return NormalizedTimestamp(raw, raw - timedelta(seconds=broker_clock_offset_seconds), broker_clock_offset_seconds, broker_clock_offset_seconds != 0)


class BrokerClock:
    """Session-local calibration. A frozen tick cannot prove or change an offset.

    Confirmation requires two recent, advancing samples from one instrument,
    with broker time advancing at a plausible wall-clock rate. Once confirmed,
    the offset is immutable until the adapter changes broker/account/session.
    A changed broker clock therefore fails closed until a new session calibrates.
    """

    def __init__(self) -> None:
        self.offset_seconds: int | None = None
        self._samples: dict[str, tuple[datetime, datetime, int]] = {}

    def observe(self, symbol: str, raw_utc: datetime, *, observed_at_utc: datetime) -> None:
        if self.offset_seconds is not None:
            return
        raw, observed = raw_utc.astimezone(UTC), observed_at_utc.astimezone(UTC)
        difference = (raw - observed).total_seconds()
        offset = max(0, int(round(difference / 3600)) * 3600)
        age = offset - difference
        if offset > MAX_BROKER_CLOCK_OFFSET_SECONDS or not -2 <= age <= 15:
            self._samples.pop(symbol, None)
            return
        previous = self._samples.get(symbol)
        if previous and previous[2] == offset:
            elapsed = (observed - previous[1]).total_seconds()
            progress = (raw - previous[0]).total_seconds()
            # Repeated reads must not move the sampling anchor or refresh an old tick.
            if progress == 0 or 0 <= elapsed < 1:
                return
            if 1 <= elapsed <= 30 and progress > 0 and abs(progress - elapsed) <= 5:
                self.offset_seconds = offset
                self._samples.clear()
                return
        self._samples[symbol] = (raw, observed, offset)
