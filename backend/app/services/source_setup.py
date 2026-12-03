from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from app.adapters.calendar import ForexFactoryCalendarAdapter
from app.adapters.mt5 import MT5Adapter
from app.schemas.market import ConnectionResponse, DataStatus, QuoteResponse, SourceCapabilitiesResponse, SourceCapability, VolumeSourceCategory
from app.services.cross_market import CrossMarketContextService
from app.storage.database import read_completed_archive_coverage


class SourceSetupService:
    """Test configured research inputs without storing credentials or inventing capability."""

    def __init__(
        self,
        adapter: MT5Adapter,
        calendar: ForexFactoryCalendarAdapter,
        database_path: Path,
        cross_market: CrossMarketContextService | None = None,
    ) -> None:
        self.adapter = adapter
        self.calendar = calendar
        self.database_path = database_path
        self.cross_market = cross_market

    def snapshot(self, symbol: str | None) -> SourceCapabilitiesResponse:
        now = datetime.now(UTC)
        try:
            connection = self.adapter.connection(symbol)
        except Exception as error:
            connection = ConnectionResponse(
                observed_at_utc=now, data_status=DataStatus.SOURCE_ERROR,
                terminal_connected=False, configured_symbol=symbol,
                reason_codes=[f"MT5_CONNECTION_CHECK_FAILED_{type(error).__name__.upper()}"],
            )
        try:
            quote = self.adapter.quote(symbol)
        except Exception as error:
            quote = QuoteResponse(
                observed_at_utc=now, data_status=DataStatus.SOURCE_ERROR, symbol=symbol,
                reason_codes=[f"MT5_QUOTE_CHECK_FAILED_{type(error).__name__.upper()}"],
            )
        try:
            candle_status, candle_reasons, candles = self.adapter.candles(symbol, "M5", 2)
        except Exception as error:
            candle_status, candle_reasons, candles = (
                DataStatus.SOURCE_ERROR, [f"MT5_CANDLE_CHECK_FAILED_{type(error).__name__.upper()}"], [],
            )
        completed = [bar for bar in candles if bar.completed]
        tick_activity = any(bar.tick_volume > 0 for bar in completed)
        depth_reader = getattr(self.adapter, "market_depth", None)
        depth = None
        depth_error: str | None = None
        if callable(depth_reader):
            try:
                depth = depth_reader(symbol)
            except Exception as error:  # The capability response must remain inspectable on source failure.
                depth_error = f"MT5_BROKER_DEPTH_CHECK_FAILED_{type(error).__name__.upper()}"
        calendar = None
        calendar_error: str | None = None
        try:
            calendar = self.calendar.upcoming_usd_events()
        except Exception as error:
            calendar_error = f"CALENDAR_CAPABILITY_CHECK_FAILED_{type(error).__name__.upper()}"
        context = []
        context_error: str | None = None
        if self.cross_market:
            try:
                context = self.cross_market.snapshot()
            except Exception as error:
                context_error = f"CROSS_MARKET_CAPABILITY_CHECK_FAILED_{type(error).__name__.upper()}"
        configured_context = [item for item in context if item.configured_symbol]
        ready_context = [item for item in configured_context if item.data_status == DataStatus.LIVE]
        failed_context = [item for item in configured_context if item.data_status != DataStatus.LIVE]
        context_status = (
            DataStatus.SOURCE_ERROR if context_error else
            DataStatus.LIVE if ready_context else
            failed_context[0].data_status if failed_context else DataStatus.NOT_CONFIGURED
        )
        context_reasons = list(dict.fromkeys([
            *([context_error] if context_error else []),
            *(code for item in configured_context for code in item.reason_codes),
            *(["CROSS_MARKET_PARTIAL_AVAILABILITY"] if ready_context and failed_context else []),
        ])) or ["CROSS_MARKET_SYMBOL_NOT_CONFIGURED"]
        archive_errors: list[str] = []
        try:
            archives = read_completed_archive_coverage(
                self.database_path, symbol=symbol, broker_server=connection.broker_server,
            ) if connection.broker_server and symbol else []
        except Exception as error:
            archives = []
            archive_errors = [f"ARCHIVE_CAPABILITY_CHECK_FAILED_{type(error).__name__.upper()}"]
        if context_error:
            context_summary = "The context check failed; this is not an unconfigured-source result."
        elif configured_context:
            context_summary = f"{len(ready_context)}/{len(configured_context)} configured context sources are usable. "
            if failed_context:
                context_summary += f"Check: {', '.join(item.key for item in failed_context)}. "
            context_summary += "Context is not causal proof."
        else:
            context_summary = "Optional context is not configured. Core price research can continue without it."
        capabilities = [
            SourceCapability(
                source_id="MT5_TERMINAL", label="MT5 terminal", requirement="REQUIRED", data_status=connection.data_status,
                state="READY" if connection.terminal_connected else "ACTION_REQUIRED",
                provider="LOCAL_META_TRADER_5", summary=(
                    "The local MT5 terminal is connected." if connection.terminal_connected else
                    "Install/open MT5 and sign in outside this application."
                ), setup_hint="Keep the intended terminal open; this application never requests a broker password.",
                reason_codes=connection.reason_codes,
            ),
            SourceCapability(
                source_id="BROKER_QUOTE", label="Live broker quote", requirement="REQUIRED", data_status=quote.data_status,
                state="READY" if quote.data_status == DataStatus.LIVE else "ACTION_REQUIRED",
                provider="MT5_BROKER_TERMINAL",
                summary=("Current broker bid/ask is available." if quote.data_status == DataStatus.LIVE else
                         f"The broker quote is {quote.data_status.value.lower().replace('_', ' ')}; new publication must wait for a fresh quote."),
                setup_hint="Check the exact symbol, terminal connection and market hours. Never substitute an old quote.",
                reason_codes=quote.reason_codes,
            ),
            SourceCapability(
                source_id="BROKER_CANDLES", label="Broker candles", requirement="REQUIRED", data_status=candle_status,
                state="READY" if candle_status == DataStatus.LIVE and completed else "ACTION_REQUIRED",
                provider="MT5_BROKER_TERMINAL", summary=(
                    "Completed M5 candles are readable. Full timeframe coverage is checked separately by the analyst pipeline." if candle_status == DataStatus.LIVE and completed else
                    "Completed M5 broker candles are unavailable for the selected symbol."
                ), setup_hint="Add the exact broker XAUUSD/GOLD symbol to Market Watch and wait for completed bars.",
                reason_codes=candle_reasons or (["COMPLETED_M5_AVAILABLE"] if completed else ["COMPLETED_M5_UNAVAILABLE"]),
            ),
            SourceCapability(
                source_id="BROKER_TICK_ACTIVITY", label="Broker tick activity", requirement="SUPPORTING", data_status=candle_status,
                state="READY" if candle_status == DataStatus.LIVE and tick_activity else "UNAVAILABLE",
                source_category=VolumeSourceCategory.BROKER_TICK_PROXY, provider="MT5_BROKER_TERMINAL",
                summary=(
                    "MT5 tick activity is available as a participation proxy; it is not consolidated volume."
                    if tick_activity else "No completed broker tick activity is currently available."
                ), setup_hint="Use it only as a broker tick-activity proxy, never as COMEX executed volume.",
                reason_codes=["BROKER_TICK_ACTIVITY_NOT_EXECUTED_VOLUME"] if tick_activity else ["TICK_ACTIVITY_UNAVAILABLE"],
            ),
            SourceCapability(
                source_id="BROKER_DEPTH", label="Broker depth", requirement="OPTIONAL", data_status=depth.data_status if depth else (DataStatus.SOURCE_ERROR if depth_error else DataStatus.NOT_CONFIGURED),
                state="READY" if depth and depth.broker_depth_available else "UNAVAILABLE",
                provider="MT5_BROKER_TERMINAL", summary=depth.summary if depth else "This adapter cannot inspect broker depth.",
                setup_hint="Broker DOM is broker-specific; it does not unlock consolidated futures order flow.",
                reason_codes=depth.reason_codes if depth else [depth_error or "MT5_BROKER_DEPTH_ADAPTER_UNAVAILABLE"],
            ),
            SourceCapability(
                source_id="USD_CALENDAR", label="USD calendar", requirement="REQUIRED", data_status=calendar.data_status if calendar else DataStatus.SOURCE_ERROR,
                state="READY" if calendar and calendar.data_status == DataStatus.LIVE else "ACTION_REQUIRED",
                provider=calendar.source if calendar else "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", summary=(
                    "The configured public calendar is currently reachable." if calendar and calendar.data_status == DataStatus.LIVE else
                    "The public calendar is unavailable or delayed; event risk remains unverified."
                ), setup_hint="Use the source URL and retrieval state shown in the dashboard; public calendar data is informational.",
                reason_codes=calendar.reason_codes if calendar else [calendar_error or "CALENDAR_CAPABILITY_CHECK_FAILED"],
            ),
            SourceCapability(
                source_id="CROSS_MARKET_CONTEXT", label="Cross-market context", requirement="OPTIONAL", data_status=context_status,
                state="ACTION_REQUIRED" if context_error or failed_context else "READY" if ready_context else "UNAVAILABLE",
                provider="MT5_CONFIGURED_CONTEXT",
                summary=context_summary, setup_hint="Use Context setup with exact broker symbols; they are validated and aliases are not guessed.",
                reason_codes=context_reasons,
            ),
            SourceCapability(
                source_id="LICENSED_FUTURES_FLOW", label="Licensed futures order flow", requirement="OPTIONAL", data_status=DataStatus.NOT_CONFIGURED,
                state="UNAVAILABLE", provider="NO_PROVIDER_CONFIGURED",
                summary="No licensed futures executed-trade/depth provider is configured, so genuine CVD, footprint and futures depth remain unavailable.",
                setup_hint="Not part of the current free-source workflow. An audited licensed adapter would be needed; there is no activation control here.",
                reason_codes=["LICENSED_FUTURES_ORDER_FLOW_NOT_CONFIGURED", "NO_SYNTHETIC_ORDER_FLOW"],
            ),
        ]
        # Native reads can span a terminal reconnect. Never present a mixed-broker
        # set as one successful capability snapshot; public calendar stays separate.
        scope_error = None
        try:
            after = self.adapter.connection(symbol)
            def scope(value: ConnectionResponse) -> tuple:
                return value.terminal_path, value.broker_server, value.account_mode, value.configured_symbol

            if scope(after) != scope(connection):
                scope_error = "SOURCE_SCOPE_CHANGED_DURING_CHECK"
            elif not connection.terminal_connected or not after.terminal_connected:
                scope_error = "SOURCE_SCOPE_UNVERIFIED"
        except Exception:
            scope_error = "SOURCE_SCOPE_UNVERIFIED"
        if scope_error:
            archives = []
            for item in capabilities:
                if item.source_id in {"MT5_TERMINAL", "BROKER_QUOTE", "BROKER_CANDLES", "BROKER_TICK_ACTIVITY", "BROKER_DEPTH", "CROSS_MARKET_CONTEXT"}:
                    item.data_status = DataStatus.SOURCE_ERROR
                    item.state = "ACTION_REQUIRED" if item.requirement == "REQUIRED" else "UNAVAILABLE"
                    item.summary = "Terminal source changed or could not be verified during this check. Retry after the connection is stable."
                    item.reason_codes = [*item.reason_codes, scope_error]
        return SourceCapabilitiesResponse(
            observed_at_utc=datetime.now(UTC), source_timestamp_utc=None if scope_error else quote.source_timestamp_utc,
            data_status=DataStatus.SOURCE_ERROR if scope_error else quote.data_status,
            symbol=symbol, broker_server=None if scope_error else connection.broker_server, capabilities=capabilities, archives=archives,
            reason_codes=["CAPABILITY_CHECK_ON_DEMAND", "NO_CREDENTIAL_STORAGE", "NO_ORDER_EXECUTION", *archive_errors, *([scope_error] if scope_error else [])],
        )
