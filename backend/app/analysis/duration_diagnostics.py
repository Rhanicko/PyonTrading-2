"""Descriptive competing threshold observations, never a duration forecast."""
from collections import Counter
from datetime import UTC, datetime


def _utc(value):
    value = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("DURATION_TIMESTAMP_REQUIRES_OFFSET")
    return value.astimezone(UTC)


def evaluate_duration_diagnostics(observations, *, as_of):
    """Compute an exploratory cumulative incidence curve from mature, non-overlapping cases.

    Times are completed-bar close bounds. Partial publication bars, gaps and
    ambiguous outcomes are excluded rather than reconstructed or censored as wins.
    The caller must supply one broker/symbol/policy scope, not a mixed sample.
    """
    as_of = _utc(as_of)
    parsed = []
    for item in observations:
        try:
            known, end = _utc(item["known_at_utc"]), _utc(item["tracking_end_utc"])
            outcome = item["outcome"]
            if not known < end <= as_of or outcome["coverage_state"] != "COMPLETE" or outcome["excluded_prefix_seconds"] != 0:
                continue
            kind, state = outcome["first_barrier"], outcome["state"]
            allowed = {"TP1": {"TP1_TOUCHED", "TP2_TOUCHED", "TP1_THEN_SL"},
                       "SL": {"SL_TOUCHED"}, "NONE": {"HORIZON_ENDED"}}
            if kind not in allowed or state not in allowed[kind]:
                continue
            if kind == "NONE" and (outcome.get("tp1_touched_at_utc") or outcome.get("stop_touched_at_utc")):
                continue
            event_at = end if kind == "NONE" else _utc(outcome["tp1_touched_at_utc"] if kind == "TP1" else outcome["stop_touched_at_utc"])
            other_value = outcome["stop_touched_at_utc"] if kind == "TP1" else outcome["tp1_touched_at_utc"] if kind == "SL" else None
            if not known < event_at <= end or (other_value and _utc(other_value) <= event_at):
                continue
            parsed.append((known, end, (event_at - known).total_seconds(), kind))
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
    cases, next_free = [], None
    for case in sorted(parsed, key=lambda row: row[0]):
        if next_free is not None and case[0] < next_free:
            continue
        cases.append(case)
        next_free = case[1]
    descriptive = None
    if cases:
        risk, survival, target, stop = len(cases), 1.0, 0.0, 0.0
        times = sorted({case[2] for case in cases})
        for event_time in times:
            counts = Counter(case[3] for case in cases if case[2] == event_time)
            target += survival * counts["TP1"] / risk
            stop += survival * counts["SL"] / risk
            survival *= 1 - (counts["TP1"] + counts["SL"]) / risk
            risk -= sum(counts.values())
        descriptive = {"target_first_incidence": target, "stop_first_incidence": stop,
                       "neither_by_horizon": survival, "target_first": sum(c[3] == "TP1" for c in cases),
                       "stop_first": sum(c[3] == "SL" for c in cases), "neither": sum(c[3] == "NONE" for c in cases)}
    split = len(cases) * 7 // 10
    train, held_out = cases[:split], cases[split:]
    validation = {"state": "INSUFFICIENT_DATA", "training_cases": len(train), "held_out_cases": len(held_out), "buckets": []}
    if len(train) >= 20 and len(held_out) >= 10 and train[-1][1] <= held_out[0][0]:
        common_seconds = min((row[1] - row[0]).total_seconds() for row in cases)
        for minutes in (15, 30, 60, 240, 1440):
            threshold = minutes * 60
            if threshold > common_seconds:
                continue
            probability = sum(row[3] == "TP1" and row[2] <= threshold for row in train) / len(train)
            brier = sum((probability - (row[3] == "TP1" and row[2] <= threshold)) ** 2 for row in held_out) / len(held_out)
            validation["buckets"].append({"minutes": minutes, "brier_score": brier})
        if validation["buckets"]:
            validation["state"] = "DESCRIPTIVE_HOLDOUT_ONLY"
    return {"method": "COMPETING_THRESHOLD_INCIDENCE_BAR_CLOSE_BOUND_V1", "eligible_cases": len(cases),
            "excluded_cases": len(observations) - len(cases), "descriptive": descriptive,
            "validation_state": "REQUIRES_FORWARD_VALIDATION" if validation["state"] == "DESCRIPTIVE_HOLDOUT_ONLY" else "INSUFFICIENT_DATA",
            "chronological_validation": validation,
            "live_duration_prediction": None, "promotion": "NOT_APPROVED",
            "limitations": ["BAR_CLOSE_BOUND_NOT_EXACT_TICK", "PARTIAL_PUBLICATION_BARS_EXCLUDED",
                "SAME_SCOPE_REQUIRED", "EXCLUSIONS_MAY_BIAS_RESULTS", "COSTS_AND_FILLS_UNAVAILABLE",
                "NO_UNTOUCHED_OR_FORWARD_VALIDATION", "HOLDOUT_MAY_BE_REUSED", "DIAGNOSTIC_THRESHOLDS_NOT_PROOF"]}
