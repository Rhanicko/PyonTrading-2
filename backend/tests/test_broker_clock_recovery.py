from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from app.adapters import mt5 as adapter_module
from app.adapters.mt5 import MT5Adapter
from app.schemas.market import DataStatus


class FrozenClock(datetime):
    current = datetime(2026, 11, 18, 22, 35, tzinfo=UTC)

    @classmethod
    def now(cls, tz=None):
        return cls.current.astimezone(tz) if tz else cls.current.replace(tzinfo=None)


class PausedGoldMT5:
    TIMEFRAME_M5 = 5

    def __init__(self):
        self.server = "Demo-A"
        self.login = 100
        self.offset = 7200
        self.gold_time = datetime(2026, 11, 18, 22, 59, 59, tzinfo=UTC)
        self.fail_references = False
        self.invalid_target = False
        self.invalid_reference = False
        self.tick_reads = []

    def initialize(self, **kwargs):
        return True

    def shutdown(self):
        pass

    def account_info(self):
        return SimpleNamespace(server=self.server, login=self.login)

    def terminal_info(self):
        return SimpleNamespace(path="C:/MT5", connected=True)

    def symbols_get(self):
        return (SimpleNamespace(name="XAUUSD", visible=True, currency_base="XAU", currency_profit="USD"),
                SimpleNamespace(name="EURUSD.x", visible=True, currency_base="EUR", currency_profit="USD"),
                SimpleNamespace(name="GBPUSD.hidden", visible=False, currency_base="GBP", currency_profit="USD"))

    def symbol_info(self, symbol):
        return SimpleNamespace(point=0.01, digits=2, trade_tick_size=0.01, trade_tick_value=0.1,
            volume_min=0.01, volume_max=100., volume_step=0.01, trade_contract_size=100., trade_stops_level=0, trade_freeze_level=0)

    def symbol_info_tick(self, symbol):
        self.tick_reads.append(symbol)
        if symbol != "XAUUSD" and self.fail_references:
            raise RuntimeError("reference unavailable")
        when = self.gold_time if symbol == "XAUUSD" else FrozenClock.current + timedelta(seconds=self.offset)
        if (symbol == "XAUUSD" and self.invalid_target) or (symbol != "XAUUSD" and self.invalid_reference):
            return SimpleNamespace(time=int(when.timestamp()), bid=float("inf"), ask=float("inf"))
        return SimpleNamespace(time=int(when.timestamp()), bid=2700. if symbol == "XAUUSD" else 1.2, ask=2700.2 if symbol == "XAUUSD" else 1.2001)

    def copy_rates_from_pos(self, symbol, timeframe, start, limit):
        return np.array([(int(datetime(2026, 11, 18, 22, minute, tzinfo=UTC).timestamp()), 2700., 2702., 2699., 2701., 10, 3, 0)
            for minute in [45, 50, 55]], dtype=[("time", "i8"), ("open", "f8"), ("high", "f8"), ("low", "f8"), ("close", "f8"), ("tick_volume", "i8"), ("spread", "i8"), ("real_volume", "i8")])[-limit:]


@pytest.fixture
def paused_adapter(monkeypatch):
    FrozenClock.current = datetime(2026, 11, 18, 22, 35, tzinfo=UTC)
    monkeypatch.setattr(adapter_module, "datetime", FrozenClock)
    adapter = MT5Adapter()
    adapter._mt5 = PausedGoldMT5()
    return adapter


def test_cold_start_recovers_clock_from_visible_peer_without_substituting_gold(paused_adapter):
    first = paused_adapter.quote("XAUUSD")
    assert first.data_status == DataStatus.SOURCE_ERROR
    assert "BROKER_CLOCK_CALIBRATION_PENDING" in first.reason_codes
    FrozenClock.current += timedelta(seconds=2)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.STALE
    assert quote.tick_age_seconds == 5703
    assert quote.broker_clock_offset_seconds == 7200
    assert quote.source_timestamp_utc == datetime(2026, 11, 18, 20, 59, 59, tzinfo=UTC)
    assert quote.raw_source_timestamp_utc == datetime(2026, 11, 18, 22, 59, 59, tzinfo=UTC)
    assert quote.bid == 2700. and quote.ask == 2700.2
    assert "GBPUSD.hidden" not in paused_adapter._mt5.tick_reads


def test_paused_gold_history_returns_real_normalized_bars_and_stays_stale(paused_adapter):
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter.quote("XAUUSD")
    status, reasons, bars = paused_adapter.candles("XAUUSD", "M5", 3)
    assert status == DataStatus.LIVE  # Successful history retrieval, not a live quote.
    assert bars[-1].open_time_utc == datetime(2026, 11, 18, 20, 55, tzinfo=UTC)
    assert bars[-1].raw_open_time_utc == datetime(2026, 11, 18, 22, 55, tzinfo=UTC)
    assert [bar.completed for bar in bars] == [True, True, False]
    assert all(bar.broker_clock_offset_seconds == 7200 for bar in bars)
    FrozenClock.current = datetime(2026, 11, 18, 23, 0, tzinfo=UTC)
    assert paused_adapter.quote("XAUUSD").data_status == DataStatus.STALE


def test_fresh_gold_recovers_automatically_without_recalibrating_from_age(paused_adapter):
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter.quote("XAUUSD")
    paused_adapter._mt5.gold_time = FrozenClock.current + timedelta(hours=2)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.LIVE
    assert quote.tick_age_seconds == 0
    assert quote.broker_clock_offset_seconds == 7200


@pytest.mark.parametrize("change", ["server", "login", "disconnect"])
def test_clock_does_not_leak_across_terminal_accounts_or_reconnects(paused_adapter, change):
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter.quote("XAUUSD")
    if change == "disconnect":
        paused_adapter.shutdown()
    else:
        setattr(paused_adapter._mt5, change, "Demo-B" if change == "server" else 200)
    paused_adapter._mt5.offset = 10800
    paused_adapter._mt5.gold_time = FrozenClock.current + timedelta(hours=3)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.SOURCE_ERROR
    assert quote.broker_clock_offset_seconds == 0
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter._mt5.gold_time += timedelta(seconds=2)
    assert paused_adapter.quote("XAUUSD").broker_clock_offset_seconds == 10800


def test_reference_failure_cannot_remove_a_confirmed_offset(paused_adapter):
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter.quote("XAUUSD")
    paused_adapter._mt5.fail_references = True
    FrozenClock.current += timedelta(minutes=60)
    assert paused_adapter.quote("XAUUSD").data_status == DataStatus.STALE
    assert paused_adapter.quote("XAUUSD").broker_clock_offset_seconds == 7200


def test_unknown_broker_identity_is_not_clock_calibrated(paused_adapter):
    paused_adapter._mt5.server = None
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.SOURCE_ERROR
    assert quote.timestamp_normalized is False


@pytest.mark.parametrize("invalid_source", ["invalid_target", "invalid_reference"])
def test_invalid_quotes_cannot_confirm_a_clock(paused_adapter, invalid_source):
    setattr(paused_adapter._mt5, invalid_source, True)
    if invalid_source == "invalid_target":
        paused_adapter._mt5.fail_references = True
        paused_adapter._mt5.gold_time = FrozenClock.current + timedelta(hours=2)
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    if invalid_source == "invalid_target":
        paused_adapter._mt5.gold_time += timedelta(seconds=2)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.SOURCE_ERROR
    assert quote.timestamp_normalized is False
    assert "BROKER_CLOCK_CALIBRATION_PENDING" in quote.reason_codes


def test_future_ticks_remain_rejected_after_confirming_a_clock(paused_adapter):
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter.quote("XAUUSD")
    paused_adapter._mt5.gold_time = FrozenClock.current + timedelta(hours=2, minutes=3)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.SOURCE_ERROR
    assert quote.broker_clock_offset_seconds == 7200
    assert quote.tick_age_seconds == -180
    assert "FUTURE_BROKER_TIMESTAMP" in quote.reason_codes


def test_clock_probes_prefer_visible_major_pairs_over_stalled_exotic_pairs(paused_adapter):
    original_symbols = paused_adapter._mt5.symbols_get
    original_tick = paused_adapter._mt5.symbol_info_tick
    old_symbols = [SimpleNamespace(name="old_" + str(index), visible=True, currency_base="NZD", currency_profit="CAD") for index in range(3)]
    paused_adapter._mt5.symbols_get = lambda: tuple(old_symbols) + original_symbols()
    paused_adapter._mt5.symbol_info_tick = lambda symbol: SimpleNamespace(time=int(datetime(2026, 11, 18, 22, 55, tzinfo=UTC).timestamp()), bid=1., ask=1.1) if symbol.startswith("old_") else original_tick(symbol)
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.STALE
    assert quote.broker_clock_offset_seconds == 7200


def test_identity_read_failure_cannot_reuse_the_previous_accounts_clock(paused_adapter):
    paused_adapter.quote("XAUUSD")
    FrozenClock.current += timedelta(seconds=2)
    paused_adapter.quote("XAUUSD")
    paused_adapter._mt5.account_info = lambda: (_ for _ in ()).throw(RuntimeError("terminal unavailable"))
    quote = paused_adapter.quote("XAUUSD")
    assert quote.data_status == DataStatus.SOURCE_ERROR
    assert quote.timestamp_normalized is False
