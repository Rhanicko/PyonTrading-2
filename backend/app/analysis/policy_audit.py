"""Full recorded-policy shadow diagnostics. No fills, orders or model promotion."""
from collections import Counter, defaultdict
from bisect import bisect_left, bisect_right
from datetime import datetime, timedelta
from math import isfinite

from app.analysis.intelligence_validation import block_mean_interval
from app.analysis.duration_diagnostics import evaluate_duration_diagnostics
from app.services.signal_outcomes import OUTCOME_VERSION, assess_levels

TARGET_VERSION = "bid-reference-one-spread-close-v2"


def recorded_spread_movement(row, close):
    quote = row["inputs"].get("quote", {})
    bid, point, spread = quote.get("bid"), quote.get("point"), quote.get("spread_points")
    if bid is None or point is None or spread is None or not all(isfinite(v) for v in (bid, point, spread, close)) or bid <= 0 or point <= 0 or spread < 0:
        return None
    sign = 1 if row["response"]["strategy_ensemble"]["decision"] == "WATCH_LONG" else -1
    # A consistent bid-reference scenario. Actual exit quote, fills and fees remain unknown.
    return sign*(close-bid)/point-spread


def evaluate_policy(rows, candles, *, now: datetime, windows: list[dict], extra_cost_points: float, horizon_minutes: int = 60) -> dict:
    if horizon_minutes not in (15, 60, 240):
        raise ValueError("UNSUPPORTED_OBSERVATION_HORIZON")
    if not isfinite(extra_cost_points) or not 0 <= extra_cost_points <= 10000:
        raise ValueError("INVALID_HYPOTHETICAL_COST")
    eligible, withheld, prospective = [], 0, set()
    for row in rows:
        known = datetime.fromisoformat(row["observed_at_utc"])
        protected = [w for w in windows if datetime.fromisoformat(w["start_utc"]) <= known < datetime.fromisoformat(w["end_utc"])]
        if any(now < datetime.fromisoformat(w["end_utc"]) and known < datetime.fromisoformat(w["end_utc"])
               and known + timedelta(minutes=horizon_minutes) > datetime.fromisoformat(w["start_utc"]) for w in windows):
            withheld += 1
            continue
        response = row["response"]
        watch = response.get("live_research_watch") or {}
        proof = watch.get("signal_proof") or {}
        checks = proof.get("checks") or []
        decision = (response.get("strategy_ensemble") or {}).get("decision")
        if known > now or decision not in {"WATCH_LONG", "WATCH_SHORT"} or (response.get("top_down") or {}).get("state") != "CONFIRMED":
            continue
        if proof.get("publication_state") != "ELIGIBLE" or not checks or not all(c["passed"] for c in checks) or not watch.get("reference_levels"):
            continue
        eligible.append((known, row))
        if any(w["policy_version"] == row["inputs"]["policy_version"] and datetime.fromisoformat(w["frozen_at_utc"]) < datetime.fromisoformat(w["start_utc"]) for w in protected):
            prospective.add(row["record_id"])
    labels, overlaps, clusters, pending = Counter(), 0, 0, 0
    cohorts = defaultdict(lambda: {"exposures": 0, "labelled": 0, "outcomes": Counter()})
    points, eligible_published, next_free, prospective_labels = [], 0, None, 0
    observations, duration_rows = [], []
    bars = sorted((bar for bar in candles if bar.completed and bar.open_time_utc + timedelta(minutes=1) <= now), key=lambda bar: bar.open_time_utc)
    duplicate_times = len({bar.open_time_utc for bar in bars}) != len(bars)
    times = [bar.open_time_utc for bar in bars]
    for known, row in sorted(eligible, key=lambda pair: pair[0]):
        if next_free is not None and known < next_free:
            overlaps += 1
            continue
        watch = row["response"]["live_research_watch"]
        levels = watch["reference_levels"]
        anchor = datetime.fromisoformat(levels["source_candle_close_utc"])
        end = anchor + timedelta(minutes=horizon_minutes)
        next_free = end
        clusters += 1
        eligible_published += bool(row.get("published"))
        regime = row["response"].get("session_regime") or {}
        cohort = cohorts[(regime.get("session_label", "UNKNOWN"), regime.get("market_regime", "UNKNOWN"), regime.get("volatility_regime", "UNKNOWN"))]
        cohort["exposures"] += 1
        entry = {"provided_at_utc": known, "expires_at_utc": watch.get("expires_at_utc"),
            "reference_levels": levels, "decision": row["response"]["strategy_ensemble"]["decision"]}
        subset = bars[bisect_left(times, known):bisect_right(times, end)]
        outcome = assess_levels(entry, subset, timeframe="M1", now=now, horizon_minutes=horizon_minutes)
        duration_rows.append({"known_at_utc": known, "tracking_end_utc": end,
            "outcome": {**outcome, "coverage_state": "GAPS"} if duplicate_times else outcome})
        quote = row["inputs"].get("quote", {})
        point, spread = quote.get("point"), quote.get("spread_points")
        risk = abs(levels["entry"] - levels["stop_loss"])
        spread_ratio = spread * point / risk if point and risk and spread is not None and isfinite(spread) and spread >= 0 else None
        quote_time = quote.get("observed_at_utc")
        observations.append({"record_id": row["record_id"], "decision_id": (row["response"].get("decision_trace") or {}).get("decision_id"),
            "policy_version": row["inputs"]["policy_version"], "known_at_utc": known.isoformat(),
            "tracking_end_utc": end.isoformat(), "state": outcome["state"], "coverage_state": outcome["coverage_state"],
            "first_barrier": outcome["first_barrier"], "observed_bars": outcome["observed_bars"], "expected_bars": outcome["expected_bars"],
            "spread_to_reference_risk": spread_ratio, "publication_delay_seconds": (known - anchor).total_seconds(),
            "quote_observation_age_seconds": (known - datetime.fromisoformat(quote_time)).total_seconds() if quote_time else None,
            "review_state": outcome["review_state"]})
        if now < end or outcome["coverage_state"] != "COMPLETE" or duplicate_times:
            pending += 1
            continue
        labels[outcome["state"]] += 1
        cohort["labelled"] += 1
        cohort["outcomes"][outcome["state"]] += 1
        prospective_labels += row["record_id"] in prospective
        # A fixed-horizon close movement, deliberately NOT TP/SL execution P&L.
        last = next((bar for bar in reversed(subset) if bar.open_time_utc + timedelta(minutes=1) == end), None)
        value = recorded_spread_movement(row, last.close) if last else None
        if value is not None:
            points.append(value)
    labelled = sum(labels.values())
    complete_cost_proxy = bool(labelled) and len(points) == labelled
    return {"state": "REVIEW_REQUIRED" if labelled else "INSUFFICIENT_DATA", "scope": "FULL_FROZEN_POLICY_ELIGIBLE_SETUPS_M1_THRESHOLDS",
        "observed_at_utc": now.isoformat(), "horizon_minutes": horizon_minutes,
        "outcome_label_version": OUTCOME_VERSION if horizon_minutes == 60 else f"price-level-observation-v2-{horizon_minutes}m", "observations": observations,
        "evaluated": len(rows), "eligible": len(eligible), "exposure_clusters": clusters, "overlap_excluded": overlaps,
        "labelled": labelled, "unresolved_or_gapped": pending, "outcomes": dict(labels), "published_clusters": eligible_published,
        "reserved_rows_withheld": withheld, "prospective_labels": prospective_labels,
        "hypothetical_cost_stress": [{"extra_points_per_observation": cost,
            "close_movement_points_after_spread_and_stress": sum(points) - cost * len(points) if complete_cost_proxy else None}
            for cost in (0, extra_cost_points, extra_cost_points * 2)],
        "cost_proxy_observations": len(points), "cost_scenario_version": TARGET_VERSION,
        "duration_diagnostics": evaluate_duration_diagnostics(duration_rows, as_of=now),
        "cost_price_basis": "DECISION_BID_TO_BAR_CLOSE_ONE_RECORDED_SPREAD_SCENARIO_NOT_EXECUTION",
        "costs_state": "COMMISSION_SLIPPAGE_FINANCING_UNKNOWN", "net_profit": None,
        "block_mean_interval_95_points": block_mean_interval(points) if complete_cost_proxy else None,
        "confidence": {"state": "NOT_ESTABLISHED", "live_probability": None, "independent_exposures": clusters,
            "minimum_diagnostic_labels": 30, "adequate_sample": labelled >= 30, "stored_probability_forecasts": 0,
            "brier_score": None, "reason_codes": ["NO_STORED_PROBABILITY_FORECASTS", "OBSERVATIONAL_CLUSTERS_NOT_PROVEN_INDEPENDENT", "NO_AUTOMATIC_PROMOTION"]},
        "cohorts": [{"session": key[0], "regime": key[1], "volatility": key[2], **value, "outcomes": dict(value["outcomes"])} for key, value in sorted(cohorts.items())],
        "limitations": ["CANDLE_TOUCH_NOT_FILL", "FIXED_HORIZON_EXPOSURE_CLUSTER_HEURISTIC", "HYPOTHETICAL_EXTRA_COSTS_NOT_ACTUAL_FEES", "INSPECTED_HISTORY_NOT_NEW_HOLDOUT", "NO_ORDER_EXECUTION"], "promotion": "NOT_APPROVED"}
