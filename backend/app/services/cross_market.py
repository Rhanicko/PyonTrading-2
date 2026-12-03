from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from threading import Lock

from app.adapters.mt5 import MT5Adapter
from app.schemas.market import CrossMarketFeature, DataStatus


@dataclass(frozen=True)
class CrossMarketSymbols:
    dxy: str | None = None
    us10y: str | None = None
    wti: str | None = None
    volatility: str | None = None

    def entries(self) -> tuple[tuple[str, str | None], ...]:
        return (("DXY", self.dxy), ("US10Y", self.us10y), ("WTI", self.wti), ("VOLATILITY", self.volatility))


class CrossMarketContextService:
    """Read configured broker symbols as contextual features, never causal proof."""

    def __init__(self, adapter: MT5Adapter, symbols: CrossMarketSymbols, database_path=None) -> None:
        self.adapter = adapter
        self.symbols = symbols
        self.database_path = database_path
        self._refresh_lock, self._next_archive = Lock(), None
        self.channel_status = {}

    def refresh_if_due(self, *, now=None):
        from app.storage.database import store_completed_candles
        now = now or datetime.now(UTC)
        if self.database_path is None or self._next_archive and now < self._next_archive or not self._refresh_lock.acquire(blocking=False):
            return
        try:
            self._next_archive = now+timedelta(minutes=1)
            entries = self.symbols.entries()[:2]
            for role, symbol in entries:
                if not symbol:
                    self.channel_status[role] = "NOT_CONFIGURED"
                    continue
                try:
                    before = self.adapter.connection(symbol)
                    if not before.terminal_connected or not before.broker_server:
                        self.channel_status[role] = "BROKER_UNAVAILABLE"
                        continue
                    status, _, bars = self.adapter.candles(symbol, "M1", 361)
                    after = self.adapter.connection(symbol)
                    if not after.terminal_connected or before.broker_server != after.broker_server or self.symbols.entries()[:2] != entries:
                        self.channel_status[role] = "BROKER_OR_SYMBOL_SCOPE_CHANGED"
                        continue
                    if status != DataStatus.LIVE:
                        self.channel_status[role] = status.value
                        continue
                    store_completed_candles(self.database_path, source="MT5", broker_server=before.broker_server, symbol=symbol,
                        timeframe="M1", candles=[b for b in bars if b.completed and b.open_time_utc+timedelta(minutes=1) <= now],
                        timeframe_seconds=60, observed_at_utc=now)
                    self.channel_status[role] = "ARCHIVED_COMPLETED_M1_PROXY"
                except Exception as error:
                    self.channel_status[role] = "SOURCE_ERROR_"+type(error).__name__
        finally:
            self._refresh_lock.release()

    def set_symbols(self, symbols: CrossMarketSymbols) -> None:
        """Apply exact locally validated symbols without creating an execution path."""
        self.symbols = symbols

    def snapshot(self) -> list[CrossMarketFeature]:
        values: list[CrossMarketFeature] = []
        for key, symbol in self.symbols.entries():
            if not symbol:
                values.append(CrossMarketFeature(
                    key=key, configured_symbol=None, data_status=DataStatus.NOT_CONFIGURED,
                    summary="No exact broker symbol is configured for this contextual feature.",
                    reason_codes=["CROSS_MARKET_SYMBOL_NOT_CONFIGURED", "CONTEXT_ONLY"],
                ))
                continue
            try:
                values.append(self._read_feature(key, symbol))
            except Exception as error:
                values.append(CrossMarketFeature(
                    key=key, configured_symbol=symbol, data_status=DataStatus.SOURCE_ERROR,
                    summary="This broker context read failed; other features continue independently.",
                    reason_codes=["CROSS_MARKET_READ_FAILED", type(error).__name__, "CONTEXT_ONLY"],
                ))
        return values

    def _read_feature(self, key: str, symbol: str) -> CrossMarketFeature:
        quote = self.adapter.quote(symbol)
        if quote.data_status != DataStatus.LIVE:
            return CrossMarketFeature(
                key=key, configured_symbol=symbol, data_status=quote.data_status,
                source_timestamp_utc=quote.source_timestamp_utc,
                summary="Configured broker context is unavailable; it is not substituted with another feed.",
                reason_codes=[*quote.reason_codes, "CROSS_MARKET_CONTEXT_UNAVAILABLE", "CONTEXT_ONLY"],
            )
        status, reasons, candles = self.adapter.candles(symbol, "H1", 22)
        completed = [bar for bar in candles if bar.completed]
        change = None
        if status == DataStatus.LIVE and len(completed) >= 21 and completed[-21].close:
            change = (completed[-1].close - completed[-21].close) / completed[-21].close * 100
        reason_codes = [*quote.reason_codes, *reasons, "BROKER_CONTEXT_FEATURE", "CONTEXT_ONLY_NOT_CAUSAL"]
        if change is None:
            reason_codes.append("CONTEXT_HISTORY_INSUFFICIENT")
        return CrossMarketFeature(
            key=key, configured_symbol=symbol,
            data_status=DataStatus.HISTORY_INSUFFICIENT if status == DataStatus.LIVE and change is None else status,
            source_timestamp_utc=quote.source_timestamp_utc,
            return_20_bars_percent=change,
            summary=(
                "Broker-context return over 20 completed H1 bars. It is contextual evidence only."
                if change is not None else "Current broker quote is live, but 20 completed H1 context bars are unavailable."
            ),
            reason_codes=list(dict.fromkeys(reason_codes)),
        )
