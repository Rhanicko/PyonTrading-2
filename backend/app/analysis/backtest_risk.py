"""Fixed, review-only risk stress. No fitted thresholds or live publication vote."""
from math import ceil, isfinite

from app.analysis.backtesting import STRATEGY_CATALOG, TIMEFRAME, recorded_cost, validated_archive, valid_point

SCENARIOS = (("recorded_spread", 1, 0, 0), ("double_spread", 2, 0, 0),
             ("double_spread_plus_10_points", 2, 10, 0), ("one_bar_delay_double_spread", 2, 0, 1))
MIN_TAIL_SAMPLE = 30


def _scenario(bars, trials, point, end, definition):
    name, multiplier, extra, delay = definition
    outcomes, excluded, missing = [], 0, 0
    for trial in trials:
        entry, exit = trial.entry_index + delay, trial.exit_index + delay
        if exit >= end or any(bars[i+1].open_time_utc-bars[i].open_time_utc != TIMEFRAME
                              for i in range(trial.known_at_index, exit)):
            excluded += 1
            continue
        cost = recorded_cost(bars[entry].spread_points, point)
        if cost is None:
            missing += 1
            continue
        side = 1 if trial.direction == "LONG" else -1
        value = side*(bars[exit].close-bars[entry].open)/point-multiplier*cost-extra
        if not isfinite(value):
            missing += 1
            continue
        outcomes.append(value)
    complete = bool(outcomes) and not missing
    equity = peak = drawdown = 0.0
    streak = longest = 0
    for value in outcomes:
        equity += value
        peak = max(peak, equity)
        drawdown = max(drawdown, peak-equity)
        streak = streak+1 if value < 0 else 0
        longest = max(longest, streak)
    tail = sorted(outcomes)[:max(1, ceil(len(outcomes)*.05))]
    return {"scenario": name, "usable_observations": len(outcomes), "missing_cost_observations": missing,
            "horizon_or_gap_excluded": excluded, "mean_spread_adjusted_points": sum(outcomes)/len(outcomes) if complete else None,
            "max_drawdown_points": drawdown if complete else None,
            "longest_adverse_streak": longest if complete else None,
            "observed_worst_5pct_mean_points": sum(tail)/len(tail) if complete and len(outcomes) >= MIN_TAIL_SAMPLE else None,
            "net_pnl": None}


def _partition(bars, trials, point, name, start, end):
    rows = [t for t in trials if start <= t.known_at_index and t.exit_index < end]
    adverse, favorable = [], []
    for trial in rows:
        entry = bars[trial.entry_index].open
        future = bars[trial.entry_index:trial.exit_index+1]
        high, low = max(b.high for b in future), min(b.low for b in future)
        adverse.append(max(0, entry-low if trial.direction == "LONG" else high-entry))
        favorable.append(max(0, high-entry if trial.direction == "LONG" else entry-low))
    return {"partition": name, "observations": len(rows),
            "max_adverse_excursion_price": max(adverse) if adverse else None,
            "max_favorable_excursion_price": max(favorable) if favorable else None,
            "empirical_mae_p95_price": sorted(adverse)[ceil(.95*len(adverse))-1] if len(adverse) >= MIN_TAIL_SAMPLE else None,
            "tail_state": "DESCRIPTIVE_NOT_PREDICTIVE" if len(rows) >= MIN_TAIL_SAMPLE else "INSUFFICIENT_TAIL_SAMPLE",
            "scenarios": [_scenario(bars, rows, point, end, scenario) for scenario in SCENARIOS]}


def build_risk_report(candles, trades, point):
    bars = validated_archive(candles)
    report = {"version": "m5-fixed-risk-stress-v1", "state": "REVIEW_REQUIRED", "promotion": "NOT_APPROVED",
              "registered_scenarios": [s[0] for s in SCENARIOS], "point_available": valid_point(point),
              "strategies": [], "net_pnl": None,
              "limitations": ["PRICE_ONLY_NOT_FULL_PUBLICATION_POLICY", "COMMISSION_SLIPPAGE_SWAP_UNKNOWN",
                  "NON_OVERLAPPING_PER_STRATEGY_NOT_INDEPENDENT_MARKET_SAMPLES", "DRAWDOWN_POINTS_NOT_ACCOUNT_EQUITY",
                  "FIXED_SCENARIOS_NOT_FITTED_FILTER", "INSPECTED_HISTORY_NOT_NEW_HOLDOUT", "NO_ORDER_EXECUTION"]}
    if not bars:
        return {**report, "state": "DATA_UNAVAILABLE"}
    splits = (("training", 0, int(.6*len(bars))), ("validation", int(.6*len(bars)), int(.8*len(bars))),
              ("held_out", int(.8*len(bars)), len(bars)))
    for strategy, _, _ in STRATEGY_CATALOG:
        candidates = sorted([t for t in trades if t.strategy_id == strategy], key=lambda t: (t.entry_index, t.exit_index))
        accepted, last_exit, overlap, invalid = [], -1, 0, 0
        for trial in candidates:
            if (not 0 <= trial.known_at_index < trial.entry_index <= trial.exit_index < len(bars)
                or trial.direction not in {"LONG", "SHORT"}
                or any(bars[i+1].open_time_utc-bars[i].open_time_utc != TIMEFRAME for i in range(trial.known_at_index, trial.exit_index))):
                invalid += 1
                continue
            if trial.entry_index <= last_exit:
                overlap += 1
                continue
            accepted.append(trial)
            last_exit = trial.exit_index
        partitions = [_partition(bars, accepted, point, *split) for split in splits]
        report["strategies"].append({"strategy_id": strategy, "overlap_excluded": overlap, "invalid_or_gap_excluded": invalid,
            "boundary_excluded": len(accepted)-sum(p["observations"] for p in partitions), "partitions": partitions})
    return report
