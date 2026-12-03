"""Retrospective price-level evidence, never broker fills, orders, or P&L.

Review expiry and the fixed one-hour observation horizon are independent.
Only fully post-publication, completed source bars may establish a touch.
OHLC cannot establish tick ordering or executable bid/ask-side fills.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from math import ceil, isfinite
from pathlib import Path

from app.schemas.market import Candle
from app.storage.database import read_recent_signal_history, read_signal_candle_window


OUTCOME_VERSION = "price-level-observation-v1"
HORIZON = timedelta(hours=1)


def load_lifetime_followups(path: Path, entry: dict, *, now: datetime) -> list[dict]:
    """Read bounded source-scoped archive once per timeframe; no live provider access."""
    horizons = (15, 60, 240, 1440)
    try:
        published = _date(entry["provided_at_utc"])
        anchor = _date(entry["reference_levels"]["source_candle_close_utc"])
        now = _date(now)
        if not entry.get("broker_server") or not entry.get("symbol"):
            raise ValueError("SOURCE_IDENTITY_UNAVAILABLE")
        end = min(anchor + timedelta(minutes=max(horizons)), now)
        windows = {frame: read_signal_candle_window(path, symbol=entry["symbol"], broker_server=entry["broker_server"],
            timeframe=frame, start=published, end=end, limit=1441) for frame in ("M1", "M5")}
    except (KeyError, TypeError, ValueError, OverflowError):
        windows = {"M1": [], "M5": []}
    results = []
    for horizon in horizons:
        candidates = [assess_levels(entry, windows[frame], timeframe=frame, now=now, horizon_minutes=horizon)
                      for frame in ("M1", "M5")]
        complete = next((item for item in candidates if item["coverage_state"] == "COMPLETE"), None)
        outcome = complete or max(candidates, key=lambda item: (item["observed_bars"] / max(1, item["expected_bars"]), item["timeframe"] == "M1"))
        if not entry.get("broker_server") or not entry.get("symbol"):
            outcome["state"] = "UNAVAILABLE"
            outcome["coverage_state"] = "UNAVAILABLE"
            outcome["reason_codes"].append("SOURCE_IDENTITY_UNAVAILABLE")
        results.append({"horizon_minutes": horizon, "outcome": outcome})
    return results


def _date(value) -> datetime:
    result = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(result, datetime) or result.tzinfo is None:
        raise ValueError("UTC_TIMESTAMP_REQUIRED")
    return result.astimezone(UTC)


def assess_levels(entry: dict, candles: list[Candle], *, timeframe: str, now: datetime, horizon_minutes: int = 60) -> dict:
    """Describe thresholds observed in OHLC, without inventing an intrabar path."""
    result = {
        "label_version": OUTCOME_VERSION if horizon_minutes == 60 else f"price-level-observation-v2-{horizon_minutes}m", "state": "UNAVAILABLE", "review_state": "UNKNOWN",
        "source": "MT5_COMPLETED_BROKER_CANDLES", "timeframe": timeframe,
        "tracking_end_utc": None, "observed_through_utc": None,
        "entry_touched_at_utc": None, "tp1_touched_at_utc": None,
        "tp2_touched_at_utc": None, "stop_touched_at_utc": None,
        "first_barrier": "NONE", "coverage_state": "UNAVAILABLE",
        "expected_bars": 0, "observed_bars": 0, "excluded_prefix_seconds": 0,
        "favorable_excursion_r": None, "adverse_excursion_r": None,
        "reason_codes": ["PRICE_TOUCH_NOT_FILL", "COSTS_AND_TICK_SEQUENCE_UNVERIFIED"],
    }
    try:
        published = _date(entry["provided_at_utc"])
        expiry = entry.get("expires_at_utc")
        if expiry:
            result["review_state"] = "EXPIRED" if now >= _date(expiry) else "CURRENT"
        levels = entry["reference_levels"]
        price, stop, tp1, tp2 = [float(levels[key]) for key in ("entry", "stop_loss", "take_profit_1", "take_profit_2")]
        long = entry["decision"] == "WATCH_LONG"
        if entry["decision"] not in {"WATCH_LONG", "WATCH_SHORT"} or not all(isfinite(p) and p > 0 for p in (price, stop, tp1, tp2)):
            raise ValueError("INVALID_LEVELS")
        if not (stop < price < tp1 < tp2 if long else stop > price > tp1 > tp2):
            raise ValueError("UNORDERED_LEVELS")
        anchor = _date(levels["source_candle_close_utc"])
        if horizon_minutes not in (15, 60, 240, 1440):
            raise ValueError("UNSUPPORTED_OBSERVATION_HORIZON")
        end = anchor + timedelta(minutes=horizon_minutes)
        if published < anchor or published >= end or timeframe not in {"M1", "M5"}:
            raise ValueError("INVALID_OBSERVATION_WINDOW")
    except (KeyError, TypeError, ValueError, OverflowError):
        result["reason_codes"].append("FROZEN_LEVELS_OR_TIMESTAMPS_UNAVAILABLE")
        return result
    step = 60 if timeframe == "M1" else 300
    start = datetime.fromtimestamp(ceil(published.timestamp() / step) * step, UTC)
    end_bound = min(end, now)
    duration = timedelta(seconds=step)
    expected = max(0, int((end_bound - start).total_seconds()) // step)
    # Reject partial publication bars, forming bars, future closes and duplicates.
    available = {bar.open_time_utc: bar for bar in candles
                 if bar.completed and start <= bar.open_time_utc
                 and bar.open_time_utc + duration <= end_bound
                 and all(isfinite(p) and p > 0 for p in (bar.open, bar.high, bar.low, bar.close))
                 and bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high}
    expected_opens = [start + duration * i for i in range(expected)]
    bars = [available[opened] for opened in expected_opens if opened in available]
    prefix = int((start - published).total_seconds())
    result.update(tracking_end_utc=end, expected_bars=expected, observed_bars=len(bars),
                  excluded_prefix_seconds=prefix,
                  coverage_state="COMPLETE" if len(bars) == expected and expected else "GAPS" if expected else "PENDING",
                  observed_through_utc=bars[-1].open_time_utc + duration if bars else None)
    if prefix:
        result["reason_codes"].append("PARTIAL_PUBLICATION_BAR_EXCLUDED")
    for bar in bars:
        closed = bar.open_time_utc + duration
        touches = {
            "entry": bar.low <= price <= bar.high,
            "tp1": bar.high >= tp1 if long else bar.low <= tp1,
            "tp2": bar.high >= tp2 if long else bar.low <= tp2,
            "stop": bar.low <= stop if long else bar.high >= stop,
        }
        for name, touched in touches.items():
            key = f"{name}_touched_at_utc"
            if touched and result[key] is None:
                result[key] = closed
    first_tp, first_sl, second_tp = (result[key] for key in ("tp1_touched_at_utc", "stop_touched_at_utc", "tp2_touched_at_utc"))
    if first_tp and first_sl and first_tp == first_sl:
        state, first = "AMBIGUOUS", "AMBIGUOUS"
    elif first_sl and (not first_tp or first_sl < first_tp):
        state, first = "SL_TOUCHED", "SL"
    elif first_tp:
        first = "TP1"
        state = ("AMBIGUOUS" if second_tp and first_sl == second_tp else
                 "TP2_TOUCHED" if second_tp and (not first_sl or second_tp < first_sl) else
                 "TP1_THEN_SL" if first_sl else "TP1_TOUCHED")
    else:
        state, first = ("HORIZON_ENDED" if now >= end else "TRACKING"), "NONE"
    result["first_barrier"] = first
    if not bars:
        state = "AWAITING_DATA"
    if expected and len(bars) != expected:
        state = "DATA_GAP"
        result["reason_codes"].append("MISSING_COMPLETED_BARS")
    if state == "AMBIGUOUS":
        result["reason_codes"].append("INTRABAR_ORDER_UNKNOWN")
    if bars:
        risk = abs(price - stop)
        favorable = max((bar.high - price if long else price - bar.low) for bar in bars)
        adverse = max((price - bar.low if long else bar.high - price) for bar in bars)
        result.update(favorable_excursion_r=round(max(0, favorable) / risk, 4),
                      adverse_excursion_r=round(max(0, adverse) / risk, 4))
    result["state"] = state
    return result


def load_level_outcome(path: Path, entry: dict, *, now: datetime) -> dict:
    """Prefer complete M1 evidence, otherwise retain the broader M5 archive."""
    if not entry.get("broker_server") or not entry.get("symbol"):
        result = assess_levels({**entry, "reference_levels": None}, [], timeframe="M5", now=now)
        result["reason_codes"].append("SOURCE_IDENTITY_UNAVAILABLE")
        return result
    try:
        published = _date(entry["provided_at_utc"])
        end = _date(entry["reference_levels"]["source_candle_close_utc"]) + HORIZON
    except (KeyError, TypeError, ValueError):
        return assess_levels(entry, [], timeframe="M5", now=now)
    candidates = []
    for timeframe in ("M1", "M5"):
        candles = read_signal_candle_window(path, symbol=entry["symbol"], broker_server=entry["broker_server"],
            timeframe=timeframe, start=published, end=min(end, now))
        outcome = assess_levels(entry, candles, timeframe=timeframe, now=now)
        candidates.append(outcome)
        if outcome["coverage_state"] == "COMPLETE":
            return outcome
    return max(candidates, key=lambda item: (item["observed_bars"] / max(1, item["expected_bars"]), item["timeframe"] == "M1"))


def summarize_outcomes(entries: list[dict]) -> dict:
    automatic = [entry for entry in entries if entry.get("signal_kind") == "AUTOMATIC"]
    groups: dict[tuple, datetime] = {}
    clusters = 0
    for entry in sorted(automatic, key=lambda item: _date(item["provided_at_utc"])):
        key = (entry.get("broker_server"), entry.get("symbol"))
        opened = _date(entry["provided_at_utc"])
        if key not in groups or opened >= groups[key]:
            clusters += 1
        groups[key] = opened + HORIZON
    states = [entry.get("level_outcome", {}).get("state", "UNAVAILABLE") for entry in automatic]
    counts = {state: states.count(state) for state in sorted(set(states))}
    directional = [entry.get("forward_outcome") or {} for entry in automatic]
    reasons = ["PRICE_TOUCH_NOT_FILL", "NO_AUTOMATIC_MODEL_PROMOTION"]
    if clusters < len(automatic):
        reasons.append("OVERLAPPING_SIGNALS_NOT_INDEPENDENT")
    return {"automatic_signals": len(automatic), "overlapping_clusters": clusters,
        "favorable_closes": sum(item.get("directional_state") == "FAVORABLE" for item in directional),
        "adverse_closes": sum(item.get("directional_state") == "ADVERSE" for item in directional),
        "outcome_counts": counts, "performance_state": "INSUFFICIENT_INDEPENDENT_EVIDENCE" if clusters < 30 else "REQUIRES_CHRONOLOGICAL_COST_VALIDATION",
        "reason_codes": reasons}


def enrich_signal_history(path: Path, *, symbol: str | None, broker_server: str | None,
                          now: datetime, limit: int, offset: int = 0) -> tuple[list[dict], dict]:
    entries = read_recent_signal_history(path, symbol=symbol, limit=limit + 1, offset=offset, broker_server=broker_server)
    if not broker_server or not symbol:
        entries = [entry for entry in entries if entry["signal_kind"] != "AUTOMATIC"]
    more = len(entries) > limit
    entries = entries[:limit]
    for entry in entries:
        if entry["signal_kind"] == "AUTOMATIC":
            entry["level_outcome"] = load_level_outcome(path, entry, now=now)
    summary = summarize_outcomes(entries)
    summary.update(offset=offset, has_more=more, scope="CURRENT_PAGE_SAME_BROKER")
    return entries, summary
