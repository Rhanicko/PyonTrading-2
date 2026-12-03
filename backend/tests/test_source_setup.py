from datetime import UTC, datetime, timedelta

import pytest

from app.schemas.market import Candle, ConnectionResponse, CrossMarketFeature, DataStatus, MarketDepthReport, QuoteResponse
from app.services.source_setup import SourceSetupService
from app.storage.database import store_completed_candles


class SetupAdapter:
    def connection(self, symbol):
        return ConnectionResponse(
            observed_at_utc=datetime.now(UTC), data_status=DataStatus.LIVE,
            terminal_connected=True, configured_symbol=symbol, broker_server="MetaQuotes-Demo",
        )

    def quote(self, symbol):
        now = datetime.now(UTC)
        return QuoteResponse(
            observed_at_utc=now, source_timestamp_utc=now, data_status=DataStatus.LIVE,
            symbol=symbol, bid=4100, ask=4100.2,
        )

    def candles(self, _symbol, _timeframe, _limit):
        now = datetime.now(UTC)
        return DataStatus.LIVE, [], [Candle(
            open_time_utc=now - timedelta(minutes=5), open=4100, high=4101, low=4099,
            close=4100.5, tick_volume=12, completed=True,
        )]

    def market_depth(self, _symbol):
        return MarketDepthReport(
            data_status=DataStatus.LIVE, broker_depth_available=True, level_count=2,
            summary="Broker-only depth is available.",
            reason_codes=["MT5_BROKER_DEPTH_ONLY", "NOT_CONSOLIDATED_FUTURES_DEPTH"],
        )


class SetupCalendar:
    def upcoming_usd_events(self):
        from app.schemas.market import EventsResponse

        now = datetime.now(UTC)
        return EventsResponse(
            observed_at_utc=now, source_timestamp_utc=now, data_status=DataStatus.LIVE,
            source_url="https://example.test/calendar", events=[],
        )


class SetupContext:
    def snapshot(self):
        return [CrossMarketFeature(
            key="DXY", configured_symbol="DXY", data_status=DataStatus.LIVE,
            summary="Context only.", reason_codes=["CONTEXT_ONLY_NOT_CAUSAL"],
        )]


class FailingCalendar:
    def upcoming_usd_events(self):
        raise RuntimeError("calendar unavailable")


class FailingContext:
    def snapshot(self):
        raise RuntimeError("context unavailable")


class FailingDepthAdapter(SetupAdapter):
    def market_depth(self, _symbol):
        raise RuntimeError("depth unavailable")


def test_source_setup_reports_actual_capabilities_without_claiming_futures_flow(tmp_path):
    response = SourceSetupService(SetupAdapter(), SetupCalendar(), tmp_path / "research.db", SetupContext()).snapshot("XAUUSD")

    capabilities = {item.source_id: item for item in response.capabilities}
    assert capabilities["MT5_TERMINAL"].state == "READY"
    assert capabilities["BROKER_TICK_ACTIVITY"].source_category.value == "BROKER_TICK_PROXY"
    assert capabilities["BROKER_DEPTH"].state == "READY"
    assert capabilities["LICENSED_FUTURES_FLOW"].data_status == DataStatus.NOT_CONFIGURED
    assert capabilities["LICENSED_FUTURES_FLOW"].source_category.value == "UNAVAILABLE"
    assert "NO_CREDENTIAL_STORAGE" in response.reason_codes


def test_source_setup_reports_local_archive_coverage_for_the_active_broker_only(tmp_path):
    database = tmp_path / "research.db"
    now = datetime(2026, 10, 23, tzinfo=UTC)
    store_completed_candles(
        database, source="MT5", broker_server="MetaQuotes-Demo", symbol="XAUUSD", timeframe="M5",
        candles=[Candle(
            open_time_utc=now - timedelta(minutes=10), open=4100, high=4101, low=4099,
            close=4100.5, tick_volume=12, completed=True,
        )], timeframe_seconds=300, observed_at_utc=now,
    )
    store_completed_candles(
        database, source="MT5", broker_server="Another-Broker", symbol="XAUUSD", timeframe="M5",
        candles=[Candle(
            open_time_utc=now - timedelta(minutes=10), open=4200, high=4201, low=4199,
            close=4200.5, tick_volume=12, completed=True,
        )], timeframe_seconds=300, observed_at_utc=now,
    )

    response = SourceSetupService(SetupAdapter(), SetupCalendar(), database).snapshot("XAUUSD")

    assert len(response.archives) == 1
    assert response.archives[0].broker_server == "MetaQuotes-Demo"
    assert response.archives[0].completed_candles == 1
    assert response.archives[0].readiness == "COLLECTING"


def test_source_setup_keeps_capability_response_available_when_optional_sources_fail(tmp_path):
    response = SourceSetupService(
        FailingDepthAdapter(), FailingCalendar(), tmp_path / "research.db", FailingContext(),
    ).snapshot("XAUUSD")

    capabilities = {item.source_id: item for item in response.capabilities}
    assert capabilities["BROKER_DEPTH"].data_status == DataStatus.SOURCE_ERROR
    assert capabilities["USD_CALENDAR"].data_status == DataStatus.SOURCE_ERROR
    assert capabilities["CROSS_MARKET_CONTEXT"].state == "ACTION_REQUIRED"
    assert any(code.startswith("MT5_BROKER_DEPTH_CHECK_FAILED") for code in capabilities["BROKER_DEPTH"].reason_codes)


def test_source_check_exposes_stale_quote_even_with_connected_terminal_and_readable_history(tmp_path):
    class Adapter(SetupAdapter):
        def quote(self, symbol):
            return super().quote(symbol).model_copy(update={
                "data_status": DataStatus.STALE, "reason_codes": ["TICK_TOO_OLD"],
            })

    response = SourceSetupService(Adapter(), SetupCalendar(), tmp_path / "research.db").snapshot("XAUUSD")
    capabilities = {item.source_id: item for item in response.capabilities}
    assert response.data_status == DataStatus.STALE
    assert capabilities["MT5_TERMINAL"].state == "READY"
    assert capabilities["BROKER_CANDLES"].state == "READY"
    assert capabilities["BROKER_QUOTE"].state == "ACTION_REQUIRED"
    assert capabilities["BROKER_QUOTE"].data_status == DataStatus.STALE
    assert "TICK_TOO_OLD" in capabilities["BROKER_QUOTE"].reason_codes


def test_source_check_distinguishes_optional_inputs_from_required_publication_sources(tmp_path):
    response = SourceSetupService(SetupAdapter(), SetupCalendar(), tmp_path / "research.db").snapshot("XAUUSD")
    capabilities = {item.source_id: item for item in response.capabilities}
    assert {key for key, item in capabilities.items() if item.requirement == "REQUIRED"} == {
        "MT5_TERMINAL", "BROKER_QUOTE", "BROKER_CANDLES", "USD_CALENDAR",
    }
    assert capabilities["BROKER_TICK_ACTIVITY"].requirement == "SUPPORTING"
    assert capabilities["CROSS_MARKET_CONTEXT"].state == "UNAVAILABLE"
    assert capabilities["LICENSED_FUTURES_FLOW"].state == "UNAVAILABLE"
    assert capabilities["LICENSED_FUTURES_FLOW"].requirement == "OPTIONAL"


def test_context_read_failure_is_not_reported_as_unconfigured(tmp_path):
    response = SourceSetupService(
        SetupAdapter(), SetupCalendar(), tmp_path / "research.db", FailingContext(),
    ).snapshot("XAUUSD")
    context = next(item for item in response.capabilities if item.source_id == "CROSS_MARKET_CONTEXT")
    assert context.data_status == DataStatus.SOURCE_ERROR
    assert context.state == "ACTION_REQUIRED"
    assert "check failed" in context.summary
    assert "CROSS_MARKET_SYMBOL_NOT_CONFIGURED" not in context.reason_codes


def test_partial_context_does_not_hide_a_configured_but_failed_source(tmp_path):
    class Context(SetupContext):
        def snapshot(self):
            return [*super().snapshot(), CrossMarketFeature(
                key="WTI", configured_symbol="OIL", data_status=DataStatus.STALE,
                summary="Old oil quote.", reason_codes=["TICK_TOO_OLD"],
            )]

    response = SourceSetupService(SetupAdapter(), SetupCalendar(), tmp_path / "research.db", Context()).snapshot("XAUUSD")
    context = next(item for item in response.capabilities if item.source_id == "CROSS_MARKET_CONTEXT")
    assert context.state == "ACTION_REQUIRED"
    assert context.requirement == "OPTIONAL"
    assert "WTI" in context.summary
    assert "TICK_TOO_OLD" in context.reason_codes


@pytest.mark.parametrize("failed_method", ["connection", "quote", "candles"])
def test_core_provider_exception_keeps_other_source_diagnostics_inspectable(tmp_path, failed_method):
    adapter = SetupAdapter()

    def fail(*_args):
        raise RuntimeError("private provider failure")

    setattr(adapter, failed_method, fail)
    response = SourceSetupService(adapter, SetupCalendar(), tmp_path / "research.db").snapshot("XAUUSD")
    capabilities = {item.source_id: item for item in response.capabilities}
    failed_id = {"connection": "MT5_TERMINAL", "quote": "BROKER_QUOTE", "candles": "BROKER_CANDLES"}[failed_method]
    assert capabilities[failed_id].data_status == DataStatus.SOURCE_ERROR
    assert capabilities[failed_id].state == "ACTION_REQUIRED"
    assert capabilities["USD_CALENDAR"].state == "READY"
    assert "private provider failure" not in response.model_dump_json()


def test_source_check_discards_broker_checks_when_the_terminal_source_changes_mid_read(tmp_path):
    class SwitchingAdapter(SetupAdapter):
        checks = 0

        def connection(self, symbol):
            self.checks += 1
            return super().connection(symbol).model_copy(update={
                "broker_server": "MetaQuotes-Demo" if self.checks == 1 else "Other-Broker",
            })

    result = SourceSetupService(SwitchingAdapter(), SetupCalendar(), tmp_path / "research.db").snapshot("XAUUSD")
    assert result.data_status == DataStatus.SOURCE_ERROR
    assert result.broker_server is None
    assert result.archives == []
    for item in result.capabilities:
        if item.source_id in {"BROKER_QUOTE", "BROKER_CANDLES", "BROKER_TICK_ACTIVITY", "BROKER_DEPTH"}:
            assert item.state != "READY"
            assert "SOURCE_SCOPE_CHANGED_DURING_CHECK" in item.reason_codes
    assert next(item for item in result.capabilities if item.source_id == "USD_CALENDAR").state == "READY"


def test_archive_read_error_does_not_remove_live_source_diagnostics(tmp_path, monkeypatch):
    def fail(*_args, **_kwargs):
        raise RuntimeError("private database error")

    monkeypatch.setattr("app.services.source_setup.read_completed_archive_coverage", fail)
    result = SourceSetupService(SetupAdapter(), SetupCalendar(), tmp_path / "research.db").snapshot("XAUUSD")
    assert result.archives == []
    assert "ARCHIVE_CAPABILITY_CHECK_FAILED_RUNTIMEERROR" in result.reason_codes
    assert next(item for item in result.capabilities if item.source_id == "BROKER_QUOTE").state == "READY"
    assert "private database error" not in result.model_dump_json()
