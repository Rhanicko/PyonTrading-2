"""Shadow-only chronology and training-reference drift diagnostics."""
from datetime import datetime, timedelta

import numpy as np


def research_partitions(labels, *, cutoff=None):
    """Chronological 60/20/20, purged label ends, one-hour pre-split gap.

    This is not random/purged K-fold CV, nor proof of independent labels.
    """
    if any(not isinstance(r[k], datetime) or r[k].utcoffset() is None for r in labels for k in ("known", "end")):
        raise ValueError("LABEL_CHRONOLOGY_INVALID")
    if any(r["known"] >= r["end"] for r in labels) or any(a["known"] >= b["known"] for a, b in zip(labels, labels[1:])):
        raise ValueError("LABEL_CHRONOLOGY_INVALID")
    result = {"training": [], "calibration": [], "test": [], "gap_seconds": 3600, "excluded": len(labels)}
    if len(labels) < 5:
        return result
    cal_start, test_start = labels[int(len(labels)*.6)]["known"], labels[int(len(labels)*.8)]["known"]
    gap = timedelta(hours=1)
    result["training"] = [r for r in labels if r["end"] < cal_start-gap and (cutoff is None or r["end"] < cutoff)]
    result["calibration"] = [r for r in labels if cal_start <= r["known"] and r["end"] < test_start-gap and (cutoff is None or r["end"] < cutoff)]
    result["test"] = [r for r in labels if r["known"] >= test_start]
    result["excluded"] -= sum(len(result[k]) for k in ("training", "calibration", "test"))
    return result


def feature_drift(reference, recent, names):
    """PSI uses reference-only bins; threshold is advisory, never a live veto."""
    base = {"state": "INSUFFICIENT_DATA", "reference_count": len(reference), "recent_count": len(recent),
            "features": [], "max_psi": None, "advisory_threshold": .25,
            "threshold_basis": "BLUEPRINT_HEURISTIC_NOT_VALIDATED_LIVE_CUTOFF",
            "authority": "SHADOW_DIAGNOSTIC_ONLY", "live_probability": None}
    if len(reference) < 30 or len(recent) < 30:
        return base
    try:
        ref, cur = np.asarray(reference, dtype=float), np.asarray(recent, dtype=float)
    except (TypeError, ValueError, OverflowError):
        return {**base, "state": "INVALID_DATA"}
    if (not names or ref.ndim != 2 or cur.ndim != 2 or ref.shape[1] != len(names) or cur.shape[1] != len(names)
        or not np.isfinite(ref).all() or not np.isfinite(cur).all()):
        return {**base, "state": "INVALID_DATA"}
    features = []
    for i, name in enumerate(names):
        cuts = np.unique(np.quantile(ref[:, i], np.linspace(0, 1, 11)))
        if len(cuts) == 1:
            value = float(cuts[0])
            width = max(abs(value)*1e-9, 1e-9)
            bound = np.finfo(float).max
            cuts = np.array([max(-bound, value-width), min(bound, value+width)])
        edges = np.concatenate(([-np.inf], cuts, [np.inf]))
        expected = np.histogram(ref[:, i], bins=edges)[0].astype(float)+1e-6
        actual = np.histogram(cur[:, i], bins=edges)[0].astype(float)+1e-6
        expected, actual = expected/expected.sum(), actual/actual.sum()
        psi = float(np.sum((actual-expected)*np.log(actual/expected)))
        features.append({"feature": name, "psi": psi, "training_cutpoints": cuts.tolist()})
    maximum = max(item["psi"] for item in features)
    return {**base, "state": "SHIFT_DETECTED" if maximum > .25 else "NO_SHIFT_ABOVE_ADVISORY_THRESHOLD",
            "features": features, "max_psi": maximum}
