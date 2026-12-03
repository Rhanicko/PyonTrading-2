"""Synthetic research evidence only; no broker writes or fabricated live signals."""
from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from app.schemas.market import Candle

pytest_plugins = ("test_signal_capabilities",)


def sample(count=180):
    rows, bars = [], []
    for index in range(count):
        known = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=index * 5)
        strong = index % 4 < 2
        rising = strong if index % 7 else not strong
        levels = {"entry": 2000., "stop_loss": 1990., "take_profit_1": 2010., "take_profit_2": 2020.,
                  "source_candle_close_utc": known.isoformat()}
        votes = [{"strategy_id": key, "decision": "WATCH_LONG"} for key in
                 ("STRUCTURE_ALIGNMENT", "MOMENTUM_ALIGNMENT", "RANGE_BREAKOUT")]
        rows.append({"record_id": str(index), "observed_at_utc": known.isoformat(), "published": index % 2 == 0,
            "inputs": {"policy_version": "test", "quote": {"bid": 2000., "ask": 2000.1, "point": .01, "spread_points": 10., "observed_at_utc": known.isoformat()}},
            "response": {"strategy_ensemble": {"decision": "WATCH_LONG", "votes": votes},
                "top_down": {"state": "CONFIRMED"}, "data_quality": {"status": "CLEAR"},
                "analysis_timeframes": [{"timeframe": "M5", "indicators": {"rsi_14": 70 if strong else 30, "adx_14": 25}}],
                "session_regime": {"session_label": "LONDON", "market_regime": "TREND", "volatility_regime": "NORMAL"},
                "live_research_watch": {"reference_levels": levels, "expires_at_utc": (known + timedelta(minutes=5)).isoformat(),
                    "signal_proof": {"publication_state": "ELIGIBLE", "checks": [{"code": "SOURCE", "passed": True}]}}}})
        for minute in range(60):
            close = 2000. + (2 if rising else -2) * (minute + 1) / 60
            bars.append(Candle(open_time_utc=known + timedelta(minutes=minute), open=2000., close=close,
                high=max(2000., close) + .01, low=min(2000., close) - .01, tick_volume=10, completed=True))
    return rows, bars, datetime(2026, 1, 1, tzinfo=UTC) + timedelta(hours=count * 5)


def test_shadow_workbench_compares_frozen_policy_and_never_promotes():
    from app.analysis.shadow_research import evaluate_shadow_research
    rows, bars, now = sample(4)
    result = evaluate_shadow_research(rows, bars, [], now=now, windows=[], extra_cost_points=10, registered_trials=0)
    assert [report["horizon_minutes"] for report in result["policy_horizons"]] == [15, 60, 240]
    assert result["policy_horizons"][1]["published_clusters"] == 2
    assert result["candidate_filter"]["state"] == "INSUFFICIENT_DATA"
    assert result["promotion"] == "NOT_APPROVED"
    assert result["live_probability"] is None
    assert result["selection_control"]["registered_trials"] > 0


def test_shadow_model_freezes_training_before_calibration_and_test():
    from app.analysis.shadow_research import evaluate_shadow_research
    rows, bars, now = sample()
    report = evaluate_shadow_research(rows, bars, [], now=now, windows=[], extra_cost_points=0, registered_trials=10)
    model = report["candidate_filter"]
    assert model["state"] == "REVIEW_REQUIRED"
    assert model["provenance"] == "RETROSPECTIVE_SHADOW_NOT_PROSPECTIVE"
    assert model["trained_until_utc"] < model["test_start_utc"]
    assert model["test"]["labels"] >= 30
    assert model["test"]["brier_score"] < .25
    assert model["test"]["baseline_brier_score"] is not None
    assert model["test"]["bins"]
    assert all(0 < p["probability"] < 1 for p in model["forecasts"])
    changed = deepcopy(bars)
    test_start = datetime.fromisoformat(model["test_start_utc"])
    for bar in changed:
        if bar.open_time_utc >= test_start:
            bar.high, bar.low, bar.close = 2005., 1995., 2000.
    rerun = evaluate_shadow_research(rows, changed, [], now=now, windows=[], extra_cost_points=0, registered_trials=10)
    assert rerun["candidate_filter"]["model"] == model["model"]
    assert [p["probability"] for p in rerun["candidate_filter"]["forecasts"]] == [p["probability"] for p in model["forecasts"]]


def test_protected_future_period_cannot_train_or_reveal_outcomes():
    from app.analysis.shadow_research import evaluate_shadow_research
    rows, bars, now = sample()
    start = rows[80]["observed_at_utc"]
    window = {"start_utc": start, "end_utc": (now + timedelta(days=7)).isoformat(), "policy_version": "test",
              "frozen_at_utc": "2025-12-01T00:00:00+00:00"}
    report = evaluate_shadow_research(rows, bars, [], now=now, windows=[window], extra_cost_points=0, registered_trials=0)
    assert report["candidate_filter"]["state"] == "INSUFFICIENT_DATA"
    assert report["policy_horizons"][1]["eligible"] == 80
    assert report["reserved_rows_withheld"] == 100


def test_ablation_is_a_frozen_subset_not_permission_to_override_source_gates():
    from app.analysis.shadow_research import evaluate_shadow_research
    rows, bars, now = sample(3)
    rows[0]["response"]["strategy_ensemble"]["votes"][2]["decision"] = "ABSTAIN"
    rows[1]["response"]["live_research_watch"]["signal_proof"]["checks"][0]["passed"] = False
    report = evaluate_shadow_research(rows, bars, [], now=now, windows=[], extra_cost_points=0, registered_trials=0)
    ablation = next(a for a in report["bot_contributions"] if a["strategy_id"] == "STRUCTURE_ALIGNMENT")
    assert ablation["eligible_without_vote"] == 1
    assert ablation["eligible_removed"] == 1
    assert report["policy_horizons"][1]["eligible"] == 2


def test_selection_interval_accounts_for_registered_search_and_thin_samples():
    from app.analysis.shadow_research import selection_interval
    assert selection_interval([1.]*10, 4)["interval"] is None
    result = selection_interval([1.25]*40, 8)
    assert result["interval"] == [1.25, 1.25]
    assert result["per_comparison_alpha"] == pytest.approx(.05 / 8)


def test_forward_monitor_flags_recent_deterioration_and_never_approves_publication():
    from app.analysis.shadow_research import monitor_forward_model
    at = datetime(2026, 1, 1, tzinfo=UTC)
    observations = [{"probability": .9, "outcome": 1 if i < 40 else 0,
        "trained_until": at-timedelta(days=1), "predicted_at": at+timedelta(hours=2*i),
        "resolved_at": at+timedelta(hours=2*i+1), "baseline_probability": .5} for i in range(80)]
    report = monitor_forward_model(observations, as_of=at+timedelta(days=8))
    assert report["monitor_state"] == "DETERIORATION_REVIEW_REQUIRED"
    assert report["recent"]["brier_score"] > report["previous"]["brier_score"]
    assert report["recent"]["baseline_brier_score"] == .25
    assert report["promotion"] == "NOT_APPROVED"
    assert report["live_probability"] is None
    assert monitor_forward_model(observations[:10], as_of=at+timedelta(days=8))["monitor_state"] == "INSUFFICIENT_PROSPECTIVE_EVIDENCE"


def test_forward_monitor_cannot_score_unresolved_forecasts_or_use_changing_baseline():
    from app.analysis.shadow_research import monitor_forward_model
    at = datetime(2026, 1, 1, tzinfo=UTC)
    observations = [{"probability": .9, "outcome": 1,
        "trained_until": at-timedelta(days=1), "predicted_at": at+timedelta(hours=2*i),
        "resolved_at": at+timedelta(hours=2*i+1), "baseline_probability": .4} for i in range(100)]
    report = monitor_forward_model(observations, as_of=at+timedelta(hours=161))
    assert report["labels"] == 81
    assert report["monitor_state"] == "MANUAL_REVIEW_REQUIRED"
    assert report["recent"]["baseline_brier_score"] == pytest.approx(.36)


def test_forward_store_rejects_late_recording_even_when_model_predates_old_decision(tmp_path):
    from app.storage.shadow_research import save_shadow_model, record_forward_forecast, read_shadow_status
    rows, _, _ = sample(1)
    known = datetime.fromisoformat(rows[0]["observed_at_utc"])
    model = {"version": "regularized-logistic-platt-v1", "features": [], "means": [0.]*7,
             "scales": [1.]*7, "weights": [0.]*8, "calibration": [0., 1.], "baseline_probability": .5}
    path = tmp_path / "late.db"
    save_shadow_model(path, broker="A", symbol="XAUUSD", model_id="m", model=model,
        trained_until=known-timedelta(days=2), created_at=known-timedelta(days=1))
    result = record_forward_forecast(path, broker="A", symbol="XAUUSD", row=rows[0], now=known+timedelta(hours=2))
    assert result["state"] == "FORECAST_RECORDING_TOO_LATE"
    assert read_shadow_status(path, broker="A", symbol="XAUUSD")["prospective_forecasts"] == 0


def test_multiscale_range_forecast_does_not_train_on_held_out_range():
    from app.analysis.shadow_research import volatility_experiment
    start = datetime(2026, 1, 1, tzinfo=UTC)
    bars = [Candle(open_time_utc=start + timedelta(minutes=5*i), open=2000., close=2000.,
            high=2000. + 1 + (i // 12) % 7, low=1999., tick_volume=10, completed=True) for i in range(2400)]
    now = start + timedelta(days=10)
    result = volatility_experiment(bars, now=now)
    assert result["state"] == "REVIEW_REQUIRED"
    assert result["test"]["baseline_mae"] >= 0
    assert 0 <= result["test"]["interval_coverage"] <= 1
    assert result["direction_probability"] is None
    split = datetime.fromisoformat(result["test_start_utc"])
    changed = deepcopy(bars)
    for bar in changed:
        if bar.open_time_utc >= split:
            bar.high += 10
    other = volatility_experiment(changed, now=now)
    assert result["model"] == other["model"]


def test_shadow_model_records_only_new_prospective_scoped_forecasts(tmp_path):
    from app.storage.shadow_research import save_shadow_model, record_forward_forecast, read_shadow_status
    rows, _, now = sample(1)
    row = rows[0]
    model = {"version": "regularized-logistic-platt-v1", "features": [], "means": [0.]*7,
             "scales": [1.]*7, "weights": [0.]*8, "calibration": [0., 1.]}
    path = tmp_path / "shadow.db"
    known = datetime.fromisoformat(row["observed_at_utc"])
    save_shadow_model(path, broker="A", symbol="XAUUSD", model_id="m1", model=model,
                      trained_until=known-timedelta(days=1), created_at=known-timedelta(minutes=1))
    assert record_forward_forecast(path, broker="B", symbol="XAUUSD", row=row)["state"] == "NO_SHADOW_MODEL"
    assert record_forward_forecast(path, broker="A", symbol="XAUUSD", row=row, now=known)["state"] == "RECORDED_SHADOW_FORECAST"
    assert record_forward_forecast(path, broker="A", symbol="XAUUSD", row=row, now=known)["state"] == "ALREADY_RECORDED"
    old = deepcopy(row)
    old.update(record_id="old", observed_at_utc=(known-timedelta(hours=1)).isoformat())
    assert record_forward_forecast(path, broker="A", symbol="XAUUSD", row=old)["state"] == "FORECAST_NOT_PROSPECTIVE"
    result = read_shadow_status(path, broker="A", symbol="XAUUSD")
    assert result["prospective_forecasts"] == 1
    assert result["latest_forecast"]["probability"] == .5
    assert result["latest_forecast"]["authority"] == "SHADOW_ONLY_NOT_PUBLICATION"
    from app.storage.database import read_recent_model_versions
    registry = read_recent_model_versions(path, symbol="XAUUSD")
    assert registry[0]["model_kind"] == "SHADOW_CANDIDATE_FILTER"
    assert registry[0]["state"] == "REVIEW_REQUIRED"


def test_shadow_sample_keeps_scope_and_frozen_quote_without_retaining_large_windows(tmp_path):
    from test_intelligence_lab import recorded
    from app.storage.intelligence import record_decision
    from app.storage.shadow_research import read_shadow_sample
    path = tmp_path / "samples.db"
    inputs, response = recorded(tmp_path)
    record_decision(path, broker="A", symbol="XAUUSD", anchor=response.analysis_timeframes[0].source_timestamp_utc, inputs=inputs, response=response)
    assert read_shadow_sample(path, broker="B", symbol="XAUUSD", limit=500) == []
    rows = read_shadow_sample(path, broker="A", symbol="XAUUSD", limit=500)
    assert len(rows) == 1
    assert rows[0]["inputs"]["quote"] == inputs["quote"]
    assert "windows" not in rows[0]["inputs"]


def test_new_pipeline_decision_records_a_separate_shadow_forecast(world):
    from app.storage.shadow_research import save_shadow_model, read_shadow_status
    source, pipeline, path, _app = world
    model = {"version": "regularized-logistic-platt-v1", "features": [], "means": [0.]*7,
             "scales": [1.]*7, "weights": [0.]*8, "calibration": [0., 1.]}
    save_shadow_model(path, broker=source.broker, symbol="XAUUSD", model_id="pipeline-model", model=model,
                      trained_until=source.now-timedelta(days=1), created_at=source.now-timedelta(minutes=1))
    from test_signal_capabilities import run_completed_review
    run_completed_review(world)
    status = read_shadow_status(path, broker=source.broker, symbol="XAUUSD")
    assert status["prospective_forecasts"] == 1
    assert status["latest_forecast"]["authority"] == "SHADOW_ONLY_NOT_PUBLICATION"


def test_forward_monitor_refresh_is_automatic_scoped_and_does_not_train_or_promote(world):
    from app.services.shadow_research import ShadowValidationService
    from app.storage.shadow_research import save_shadow_model
    from test_signal_capabilities import run_completed_review
    source, _, path, _ = world
    model = {"version": "regularized-logistic-platt-v1", "features": [], "means": [0.]*7,
             "scales": [1.]*7, "weights": [0.]*8, "calibration": [0., 1.], "baseline_probability": .5}
    save_shadow_model(path, broker=source.broker, symbol="XAUUSD", model_id="monitor-model", model=model,
        trained_until=source.now-timedelta(days=1), created_at=source.now-timedelta(minutes=1))
    run_completed_review(world)
    service = ShadowValidationService(path)
    service.refresh_forward_if_due(source.broker, "XAUUSD", now=source.now+timedelta(hours=2))
    report = service.snapshot(source.broker, "XAUUSD")["forward_monitor"]
    assert report["forecast_count"] == 1
    assert report["promotion"] == "NOT_APPROVED"
    assert service.snapshot("OTHER", "XAUUSD")["forward_monitor"] is None
    assert service.snapshot(source.broker, "XAUUSD")["registry"]["runs"] == 0


def test_news_study_never_uses_a_post_release_consensus_as_a_prediction():
    from app.analysis.shadow_research import evaluate_event_studies
    at = datetime(2026, 11, 19, 13, 30, tzinfo=UTC)
    event = {"title": "Unemployment Claims", "currency": "USD", "impact": "Medium", "event_time_utc": at.isoformat(),
             "event_time_manila": "2026-11-19T21:30:00+08:00",
             "source": "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", "source_url": "https://www.forexfactory.com/calendar", "forecast": "200K"}
    before = {"observed_at_utc": (at-timedelta(minutes=5)).isoformat(), "news_events": [event], "release_references": []}
    after = {"observed_at_utc": (at+timedelta(minutes=1)).isoformat(), "news_events": [{**event, "forecast": "900K"}],
             "release_references": [{"source": "DOL_WEEKLY_CLAIMS", "state": "READY", "retrieved_at_utc": (at+timedelta(minutes=1)).isoformat(),
                 "observations": [{"series_id": "INITIAL_CLAIMS_SA", "period": "2026-11-14", "value": 203000,
                      "known_at_utc": (at+timedelta(minutes=1)).isoformat(), "release_time_utc": at.isoformat()}]}]}
    report = evaluate_event_studies([after, before], [], [], now=at+timedelta(hours=1))
    assert report["events"][0]["surprise_delta"] == 3000
    assert report["events"][0]["forecast_known_at_utc"] == before["observed_at_utc"]
    assert report["events"][0]["actual_known_at_utc"] == after["observed_at_utc"]
    assert report["probability"] is None
    missing = evaluate_event_studies([after], [], [], now=at+timedelta(hours=1))
    assert missing["events"][0]["surprise_delta"] is None


def test_range_forecast_does_not_require_an_impossible_gapless_24_hour_gold_session():
    from app.analysis.shadow_research import volatility_experiment
    start = datetime(2026, 1, 1, tzinfo=UTC)
    bars = [Candle(open_time_utc=start+timedelta(days=day, minutes=5*i), open=2000., close=2000.,
        high=2001.+day%5, low=1999., tick_volume=10, completed=True) for day in range(20) for i in range(276)]
    result = volatility_experiment(bars, now=start+timedelta(days=21))
    assert result["labels"] >= 100
    assert result["state"] == "REVIEW_REQUIRED"


def test_prospective_scores_join_original_predictions_without_backdating_or_duplicates():
    from app.analysis.shadow_research import evaluate_forward_forecasts
    rows, bars, now = sample(4)
    predictions = [{"model_id": "m", "record_id": r["record_id"], "probability": .5,
        "target_version": "bid-reference-one-spread-close-v2",
        "predicted_at_utc": r["observed_at_utc"], "recorded_at_utc": r["observed_at_utc"], "trained_until_utc": "2025-12-01T00:00:00+00:00",
        "created_at_utc": "2025-12-02T00:00:00+00:00"} for r in rows]
    result = evaluate_forward_forecasts(rows, bars, predictions + predictions, now=now)
    assert result[0]["labels"] == 4
    assert result[0]["brier_score"] == .25
    assert result[0]["live_probability"] is None
    predictions[0]["created_at_utc"] = now.isoformat()
    assert evaluate_forward_forecasts(rows, bars, predictions, now=now)[0]["labels"] == 3
