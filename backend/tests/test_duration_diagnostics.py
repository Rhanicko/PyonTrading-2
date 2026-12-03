from datetime import UTC, datetime, timedelta

import pytest

from app.analysis.duration_diagnostics import evaluate_duration_diagnostics


START = datetime(2026, 11, 1, tzinfo=UTC)


def observed(index, kind, elapsed=60, *, prefix=0, coverage="COMPLETE"):
    known = START + timedelta(hours=index * 2)
    touch = known + timedelta(minutes=elapsed)
    return {"known_at_utc": known.isoformat(), "tracking_end_utc": (known + timedelta(hours=1)).isoformat(),
        "outcome": {"state": {"TP1": "TP1_TOUCHED", "SL": "SL_TOUCHED", "NONE": "HORIZON_ENDED"}[kind],
            "coverage_state": coverage, "first_barrier": kind, "excluded_prefix_seconds": prefix,
            "tp1_touched_at_utc": touch if kind == "TP1" else None,
            "stop_touched_at_utc": touch if kind == "SL" else None}}


def test_competing_threshold_incidence_accounts_for_stop_and_unresolved_at_horizon():
    report = evaluate_duration_diagnostics([observed(0, "TP1", 10), observed(1, "SL", 20), observed(2, "NONE")], as_of=START + timedelta(days=1))
    assert report["eligible_cases"] == 3
    assert report["descriptive"]["target_first_incidence"] == pytest.approx(1 / 3)
    assert report["descriptive"]["stop_first_incidence"] == pytest.approx(1 / 3)
    assert report["descriptive"]["neither_by_horizon"] == pytest.approx(1 / 3)
    assert report["promotion"] == "NOT_APPROVED"
    assert report["live_duration_prediction"] is None


def test_incomplete_or_partially_observed_publication_bars_are_not_used_to_train():
    report = evaluate_duration_diagnostics([observed(0, "TP1", 10, prefix=20), observed(1, "SL", 20, coverage="GAPS")], as_of=START + timedelta(days=1))
    assert report["eligible_cases"] == 0
    assert report["excluded_cases"] == 2
    assert report["descriptive"] is None
    assert report["validation_state"] == "INSUFFICIENT_DATA"


def test_unmatured_future_and_overlapping_cases_cannot_enter_diagnostics():
    first = observed(0, "TP1", 10)
    report = evaluate_duration_diagnostics([first, dict(first), observed(1, "SL", 20)], as_of=START + timedelta(minutes=90))
    assert report["eligible_cases"] == 1
    assert report["excluded_cases"] == 2
    assert report["live_duration_prediction"] is None


def test_censored_case_cannot_contain_an_observed_target_or_stop():
    contradictory = observed(0, "NONE")
    contradictory["outcome"]["stop_touched_at_utc"] = START + timedelta(minutes=10)
    report = evaluate_duration_diagnostics([contradictory], as_of=START + timedelta(days=1))
    assert report["eligible_cases"] == 0


def test_chronological_diagnostic_uses_only_earlier_cases_and_keeps_live_forecast_locked():
    cases = [observed(index, "TP1" if index % 2 == 0 else "SL", 10) for index in range(40)]
    report = evaluate_duration_diagnostics(cases, as_of=START + timedelta(days=10))
    validation = report["chronological_validation"]
    assert validation["state"] == "DESCRIPTIVE_HOLDOUT_ONLY"
    assert (validation["training_cases"], validation["held_out_cases"]) == (28, 12)
    assert validation["buckets"][0]["minutes"] == 15
    assert validation["buckets"][0]["brier_score"] == pytest.approx(0.25)
    assert report["live_duration_prediction"] is None
    assert report["promotion"] == "NOT_APPROVED"
