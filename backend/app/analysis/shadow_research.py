"""Versioned, offline comparisons of frozen evidence. Never a publication voter.

Targets are broker price observations, not fills, account returns or profit.
Models and thresholds are fixed before the test partition is examined.
"""
from collections import Counter
from datetime import UTC, datetime, timedelta
from math import ceil, isfinite, log
from random import Random

import numpy as np

from app.analysis.intelligence_validation import probability_report
from app.analysis.policy_audit import evaluate_policy, recorded_spread_movement, TARGET_VERSION
from app.analysis.validation_guards import feature_drift, research_partitions

VERSION = "frozen-policy-shadow-v1"
RULES = ("STRUCTURE_ALIGNMENT", "MOMENTUM_ALIGNMENT", "RANGE_BREAKOUT")
FEATURES = ["aligned_rsi", "adx", "structure_vote", "momentum_vote", "breakout_vote", "spread_to_risk", "elevated_volatility"]
CONFIGURATIONS = 9  # Three horizons, three vote omissions, regime/candidate/range models.


def stamp(value):
    result = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(result, datetime) or result.tzinfo is None:
        raise ValueError("AWARE_RESEARCH_TIMESTAMP_REQUIRED")
    return result.astimezone(UTC)


def eligible(row):
    response = row["response"]
    watch = response.get("live_research_watch") or {}
    proof = watch.get("signal_proof") or {}
    checks = proof.get("checks") or []
    return ((response.get("strategy_ensemble") or {}).get("decision") in {"WATCH_LONG", "WATCH_SHORT"}
            and (response.get("top_down") or {}).get("state") == "CONFIRMED"
            and proof.get("publication_state") == "ELIGIBLE" and bool(checks)
            and all(check["passed"] for check in checks) and bool(watch.get("reference_levels")))


def feature_vector(row):
    response = row["response"]
    side = (response.get("strategy_ensemble") or {}).get("decision")
    if side not in {"WATCH_LONG", "WATCH_SHORT"}:
        return None
    levels = (response.get("live_research_watch") or {}).get("reference_levels") or {}
    quote = row.get("inputs", {}).get("quote", {})
    risk = abs(levels.get("entry", 0) - levels.get("stop_loss", 0))
    point, spread = quote.get("point"), quote.get("spread_points")
    indicators = next((item.get("indicators") or {} for item in response.get("analysis_timeframes", []) if item["timeframe"] == "M5"), {})
    rsi, adx = indicators.get("rsi_14"), indicators.get("adx_14")
    if any(not isinstance(v, (int, float)) or not isfinite(v) for v in (risk, point, spread, rsi, adx)):
        return None
    if risk <= 0 or point <= 0 or spread < 0 or not 0 <= rsi <= 100 or not 0 <= adx <= 100:
        return None
    votes = {v["strategy_id"]: v["decision"] for v in response["strategy_ensemble"].get("votes", [])}
    return [(rsi - 50) / 50 * (1 if side == "WATCH_LONG" else -1), adx / 100,
            *(float(votes.get(rule) == side) for rule in RULES), spread * point / risk,
            float((response.get("session_regime") or {}).get("volatility_regime") == "ELEVATED")]


def selection_interval(values, trials):
    trials = max(1, trials)
    result = {"method": "MOVING_BLOCK_BOOTSTRAP_BONFERRONI_APPROXIMATION", "registered_trials": trials,
              "per_comparison_alpha": .05 / trials, "interval": None,
              "limitations": ["STATIONARITY_AND_BLOCK_LENGTH_ASSUMPTIONS", "LEGACY_SEARCH_COUNT_UNKNOWN", "NOT_NET_RETURNS"]}
    if len(values) < 30 or not all(isfinite(v) for v in values):
        return result
    repetitions = min(10000, max(1000, trials * 80))
    if .05 / trials / 2 * repetitions < 1:
        result["limitations"].append("MONTE_CARLO_RESOLUTION_INSUFFICIENT")
        return result
    rng, n = Random(1729), len(values)
    block, means = max(2, int(n ** .5)), []
    for _ in range(repetitions):
        sample = []
        while len(sample) < n:
            start = rng.randrange(n - block + 1)
            sample.extend(values[start:start + block])
        means.append(sum(sample[:n]) / n)
    means.sort()
    tail = int(repetitions * .05 / trials / 2)
    result["interval"] = [means[tail], means[-tail-1]]
    return result


def _sigmoid(value):
    return 1 / (1 + np.exp(-np.clip(value, -30, 30)))


def _fit_logistic(x, y):
    design = np.column_stack([np.ones(len(x)), x])
    weights = np.zeros(design.shape[1])
    for _ in range(600):
        penalty = .01 * weights
        penalty[0] = 0
        weights -= .15 * (design.T @ (_sigmoid(design @ weights) - y) / len(y) + penalty)
    return weights


def predict_shadow(model, row):
    features = feature_vector(row)
    if features is None:
        return None
    z = (np.array(features) - np.array(model["means"])) / np.array(model["scales"])
    raw_logit = float(np.append(1., z) @ np.array(model["weights"]))
    return float(_sigmoid(model["calibration"][0] + model["calibration"][1] * raw_logit))


def _candidate_labels(rows, bars, now):
    counts = Counter(bar.open_time_utc for bar in bars if bar.completed and bar.open_time_utc + timedelta(minutes=1) <= now)
    by_time = {bar.open_time_utc: bar for bar in bars if counts[bar.open_time_utc] == 1}
    labels, next_free = [], None
    for row in sorted(rows, key=lambda r: stamp(r["observed_at_utc"])):
        known = stamp(row["observed_at_utc"])
        if not eligible(row) or (next_free is not None and known < next_free):
            continue
        levels = row["response"]["live_research_watch"]["reference_levels"]
        anchor = stamp(levels["source_candle_close_utc"])
        end = anchor + timedelta(hours=1)
        if not 0 <= (known-anchor).total_seconds() <= 60 or end > now:
            continue
        next_free = end
        start = datetime.fromtimestamp(ceil(known.timestamp()/60)*60, UTC)
        window = [by_time.get(start + timedelta(minutes=i)) for i in range(int((end-start).total_seconds()/60))]
        features = feature_vector(row)
        if features is None or not window or any(bar is None or not all(isfinite(v) and v > 0 for v in (bar.open, bar.close, bar.low, bar.high)) or not bar.low <= min(bar.open, bar.close) <= max(bar.open, bar.close) <= bar.high for bar in window):
            continue
        movement = recorded_spread_movement(row, window[-1].close)
        if movement is None:
            continue
        labels.append({"record_id": row["record_id"], "known": known, "end": end, "features": features,
                       "outcome": int(movement > 0), "spread_adjusted_points": movement})
    return labels


def _candidate_filter(labels, cutoff):
    base = {"state": "INSUFFICIENT_DATA", "labels": len(labels), "minimum_labels": 150,
            "target": "POSITIVE_ONE_HOUR_CLOSE_MOVEMENT_AFTER_RECORDED_SPREAD_NOT_TP_OR_PROFIT", "live_probability": None,
            "provenance": "RETROSPECTIVE_SHADOW_NOT_PROSPECTIVE", "model": None, "forecasts": [],
            "validation_plan": {"gap_seconds": 3600, "method": "PURGED_CHRONOLOGICAL_PRE_SPLIT_GAP"},
            "drift_psi": feature_drift([], [], FEATURES),
            "reason_codes": ["CHRONOLOGICAL_TRAIN_CALIBRATE_TEST", "NO_AUTOMATIC_PROMOTION", "COSTS_INCOMPLETE"]}
    if len(labels) < 150:
        return base
    test_start = labels[int(len(labels)*.8)]["known"]
    partitioned = research_partitions(labels, cutoff=cutoff)
    train, cal, test = (partitioned[k] for k in ("training", "calibration", "test"))
    base["validation_plan"].update(excluded=partitioned["excluded"], training=len(train), calibration=len(cal), test=len(test))
    base["drift_psi"] = feature_drift([r["features"] for r in train], [r["features"] for r in test], FEATURES)
    if len(train) < 60 or len(cal) < 20 or len(test) < 30 or len({r["outcome"] for r in train}) != 2 or len({r["outcome"] for r in cal}) != 2:
        return base
    x, y = np.array([r["features"] for r in train]), np.array([r["outcome"] for r in train])
    means, scales = x.mean(axis=0), x.std(axis=0)
    scales[scales < 1e-9] = 1.
    weights = _fit_logistic((x-means)/scales, y)
    cx = (np.array([r["features"] for r in cal])-means)/scales
    logits = np.column_stack([np.ones(len(cal)), cx]) @ weights
    calibration = _fit_logistic(logits.reshape(-1, 1), np.array([r["outcome"] for r in cal]))
    model = {"version": "regularized-logistic-platt-v3-purged-gap", "target_version": TARGET_VERSION, "features": FEATURES, "means": means.tolist(),
             "scales": scales.tolist(), "weights": weights.tolist(), "calibration": calibration.tolist(), "threshold": .5}
    model.update(training_start_utc=train[0]["known"].isoformat(), training_labels=len(train), calibration_labels=len(cal), baseline_probability=float(y.mean()))
    trained_until = max(r["end"] for r in cal)
    forecasts = []
    # The frozen features are transformed using training statistics only.
    for row in test:
        z = (np.array(row["features"])-means)/scales
        p = float(_sigmoid(calibration[0] + calibration[1] * (np.append(1., z) @ weights)))
        forecasts.append({"record_id": row["record_id"], "probability": p, "outcome": row["outcome"],
                          "trained_until": trained_until, "predicted_at": row["known"], "resolved_at": row["end"]})
    metrics = probability_report(forecasts, as_of=max(r["end"] for r in test))
    baseline = float(y.mean())
    metrics["baseline_brier_score"] = sum((baseline-r["outcome"])**2 for r in test)/len(test)
    selected = [r for r, p in zip(test, forecasts) if p["probability"] >= .5]
    metrics.update(selected=len(selected), coverage=len(selected)/len(test), baseline_probability=baseline,
                   selected_favourable_fraction=sum(r["outcome"] for r in selected)/len(selected) if selected else None)
    return {**base, "state": "REVIEW_REQUIRED", "trained_until_utc": trained_until.isoformat(),
            "test_start_utc": test_start.isoformat(), "training_labels": len(train), "calibration_labels": len(cal),
            "model": model, "test": metrics, "forecasts": [{k: v.isoformat() if isinstance(v, datetime) else v for k, v in r.items()} for r in forecasts]}


def volatility_experiment(candles, *, now, cutoff=None):
    base = {"state": "INSUFFICIENT_DATA", "method": "MULTISCALE_LOG_RANGE_1H_4H_10H_V1_NOT_ORIGINAL_DAILY_HAR_RV", "direction_probability": None,
            "units": "BROKER_PRICE_RANGE", "horizon_minutes": 60, "model": None, "promotion": "NOT_APPROVED"}
    bars = sorted((b for b in candles if b.completed and b.open_time_utc+timedelta(minutes=5) <= now), key=lambda b: b.open_time_utc)
    records = []
    for index in range(120, len(bars)-11, 12):
        history, future = bars[index-120:index], bars[index:index+12]
        block = history+future
        if any(b.open_time_utc-a.open_time_utc != timedelta(minutes=5) for a, b in zip(block, block[1:])):
            continue
        if any(not all(isfinite(v) and v > 0 for v in (b.high, b.low, b.open, b.close)) or not b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high for b in block):
            continue
        ranges = [max(b.high for b in history[-length:])-min(b.low for b in history[-length:]) for length in (12, 48, 120)]
        target = max(b.high for b in future)-min(b.low for b in future)
        records.append({"known": future[0].open_time_utc, "end": future[-1].open_time_utc+timedelta(minutes=5),
                        "x": [log(max(r, 1e-12)) for r in ranges], "y": target, "baseline": ranges[0]})
    base["labels"] = len(records)
    if len(records) < 100:
        return base
    cal_start, test_start = records[int(len(records)*.6)]["known"], records[int(len(records)*.8)]["known"]
    train = [r for r in records if r["end"] < cal_start and (cutoff is None or r["end"] < cutoff)]
    cal = [r for r in records if cal_start <= r["known"] and r["end"] < test_start and (cutoff is None or r["end"] < cutoff)]
    test = [r for r in records if r["known"] >= test_start]
    if len(train) < 50 or len(cal) < 15 or len(test) < 20:
        return base
    x = np.column_stack([np.ones(len(train)), [r["x"] for r in train]])
    weights = np.linalg.solve(x.T@x + np.diag([1e-9, .1, .1, .1]), x.T@np.log([max(r["y"], 1e-12) for r in train]))
    def prediction(r):
        return float(np.exp(np.clip(np.append(1., r["x"])@weights, -30, 30)))
    error = float(np.quantile([abs(prediction(r)-r["y"]) for r in cal], .9, method="higher"))
    return {**base, "state": "REVIEW_REQUIRED", "test_start_utc": test_start.isoformat(),
            "trained_until_utc": max(r["end"] for r in cal).isoformat(), "model": {"weights": weights.tolist(), "calibration_absolute_error_90": error},
            "test": {"labels": len(test), "mae": sum(abs(prediction(r)-r["y"]) for r in test)/len(test),
                     "baseline_mae": sum(abs(r["baseline"]-r["y"]) for r in test)/len(test),
                     "interval_coverage": sum(max(0, prediction(r)-error) <= r["y"] <= prediction(r)+error for r in test)/len(test)},
            "limitations": ["RANGE_FORECAST_NOT_DIRECTION", "EMPIRICAL_CALIBRATION_NOT_GUARANTEED_COVERAGE", "ONE_BROKER_ONLY"]}


def evaluate_shadow_research(rows, m1, m5, *, now, windows, extra_cost_points, registered_trials):
    visible = [r for r in rows if stamp(r["observed_at_utc"]) <= now and not any(
        stamp(r["observed_at_utc"]) < stamp(w["end_utc"]) and stamp(r["observed_at_utc"])+timedelta(hours=4) > stamp(w["start_utc"])
        and now < stamp(w["end_utc"]) for w in windows)]
    cutoff = min((stamp(w["start_utc"]) for w in windows), default=None)
    reports = [evaluate_policy(visible, m1, now=now, windows=windows, extra_cost_points=extra_cost_points, horizon_minutes=h) for h in (15, 60, 240)]
    baseline = [r for r in visible if eligible(r)]
    contributions = []
    for rule in RULES:
        retained = []
        for row in baseline:
            direction = row["response"]["strategy_ensemble"]["decision"]
            votes = row["response"]["strategy_ensemble"].get("votes", [])
            if sum(v["decision"] == direction for v in votes if v["strategy_id"] != rule) >= 2:
                retained.append(row)
        report = evaluate_policy(retained, m1, now=now, windows=windows, extra_cost_points=extra_cost_points)
        contributions.append({"strategy_id": rule, "eligible_without_vote": len(retained), "eligible_removed": len(baseline)-len(retained),
                              "labelled": report["labelled"], "outcomes": report["outcomes"], "interpretation": "FROZEN_SUBSET_NOT_COUNTERFACTUAL_REPLAY"})
    routed = [r for r in baseline if (r["response"].get("session_regime") or {}).get("market_regime") == "TREND"
              and all(any(v["strategy_id"] == rule and v["decision"] == r["response"]["strategy_ensemble"]["decision"] for v in r["response"]["strategy_ensemble"].get("votes", [])) for rule in RULES[:2])]
    labels = _candidate_labels(visible, m1, now)
    # Protected periods may be scored only after ending, but never used to fit.
    vol_cut = min((stamp(w["start_utc"]) for w in windows if now < stamp(w["end_utc"])), default=now)
    safe_m5 = [b for b in m5 if b.open_time_utc+timedelta(minutes=5) < vol_cut]
    return {"version": VERSION, "state": "REVIEW_REQUIRED" if rows else "INSUFFICIENT_DATA", "observed_at_utc": now.isoformat(),
            "policy_horizons": reports, "bot_contributions": contributions,
            "regime_challenger": {"name": "TREND_STRUCTURE_AND_MOMENTUM_SUBSET_V1", "eligible": len(routed),
                                  "audit": evaluate_policy(routed, m1, now=now, windows=windows, extra_cost_points=extra_cost_points)},
            "candidate_filter": _candidate_filter(labels, cutoff), "volatility": volatility_experiment(safe_m5, now=now, cutoff=cutoff),
            "news_studies": evaluate_event_studies(visible, m1, safe_m5, now=now),
            "selection_control": selection_interval([r["spread_adjusted_points"] for r in labels], registered_trials+CONFIGURATIONS),
            "registered_configurations_this_run": CONFIGURATIONS, "reserved_rows_withheld": len(rows)-len(visible),
            "live_probability": None, "promotion": "NOT_APPROVED",
            "limitations": ["NO_PUBLICATION_RULE_CHANGES", "INSPECTED_HISTORY_NOT_NEW_HOLDOUT", "COMMISSION_SLIPPAGE_FINANCING_UNKNOWN",
                            "OVERLAP_FILTER_NOT_PROOF_OF_INDEPENDENCE", "NO_ORDER_EXECUTION"]}


def evaluate_event_studies(rows, m1, m5, *, now, consensus_vintages=()):
    """Freeze pre-release consensus; later facts/reactions cannot become forecasts."""
    from app.adapters.mbos import release_fact
    from app.adapters.release_sources import claims_release_fact
    from app.adapters.structured_releases import structured_release_fact
    from app.schemas.market import CalendarEvent, DataStatus
    from app.services.news_confirmation import calculate_surprise, eligible_official, official_actual_text
    from app.services.news_intelligence import _family, _reaction
    events = {}
    for row in sorted(rows, key=lambda r: stamp(r["observed_at_utc"])):
        known = stamp(row["observed_at_utc"])
        if known > now:
            continue
        for raw in row.get("news_events", []):
            event = CalendarEvent.model_validate(raw)
            if event.currency != "USD" or event.event_time_utc > now:
                continue
            key = (event.title, event.event_time_utc)
            item = events.setdefault(key, {"event": event, "forecast": None, "forecast_known": None, "actual": None})
            if known < event.event_time_utc and event.forecast:
                item.update(forecast=event.forecast, forecast_known=known)
            if item["actual"] is None and known >= event.event_time_utc:
                for snapshot in row.get("release_references", []):
                    fact = (release_fact(event, snapshot, now=known) if snapshot.get("source") == "PHILADELPHIA_FED_MBOS" else
                            claims_release_fact(event, snapshot, now=known) if snapshot.get("source") == "DOL_WEEKLY_CLAIMS" else structured_release_fact(event, snapshot, now=known))
                    if eligible_official(fact, event, known):
                        item["actual"] = fact
                        break
    for vintage in consensus_vintages:
        at, known = stamp(vintage["event_time_utc"]), stamp(vintage["known_at_utc"])
        if not known < at <= now:
            continue
        key = (vintage["title"], at)
        event = CalendarEvent(title=vintage["title"], source=vintage["source"], source_url=vintage["source_url"],
                              currency="USD", impact="Unknown", event_time_utc=at, event_time_manila=at)
        item = events.setdefault(key, {"event": event, "forecast": None, "forecast_known": None, "actual": None})
        if item["event"].source == event.source and (item["forecast_known"] is None or item["forecast_known"] < known):
            item.update(forecast=vintage["forecast"], forecast_known=known)
    observations, families = [], Counter()
    for (title, at), item in sorted(events.items(), key=lambda pair: pair[0][1]):
        event, fact = item["event"], item["actual"]
        family = _family(title)
        families[family] += 1
        delta = calculate_surprise(official_actual_text(fact), item["forecast"]).delta if fact and item["forecast"] else None
        early = _reaction(at, now, "XAUUSD", DataStatus.MARKET_CLOSED, m1, minutes=1)
        follow = _reaction(at, now, "XAUUSD", DataStatus.MARKET_CLOSED, m5)
        observations.append({"title": title, "event_time_utc": at.isoformat(), "family": family,
            "forecast": item["forecast"], "forecast_known_at_utc": item["forecast_known"].isoformat() if item["forecast_known"] else None,
            "actual_source": fact["source"] if fact else None, "actual_known_at_utc": fact.get("known_at_utc") if fact else None,
            "surprise_delta": delta, "early_direction": early.direction, "follow_through_direction": follow.direction,
            "overlapping_releases": sum(other != (title, at) and abs((other[1]-at).total_seconds()) <= 900 for other in events),
            "basis": "HISTORICAL_BROKER_REACTION_NOT_PRE_RELEASE_PREDICTION"})
    return {"state": "DESCRIPTIVE_ONLY", "events": observations[-100:], "total_events": len(observations),
            "comparable_surprises": sum(r["surprise_delta"] is not None for r in observations), "families": dict(families),
            "probability": None, "limitations": ["PRE_RELEASE_CONSENSUS_REQUIRED", "ORIGINAL_VINTAGES_MAY_BE_MISSING", "OVERLAPPING_RELEASES_NOT_INDEPENDENT", "NO_VALIDATED_EVENT_PREDICTION_MODEL"]}


def evaluate_forward_forecasts(rows, bars, forecasts, *, now):
    labels = {r["record_id"]: r for r in _candidate_labels(rows, bars, now)}
    groups, seen = {}, set()
    for forecast in forecasts:
        key = (forecast["model_id"], forecast["record_id"])
        label = labels.get(forecast["record_id"])
        if key in seen or label is None or forecast.get("target_version") != TARGET_VERSION:
            continue
        predicted = stamp(forecast["predicted_at_utc"])
        recorded = stamp(forecast["recorded_at_utc"]) if forecast.get("recorded_at_utc") else None
        first_bar = datetime.fromtimestamp(ceil(label["known"].timestamp()/60)*60, UTC)
        if recorded is None or recorded != predicted or not label["known"] <= predicted <= first_bar or not stamp(forecast["trained_until_utc"]) < stamp(forecast["created_at_utc"]) < predicted:
            continue
        seen.add(key)
        groups.setdefault(forecast["model_id"], []).append({"probability": forecast["probability"], "outcome": label["outcome"],
            "trained_until": stamp(forecast["trained_until_utc"]), "predicted_at": predicted, "resolved_at": label["end"],
            "baseline_probability": forecast.get("baseline_probability")})
    return [{"model_id": model_id, "provenance": "STORED_PROSPECTIVE_SHADOW_FORECASTS", **monitor_forward_model(group, as_of=now)}
            for model_id, group in groups.items()]


def monitor_forward_model(observations, *, as_of):
    values = sorted((r for r in observations if r["resolved_at"] <= as_of), key=lambda r: r["predicted_at"])
    report = probability_report(values, as_of=as_of)
    def window(items):
        metrics = probability_report(items, as_of=as_of)
        baseline = [r.get("baseline_probability") for r in items]
        metrics["baseline_brier_score"] = sum((p-r["outcome"])**2 for p, r in zip(baseline, items))/len(items) if items and all(p is not None and isfinite(p) and 0 <= p <= 1 for p in baseline) else None
        metrics["calibration_error"] = sum(b["count"]*abs(b["mean_probability"]-b["observed_frequency"]) for b in metrics["bins"])/len(items) if items else None
        return metrics
    recent, previous = window(values[-30:]), window(values[-60:-30])
    enough = len(values) >= 60
    deteriorated = enough and (recent["brier_score"] > previous["brier_score"]+.05 or
        recent["baseline_brier_score"] is not None and recent["brier_score"] > recent["baseline_brier_score"]+.05)
    return {**report, "monitor_state": "INSUFFICIENT_PROSPECTIVE_EVIDENCE" if not enough else "DETERIORATION_REVIEW_REQUIRED" if deteriorated else "MANUAL_REVIEW_REQUIRED",
        "recent": recent, "previous": previous, "promotion": "NOT_APPROVED", "window_labels": 30,
        "monitor_basis": "FIXED_ROLLING_BRIER_CHANGE_0_05_DESCRIPTIVE_NOT_SIGNIFICANCE_TEST",
        "promotion_blockers": ["MANUAL_REVIEW_REQUIRED", "FULL_COSTS_UNAVAILABLE", "SAMPLE_COUNT_NOT_PROOF_OF_EDGE"], "live_probability": None}
