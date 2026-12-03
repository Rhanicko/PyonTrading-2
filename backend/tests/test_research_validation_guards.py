from datetime import UTC, datetime, timedelta

import pytest

from app.analysis import shadow_research as shadow


def test_shadow_partition_purges_label_overlap_and_leaves_one_hour_buffer():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    labels = [{"known": start+timedelta(hours=i), "end": start+timedelta(hours=i, minutes=50)} for i in range(10)]
    result = shadow.research_partitions(labels)
    assert len(result["training"]) == 5
    assert len(result["calibration"]) == 1
    assert len(result["test"]) == 2
    assert result["excluded"] == 2
    assert result["gap_seconds"] == 3600
    protected = shadow.research_partitions(labels, cutoff=start+timedelta(hours=3))
    assert len(protected["training"]) == 3
    assert protected["calibration"] == []


def test_shadow_partition_rejects_bad_label_chronology():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    labels = [{"known": start+timedelta(hours=i), "end": start+timedelta(hours=i-1)} for i in range(10)]
    with pytest.raises(ValueError, match="LABEL_CHRONOLOGY"):
        shadow.research_partitions(labels)


def test_shadow_psi_keeps_training_bins_and_detects_shift_without_probability_claim():
    training = [[float(i % 10), 0.] for i in range(100)]
    same = shadow.feature_drift(training, training, ["range", "constant"])
    shifted = shadow.feature_drift(training, [[1000., 1.] for _ in range(100)], ["range", "constant"])
    assert same["max_psi"] == pytest.approx(0.)
    assert shifted["max_psi"] > .25
    assert [x["training_cutpoints"] for x in same["features"]] == [x["training_cutpoints"] for x in shifted["features"]]
    assert shifted["state"] == "SHIFT_DETECTED"
    assert shifted["live_probability"] is None
    assert shifted["authority"] == "SHADOW_DIAGNOSTIC_ONLY"


def test_shadow_psi_withholds_thin_or_invalid_data():
    assert shadow.feature_drift([[0.]]*10, [[1.]]*10, ["x"])["state"] == "INSUFFICIENT_DATA"
    assert shadow.feature_drift([[0.]]*40, [[float("nan")]]*40, ["x"])["state"] == "INVALID_DATA"


def test_candidate_filter_exposes_buffer_and_drift_diagnostics_without_live_authority():
    from test_shadow_research import sample
    rows, bars, now = sample()
    labels = shadow._candidate_labels(rows, bars, now)
    result = shadow._candidate_filter(labels, None)
    assert result["validation_plan"]["gap_seconds"] == 3600
    assert result["drift_psi"]["authority"] == "SHADOW_DIAGNOSTIC_ONLY"
    assert result["live_probability"] is None
