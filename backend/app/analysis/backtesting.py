from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Literal
from math import isfinite

from app.analysis.professional import ACTIVITY_BASELINE_BARS, liquidity_sweep, opening_range, volume_momentum
from app.analysis.technical import TechnicalSnapshot, analyze_completed_candles, completed_candles
from app.schemas.market import Candle


Direction = Literal["LONG", "SHORT"]
StrategyId = Literal[
    "PRICE_STRUCTURE_BASELINE", "ICT_LIQUIDITY_REVERSAL", "MOMENTUM_CONTINUATION", "M5_TREND_PULLBACK",
    "LIQUIDITY_SWEEP_PROXY", "VWAP_TICK_PROXY_MOMENTUM", "OPENING_RANGE_BREAKOUT",
    "VOLUME_PROFILE_PROXY_AUCTION", "ORDER_FLOW_FUTURES_CONFIRMATION",
]

TIMEFRAME = timedelta(minutes=5)
LOOKBACK_BARS = 80
HOLD_BARS = 6


def contiguous_segment_ids(candles: list[Candle]) -> list[int]:
    """Identify uninterrupted M5 intervals; a missing bar ends a replay trial."""
    segments = [0] * len(candles)
    for index in range(1, len(candles)):
        segments[index] = segments[index - 1] + int(
            candles[index].open_time_utc - candles[index - 1].open_time_utc != TIMEFRAME
        )
    return segments


@dataclass(frozen=True)
class HistoricalSignal:
    strategy_id: StrategyId
    strategy_version: str
    direction: Direction
    known_at_index: int
    source_bar_time: object
    reason_codes: tuple[str, ...]


@dataclass(frozen=True)
class BacktestTrade:
    strategy_id: StrategyId
    direction: Direction
    known_at_index: int
    entry_index: int
    exit_index: int
    gross_points: float | None
    net_points: float | None
    spread_cost_points: float | None
    gross_price_change: float | None = None


@dataclass(frozen=True)
class StrategyBacktestResult:
    strategy_id: StrategyId
    strategy_version: str
    observed_signals: int
    completed_trials: int
    gross_wins: int
    gross_losses: int
    gross_points: float | None
    net_points: float | None
    reason_codes: tuple[str, ...]


def valid_point(point: float | None) -> bool:
    return isinstance(point, (int, float)) and not isinstance(point, bool) and isfinite(point) and point > 0


def valid_archive(values: list[Candle]) -> bool:
    return all(
        bar.open_time_utc.tzinfo is not None
        and all(isfinite(value) and value > 0 for value in (bar.open, bar.high, bar.low, bar.close))
        and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high
        and isfinite(bar.tick_volume) and bar.tick_volume >= 0
        and (index == 0 or bar.open_time_utc > values[index-1].open_time_utc)
        for index, bar in enumerate(values)
    )


def validated_archive(candles: list[Candle]) -> list[Candle] | None:
    """Reject unknown timezones before sorting; never guess archive timestamps."""
    values = [bar for bar in candles if bar.completed]
    if any(bar.open_time_utc.utcoffset() is None for bar in values):
        return None
    values = completed_candles(values)
    return values if valid_archive(values) else None


def recorded_cost(spread: float | None, point: float | None) -> float | None:
    return float(spread) if valid_point(point) and isinstance(spread, (int, float)) and isfinite(spread) and spread >= 0 else None


def risk_report(candles: list[Candle], trades: list[BacktestTrade], point: float | None) -> dict:
    from app.analysis.backtest_risk import build_risk_report
    return build_risk_report(candles, trades, point)


def _direction_from_ict(snapshot: TechnicalSnapshot, candle: Candle) -> Direction | None:
    if not snapshot.structure_events:
        return None
    latest = snapshot.structure_events[-1]
    if latest.detected_at != candle.open_time_utc + TIMEFRAME:
        return None
    active_gaps = [gap for gap in snapshot.fair_value_gaps if gap.invalidated_at is None and gap.direction == latest.direction]
    if not active_gaps:
        return None
    return "LONG" if latest.direction == "BULLISH" else "SHORT"


def _direction_from_momentum(snapshot: TechnicalSnapshot, history: list[Candle]) -> Direction | None:
    if snapshot.adx_14 is None or snapshot.macd_histogram is None or len(history) < 21:
        return None
    current = history[-1]
    prior = history[-21:-1]
    if snapshot.trend_context == "EMA_BULLISH" and snapshot.adx_14 >= 20 and snapshot.macd_histogram > 0 and current.close > max(bar.high for bar in prior):
        return "LONG"
    if snapshot.trend_context == "EMA_BEARISH" and snapshot.adx_14 >= 20 and snapshot.macd_histogram < 0 and current.close < min(bar.low for bar in prior):
        return "SHORT"
    return None


def _direction_from_m5_pullback(snapshot: TechnicalSnapshot, history: list[Candle]) -> Direction | None:
    if snapshot.ema_20 is None or snapshot.ema_60 is None or snapshot.atr_14 is None or len(history) < 2:
        return None
    current, previous = history[-1], history[-2]
    if snapshot.trend_context == "EMA_BULLISH" and current.low <= snapshot.ema_20 and current.close > snapshot.ema_20 and current.close > previous.close:
        return "LONG"
    if snapshot.trend_context == "EMA_BEARISH" and current.high >= snapshot.ema_20 and current.close < snapshot.ema_20 and current.close < previous.close:
        return "SHORT"
    return None


def _direction_from_price_baseline(snapshot: TechnicalSnapshot, history: list[Candle]) -> Direction | None:
    """Price-only breakout baseline used to measure whether proxy inputs add value."""
    if snapshot.trend_context not in {"EMA_BULLISH", "EMA_BEARISH"} or len(history) < 21:
        return None
    current, prior = history[-1], history[-21:-1]
    if snapshot.trend_context == "EMA_BULLISH" and current.close > max(bar.high for bar in prior):
        return "LONG"
    if snapshot.trend_context == "EMA_BEARISH" and current.close < min(bar.low for bar in prior):
        return "SHORT"
    return None


def _direction_from_liquidity_sweep_proxy(snapshot: TechnicalSnapshot, history: list[Candle]) -> Direction | None:
    report = liquidity_sweep(history, snapshot, point=None)
    if report.state != "TRIGGERED":
        return None
    return "LONG" if report.direction == "BULLISH" else "SHORT" if report.direction == "BEARISH" else None


def _direction_from_vwap_tick_proxy(snapshot: TechnicalSnapshot, history: list[Candle], *, activity_history=None) -> Direction | None:
    report = volume_momentum(history, snapshot, activity_history=activity_history)
    if report.state not in {"ARMED", "TRIGGERED"}:
        return None
    return "LONG" if report.direction == "BULLISH" else "SHORT" if report.direction == "BEARISH" else None


def _direction_from_opening_range(history: list[Candle]) -> Direction | None:
    report = opening_range(history)
    if report.state != "BREAKOUT":
        return None
    return "LONG" if report.direction == "BULLISH" else "SHORT" if report.direction == "BEARISH" else None


STRATEGY_CATALOG: tuple[tuple[StrategyId, str, str], ...] = (
    ("PRICE_STRUCTURE_BASELINE", "price-structure-baseline-v1", "PRICE_ONLY_BASELINE"),
    ("ICT_LIQUIDITY_REVERSAL", "ict-liquidity-reversal-v1", "ICT_PRICE_STRUCTURE"),
    ("MOMENTUM_CONTINUATION", "momentum-continuation-v1", "PRICE_INDICATORS_ONLY"),
    ("M5_TREND_PULLBACK", "m5-trend-pullback-v1", "M5_PRICE_INDICATORS_ONLY"),
    ("LIQUIDITY_SWEEP_PROXY", "liquidity-sweep-proxy-v1", "PRICE_ONLY_SWEEP_NO_ABSORPTION"),
    ("VWAP_TICK_PROXY_MOMENTUM", "vwap-tick-proxy-momentum-v2", "BROKER_TICK_PROXY"),
    ("OPENING_RANGE_BREAKOUT", "session-opening-range-v1", "COMPLETED_CANDLE_SESSION_RULE"),
    ("VOLUME_PROFILE_PROXY_AUCTION", "close-bucket-tick-proxy-profile-v1", "PROXY_NOT_TRADE_AT_PRICE"),
    ("ORDER_FLOW_FUTURES_CONFIRMATION", "licensed-futures-flow-gate-v1", "LICENSED_FUTURES_DATA_REQUIRED"),
)


def evaluate_historical_signals(candles: list[Candle]) -> list[HistoricalSignal]:
    """Evaluate independent strategies using only data known at each candle close."""
    values = completed_candles(candles)
    signals: list[HistoricalSignal] = []
    cooldown_until: dict[tuple[StrategyId, Direction], int] = {}
    evaluators = (
        ("PRICE_STRUCTURE_BASELINE", "price-structure-baseline-v1", _direction_from_price_baseline),
        ("ICT_LIQUIDITY_REVERSAL", "ict-liquidity-reversal-v1", _direction_from_ict),
        ("MOMENTUM_CONTINUATION", "momentum-continuation-v1", _direction_from_momentum),
        ("M5_TREND_PULLBACK", "m5-trend-pullback-v1", _direction_from_m5_pullback),
        ("LIQUIDITY_SWEEP_PROXY", "liquidity-sweep-proxy-v1", _direction_from_liquidity_sweep_proxy),
        ("VWAP_TICK_PROXY_MOMENTUM", "vwap-tick-proxy-momentum-v2", _direction_from_vwap_tick_proxy),
        ("OPENING_RANGE_BREAKOUT", "session-opening-range-v1", _direction_from_opening_range),
    )
    for index in range(LOOKBACK_BARS - 1, len(values)):
        # Each rule has a bounded 80-bar context. Recomputing the entire prior
        # dataset here would be quadratic within another scan and makes a local
        # 1,000-candle research run needlessly slow without adding evidence.
        history = values[max(0, index - LOOKBACK_BARS + 1):index + 1]
        snapshot = analyze_completed_candles(history, TIMEFRAME)
        for strategy_id, version, evaluator in evaluators:
            if strategy_id == "ICT_LIQUIDITY_REVERSAL":
                direction = evaluator(snapshot, history[-1])
            elif strategy_id == "OPENING_RANGE_BREAKOUT":
                direction = evaluator(history)
            elif strategy_id == "VWAP_TICK_PROXY_MOMENTUM":
                direction = evaluator(snapshot, history, activity_history=values[max(0, index-ACTIVITY_BASELINE_BARS+1):index+1])
            else:
                direction = evaluator(snapshot, history)
            if direction is None or index < cooldown_until.get((strategy_id, direction), -1):
                continue
            signals.append(HistoricalSignal(
                strategy_id=strategy_id,
                strategy_version=version,
                direction=direction,
                known_at_index=index,
                source_bar_time=history[-1].open_time_utc,
                reason_codes=("COMPLETED_CANDLES_ONLY", "DECISION_TIME_REPLAY", "RESEARCH_ONLY"),
            ))
            cooldown_until[(strategy_id, direction)] = index + HOLD_BARS
    return signals


def run_backtest(candles: list[Candle], point: float | None) -> tuple[list[StrategyBacktestResult], list[BacktestTrade], tuple[str, ...]]:
    """Run a conservative close-to-next-open, fixed-horizon historical replay.

    It models only broker-recorded candle spread. Commission and fill slippage
    are deliberately *not* estimated; affected net metrics remain unavailable.
    """
    values = validated_archive(candles)
    if values is None:
        return [], [], ("ARCHIVE_PRICE_OR_TIME_INVALID", "NO_BACKTEST_PERFORMANCE_CLAIM")
    if len(values) < LOOKBACK_BARS + HOLD_BARS:
        return [], [], ("HISTORY_INSUFFICIENT", "NO_BACKTEST_PERFORMANCE_CLAIM")

    signals = evaluate_historical_signals(values)
    segments = contiguous_segment_ids(values)
    trades: list[BacktestTrade] = []
    gap_excluded = False
    for signal in signals:
        entry_index = signal.known_at_index + 1
        exit_index = entry_index + HOLD_BARS - 1
        if exit_index >= len(values):
            continue
        if segments[signal.known_at_index] != segments[exit_index]:
            gap_excluded = True
            continue
        entry, exit_candle = values[entry_index], values[exit_index]
        side = 1 if signal.direction == "LONG" else -1
        price_change = side * (exit_candle.close - entry.open)
        gross_points = price_change / point if valid_point(point) else None
        gross_points = gross_points if gross_points is not None and isfinite(gross_points) else None
        spread_cost_points = recorded_cost(entry.spread_points, point)
        net_points = gross_points - spread_cost_points if spread_cost_points is not None and gross_points is not None else None
        trades.append(BacktestTrade(
            strategy_id=signal.strategy_id, direction=signal.direction, known_at_index=signal.known_at_index,
            entry_index=entry_index, exit_index=exit_index, gross_points=gross_points,
            net_points=net_points, spread_cost_points=spread_cost_points,
            gross_price_change=price_change,
        ))

    results: list[StrategyBacktestResult] = []
    for strategy_id, version, source_label in STRATEGY_CATALOG:
        strategy_signals = [signal for signal in signals if signal.strategy_id == strategy_id]
        strategy_trades = [trade for trade in trades if trade.strategy_id == strategy_id]
        cost_complete = bool(strategy_trades) and all(trade.net_points is not None for trade in strategy_trades)
        results.append(StrategyBacktestResult(
            strategy_id=strategy_id, strategy_version=version,
            observed_signals=len(strategy_signals), completed_trials=len(strategy_trades),
            gross_wins=sum(trade.gross_price_change > 0 for trade in strategy_trades),
            gross_losses=sum(trade.gross_price_change < 0 for trade in strategy_trades),
            gross_points=sum(trade.gross_points for trade in strategy_trades) if valid_point(point) and all(trade.gross_points is not None for trade in strategy_trades) else None,
            net_points=sum(trade.net_points for trade in strategy_trades) if cost_complete else None,
            reason_codes=(
                "COMPLETED_CANDLES_ONLY", "NEXT_BAR_ENTRY", "FIXED_HORIZON_EXIT",
                "BROKER_SPREAD_ONLY" if cost_complete else "COSTS_INCOMPLETE",
                "SPREAD_ADJUSTED_NOT_NET_PNL",
                source_label,
                "COMMISSION_UNAVAILABLE", "NO_ORDER_EXECUTION",
            ),
        ))
    return results, trades, (
        "BACKTEST_RESEARCH_ONLY", "SPREAD_ADJUSTED_NOT_NET_PNL", "COMMISSION_UNAVAILABLE",
        *(("POINT_VALUE_UNAVAILABLE",) if not valid_point(point) else ()),
        *(("DISCONTINUOUS_TRIALS_EXCLUDED",) if gap_excluded else ()), "NO_ORDER_EXECUTION",
    )
