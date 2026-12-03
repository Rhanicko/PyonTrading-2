"""Offline outcome diagnostics. Candle returns are not broker fills or net P&L."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from math import isfinite, log, sqrt
from random import Random

from app.schemas.market import Candle


def evaluate_horizons(rows: list[dict], candles: list[Candle], *, now: datetime) -> list[dict]:
    bars = [bar for bar in candles if bar.completed and bar.open_time_utc + timedelta(minutes=5) <= now]
    if any(a.open_time_utc >= b.open_time_utc for a, b in zip(bars, bars[1:])):
        raise ValueError("ARCHIVE_MUST_BE_ORDERED_AND_UNIQUE")
    indexes = {bar.open_time_utc: index for index, bar in enumerate(bars)}
    candidates = []
    timing_excluded = 0
    for row in rows:
        vote = (row["response"].get("strategy_ensemble") or {}).get("decision")
        inputs = row.get("inputs", {})
        completed = [Candle.model_validate(bar) for bar in inputs.get("windows", {}).get("M5", {}).get("candles", []) if bar["completed"]]
        point = inputs.get("quote", {}).get("point")
        if vote not in {"WATCH_LONG", "WATCH_SHORT"} or not completed or not point or not isfinite(point) or point <= 0:
            continue
        known_at = datetime.fromisoformat(inputs["observed_at_utc"]) if inputs.get("observed_at_utc") else None
        close_at = completed[-1].open_time_utc + timedelta(minutes=5)
        if known_at is None or not 0 <= (known_at - close_at).total_seconds() <= 60:
            timing_excluded += 1
            continue
        candidates.append((completed[-1].open_time_utc, 1 if vote == "WATCH_LONG" else -1, point, row))
    results = []
    for minutes in (15, 60, 240):
        gross, net_spread, stressed = [], [], []
        last_exit = None
        missing = overlap = 0
        cohorts = defaultdict(list)
        for anchor, sign, point, row in sorted(candidates, key=lambda item: item[0]):
            if last_exit is not None and anchor < last_exit:
                overlap += 1
                continue
            index = indexes.get(anchor)
            end_index = index + minutes // 5 if index is not None else len(bars)
            if end_index >= len(bars) or any(b.open_time_utc - a.open_time_utc != timedelta(minutes=5) for a, b in zip(bars[index:end_index], bars[index + 1:end_index + 1])):
                missing += 1
                continue
            end = bars[end_index]
            # The archived input is the original denominator, not a revised archive value.
            frozen = [item for item in row["inputs"]["windows"]["M5"]["candles"] if item["completed"]][-1]
            value = sign * (end.close - frozen["close"]) / point
            gross.append(value)
            spread = frozen.get("spread_points")
            if spread is not None and isfinite(spread) and spread >= 0:
                net_spread.append(value - spread)
                stressed.append(value - 2 * spread)
            regime = row["response"].get("session_regime") or {}
            cohorts[(regime.get("session_label", "UNKNOWN"), regime.get("market_regime", "UNKNOWN"))].append(value)
            last_exit = end.open_time_utc
        complete = bool(gross) and len(net_spread) == len(gross)
        results.append({
            "minutes": minutes, "labelled": len(gross), "unresolved_or_gapped": missing, "overlap_excluded": overlap,
            "decision_timing_excluded": timing_excluded,
            "gross_points": sum(gross) if gross else None,
            "spread_adjusted_points": sum(net_spread) if complete else None,
            "double_spread_points": sum(stressed) if complete else None,
            "net_points": None, "costs_state": "COMMISSION_SLIPPAGE_FINANCING_UNAVAILABLE",
            "block_mean_interval_95": block_mean_interval(net_spread if complete else gross),
            "interval_basis": "SPREAD_ADJUSTED_NOT_NET" if complete else "GROSS_NOT_NET",
            "basis": "COMPLETED_CLOSE_RETURN_NOT_EXECUTION", "probability": None,
            "cohorts": [{"session": key[0], "regime": key[1], "labels": len(values), "gross_points": sum(values)} for key, values in sorted(cohorts.items())],
        })
    return results


def block_mean_interval(values: list[float]) -> list[float] | None:
    """Reproducible moving-block bootstrap, not an IID win-probability interval."""
    if len(values) < 30 or not all(isfinite(value) for value in values):
        return None
    random = Random(1729)
    block = max(2, int(sqrt(len(values))))
    means = []
    for _ in range(500):
        sample = []
        while len(sample) < len(values):
            start = random.randrange(len(values) - block + 1)
            sample.extend(values[start:start + block])
        means.append(sum(sample[:len(values)]) / len(values))
    means.sort()
    return [means[12], means[487]]


def probability_report(rows: list[dict], *, as_of: datetime) -> dict:
    eligible = []
    for row in rows:
        p, y = row["probability"], row["outcome"]
        if not isfinite(p) or not 0 <= p <= 1 or y not in (0, 1):
            raise ValueError("INVALID_PROBABILITY_OR_BINARY_OUTCOME")
        if not row["trained_until"] < row["predicted_at"] < row["resolved_at"]:
            raise ValueError("FORECAST_CHRONOLOGY_INVALID")
        if row["resolved_at"] <= as_of:
            eligible.append((p, y))
    n = len(eligible)
    bins = []
    for index in range(10):
        values = [(p, y) for p, y in eligible if min(int(p * 10), 9) == index]
        if not values:
            continue
        count, frequency = len(values), sum(y for _, y in values) / len(values)
        z = 1.959963984540054
        center = (frequency + z * z / (2 * count)) / (1 + z * z / count)
        half = z * sqrt(frequency * (1 - frequency) / count + z * z / (4 * count * count)) / (1 + z * z / count)
        bins.append({"count": count, "mean_probability": sum(p for p, _ in values) / count,
                     "observed_frequency": frequency, "wilson_95": [max(0, center - half), min(1, center + half)]})
    return {
        "state": "REVIEW_REQUIRED" if n >= 30 else "INSUFFICIENT_LABELS", "labels": n,
        "brier_score": sum((p - y) ** 2 for p, y in eligible) / n if n else None,
        "log_loss": -sum(y * log(max(p, 1e-15)) + (1 - y) * log(max(1 - p, 1e-15)) for p, y in eligible) / n if n else None,
        "bins": bins, "live_probability": None,
        "limitations": ["CHRONOLOGY_CHECK_NOT_PROOF_OF_INDEPENDENCE", "DEPENDENT_LABELS_REQUIRE_BLOCK_UNCERTAINTY", "NO_AUTOMATIC_PROMOTION"],
    }
