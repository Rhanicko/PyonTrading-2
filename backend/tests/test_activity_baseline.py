from datetime import UTC, datetime, timedelta

from app.analysis.backtesting import evaluate_historical_signals
from app.analysis.professional import volume_momentum
from app.analysis.technical import analyze_completed_candles
from app.schemas.market import Candle


def history(count=600):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [Candle(open_time_utc=start+timedelta(minutes=5*i), open=100+i*.1,
                   high=100.2+i*.1, low=99.8+i*.1, close=100.1+i*.1,
                   tick_volume=30 if i == 576 else 10, completed=True) for i in range(count)]


def test_separate_activity_history_unblocks_baseline_without_changing_price_vwap():
    bars = history(577)
    price = bars[-80:]
    snapshot = analyze_completed_candles(price, timedelta(minutes=5))
    legacy = volume_momentum(price, snapshot)
    result = volume_momentum(price, snapshot, activity_history=bars)
    assert legacy.relative_activity_ratio is None
    assert result.relative_activity_ratio == 3
    assert result.state == "ARMED" and result.direction == "BULLISH"
    assert result.vwap == legacy.vwap


def test_activity_baseline_ignores_later_and_forming_information():
    bars = history(577)
    price = bars[-80:]
    snapshot = analyze_completed_candles(price, timedelta(minutes=5))
    future = bars[-1].model_copy(update={"open_time_utc": bars[-1].open_time_utc+timedelta(minutes=5), "tick_volume": 999999})
    forming = bars[288].model_copy(update={"completed": False, "tick_volume": 999999})
    result = volume_momentum(price, snapshot, activity_history=[*bars, future, forming])
    assert result.relative_activity_ratio == 3


def test_duplicate_activity_history_is_unavailable_not_double_counted():
    bars = history(577)
    price = bars[-80:]
    result = volume_momentum(price, analyze_completed_candles(price, timedelta(minutes=5)), activity_history=[*bars, bars[0]])
    assert result.relative_activity_ratio is None
    assert result.relative_activity_basis == "ACTIVITY_HISTORY_INVALID"


def test_activity_baseline_withholds_naive_price_anchor():
    bars = history(577)
    price = bars[-80:]
    snapshot = analyze_completed_candles(price, timedelta(minutes=5))
    price[-1] = price[-1].model_copy(update={"open_time_utc": price[-1].open_time_utc.replace(tzinfo=None)})
    result = volume_momentum(price, snapshot, activity_history=bars)
    assert result.relative_activity_ratio is None
    assert result.relative_activity_basis == "ACTIVITY_HISTORY_INVALID"


def test_historical_volume_rule_gets_prior_days_without_lookahead():
    bars = history()
    signals = evaluate_historical_signals(bars)
    activity = [s for s in signals if s.strategy_id == "VWAP_TICK_PROXY_MOMENTUM"]
    assert activity and activity[0].known_at_index == 576


def test_new_policy_captures_activity_input_and_preserves_previous_replay(tmp_path):
    from app.services.intelligence import POLICY_VERSION, replay_snapshot
    from app.services.research import ResearchCoordinator
    from test_research_service import FakeAdapter, FakeCalendar, fresh_multi_timeframe_candles

    windows = fresh_multi_timeframe_candles()
    first = windows["M5"][0]
    prefix = [first.model_copy(update={"open_time_utc": first.open_time_utc-timedelta(minutes=5*i)}) for i in range(540, 0, -1)]
    windows["M5"] = [*prefix, *windows["M5"]]
    windows["M5"][-2] = windows["M5"][-2].model_copy(update={"tick_volume": 30})
    adapter = FakeAdapter(windows)
    coordinator = ResearchCoordinator(adapter, FakeCalendar(), tmp_path / "activity.db")
    capture = {}
    result = coordinator.snapshot("XAUUSD", capture=capture)
    assert capture["windows"]["M5"]["limit"] == 865
    assert result.professional_analysis.volume_momentum.relative_activity_ratio == 3
    assert replay_snapshot(capture).model_dump(mode="json") == result.model_dump(mode="json")
    old_capture = {}
    old = coordinator.snapshot("XAUUSD", capture=old_capture, _policy_version="mtf-research-v10-resilient-inputs")
    assert old_capture["windows"]["M5"]["limit"] == 325
    assert old.professional_analysis.volume_momentum.relative_activity_ratio is None
    assert replay_snapshot(old_capture).model_dump(mode="json") == old.model_dump(mode="json")
    assert result.analysis_timeframes[0].indicators == old.analysis_timeframes[0].indicators
    assert POLICY_VERSION != old.decision_trace.policy_version
