from datetime import UTC, datetime, timedelta

import pytest

from app.analysis import backtesting
from app.analysis.backtesting import BacktestTrade
from app.analysis.training import calibrate_strategies
from app.schemas.market import Candle


def sample():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    bars = [Candle(open_time_utc=start + timedelta(minutes=5*i), open=100,
                   high=102, low=98, close=101, tick_volume=10,
                   spread_points=2, completed=True) for i in range(100)]
    trades = [BacktestTrade("PRICE_STRUCTURE_BASELINE", "LONG", i, i+1, i+6, 1, -1, 2) for i in (9, 10, 19)]
    return bars, trades


def test_risk_analysis_excludes_overlap_and_measures_cost_stress_without_claiming_profit():
    bars, trades = sample()
    result = backtesting.risk_report(bars, trades, 1)
    row = result["strategies"][0]
    assert row["overlap_excluded"] == 1
    train = row["partitions"][0]
    assert train["observations"] == 2
    assert train["max_adverse_excursion_price"] == 2
    assert train["empirical_mae_p95_price"] is None
    assert train["tail_state"] == "INSUFFICIENT_TAIL_SAMPLE"
    baseline, doubled, extra, delayed = train["scenarios"]
    assert baseline["mean_spread_adjusted_points"] == -1
    assert baseline["max_drawdown_points"] == 2
    assert baseline["longest_adverse_streak"] == 2
    assert doubled["mean_spread_adjusted_points"] == -3
    assert extra["mean_spread_adjusted_points"] == -13
    assert all(case["net_pnl"] is None for case in (baseline, doubled, extra, delayed))
    assert result["promotion"] == "NOT_APPROVED"


def test_delayed_outcome_must_not_cross_a_chronological_partition_boundary():
    bars, _ = sample()
    trial = BacktestTrade("PRICE_STRUCTURE_BASELINE", "LONG", 53, 54, 59, 1, -1, 2)
    result = backtesting.risk_report(bars, [trial], 1)
    train = result["strategies"][0]["partitions"][0]
    assert train["scenarios"][0]["usable_observations"] == 1
    assert train["scenarios"][-1]["usable_observations"] == 0


def test_missing_point_keeps_price_excursions_but_withholds_all_cost_statistics():
    bars, trades = sample()
    result = backtesting.risk_report(bars, trades, None)
    train = result["strategies"][0]["partitions"][0]
    assert train["max_adverse_excursion_price"] == 2
    assert all(case["mean_spread_adjusted_points"] is None for case in train["scenarios"])


@pytest.mark.parametrize("field", ["naive_time", "infinite_volume"])
def test_corrupt_archive_is_rejected_before_sorting_or_risk_calculation(field):
    bars, trades = sample()
    update = ({"open_time_utc": bars[20].open_time_utc.replace(tzinfo=None)}
              if field == "naive_time" else {"tick_volume": float("inf")})
    bars[20] = bars[20].model_copy(update=update)
    results, trials, reasons = backtesting.run_backtest(bars, 1)
    assert not results and not trials
    assert "ARCHIVE_PRICE_OR_TIME_INVALID" in reasons
    assert backtesting.risk_report(bars, trades, 1)["state"] == "DATA_UNAVAILABLE"
    calibration, reasons = calibrate_strategies(bars, 1)
    assert not calibration and "ARCHIVE_PRICE_OR_TIME_INVALID" in reasons
