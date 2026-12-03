from datetime import UTC, datetime, timedelta

from app.schemas.market import Candle


def test_horizon_labels_are_nonoverlapping_and_never_use_future_or_gapped_bars():
    from app.analysis.intelligence_validation import evaluate_horizons
    start = datetime(2026, 11, 16, tzinfo=UTC)
    bars = [Candle(open_time_utc=start + timedelta(minutes=5 * index), open=100 + index, high=102 + index, low=99 + index, close=101 + index, tick_volume=1, spread_points=2, completed=True) for index in range(60)]
    def row(index):
        return {"response": {"strategy_ensemble": {"decision": "WATCH_LONG"}, "session_regime": {"session_label": "LONDON", "market_regime": "TREND"}},
                "inputs": {"observed_at_utc": (bars[index].open_time_utc + timedelta(minutes=5)).isoformat(), "quote": {"point": 1}, "windows": {"M5": {"candles": [bars[index].model_dump(mode="json")]}}}}
    result = evaluate_horizons([row(0), row(1)], bars, now=start + timedelta(minutes=31))
    short = next(item for item in result if item["minutes"] == 15)
    assert short["labelled"] == 1
    assert short["overlap_excluded"] == 1
    assert short["gross_points"] == 3
    assert short["spread_adjusted_points"] == 1
    assert short["net_points"] is None
    assert next(item for item in result if item["minutes"] == 60)["labelled"] == 0
    gap = evaluate_horizons([row(0)], bars[:2] + bars[3:], now=start + timedelta(days=1))
    assert next(item for item in gap if item["minutes"] == 15)["labelled"] == 0
    late = row(0)
    late["inputs"]["observed_at_utc"] = (start + timedelta(hours=1)).isoformat()
    assert next(item for item in evaluate_horizons([late], bars, now=start + timedelta(days=1)) if item["minutes"] == 15)["labelled"] == 0


def test_probability_report_requires_honest_chronology_and_scores_reliability():
    import pytest
    from app.analysis.intelligence_validation import probability_report
    now = datetime(2026, 11, 16, tzinfo=UTC)
    rows = [{"probability": 0.5, "outcome": outcome, "trained_until": now - timedelta(days=2), "predicted_at": now - timedelta(days=1), "resolved_at": now} for outcome in [0, 1] * 20]
    report = probability_report(rows, as_of=now)
    assert report["brier_score"] == 0.25
    assert round(report["log_loss"], 6) == 0.693147
    assert report["bins"][0]["observed_frequency"] == 0.5
    assert report["state"] == "REVIEW_REQUIRED"
    assert probability_report(rows, as_of=now - timedelta(hours=1))["state"] == "INSUFFICIENT_LABELS"
    rows[0]["trained_until"] = now
    with pytest.raises(ValueError, match="CHRONOLOGY"):
        probability_report(rows, as_of=now)


def test_block_uncertainty_requires_enough_labels_and_preserves_constant_mean():
    from app.analysis.intelligence_validation import block_mean_interval
    assert block_mean_interval([2.0] * 10) is None
    assert block_mean_interval([2.0] * 40) == [2.0, 2.0]
