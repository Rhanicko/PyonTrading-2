from app.schemas.market import DataStatus
from app.services.cross_market import CrossMarketContextService, CrossMarketSymbols
from test_research_service import FakeAdapter, fresh_multi_timeframe_candles


def test_one_broken_context_symbol_does_not_stop_other_symbols():
    class Adapter(FakeAdapter):
        def quote(self, symbol):
            if symbol == "BROKEN":
                raise ConnectionError("private provider error")
            return super().quote(symbol)

    service = CrossMarketContextService(Adapter(fresh_multi_timeframe_candles()), CrossMarketSymbols(dxy="BROKEN", wti="OIL"))
    features = {item.key: item for item in service.snapshot()}
    assert features["DXY"].data_status == DataStatus.SOURCE_ERROR
    assert features["DXY"].return_20_bars_percent is None
    assert "ConnectionError" in features["DXY"].reason_codes
    assert features["WTI"].data_status == DataStatus.LIVE
    assert features["WTI"].return_20_bars_percent is not None
    assert features["US10Y"].data_status == DataStatus.NOT_CONFIGURED


def test_live_context_quote_does_not_claim_live_return_without_enough_completed_bars():
    adapter = FakeAdapter({"H1": fresh_multi_timeframe_candles()["H1"][-5:]})
    result = CrossMarketContextService(adapter, CrossMarketSymbols(dxy="DXY")).snapshot()[0]
    assert result.data_status == DataStatus.HISTORY_INSUFFICIENT
    assert result.return_20_bars_percent is None
    assert "CONTEXT_HISTORY_INSUFFICIENT" in result.reason_codes
