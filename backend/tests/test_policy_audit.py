from copy import deepcopy
from datetime import timedelta
import pytest

from app.schemas.market import Candle

pytest_plugins = ("test_signal_capabilities",)


def frozen_row(world):
    source, pipeline, _, _ = world
    inputs = {}
    response = pipeline.coordinator.snapshot("XAUUSD", persist_evidence=False, capture=inputs)
    return source, {"record_id": "synthetic-only", "observed_at_utc": source.now.isoformat(),
        "inputs": inputs, "response": response.model_dump(mode="json"), "published": False}


def test_full_policy_audit_excludes_overlap_preserves_unknown_costs(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    price = row["response"]["live_research_watch"]["reference_levels"]["entry"]
    bars = [Candle(open_time_utc=source.now.replace(second=0) + timedelta(minutes=i),
        open=price, close=price + 1, high=price + 2, low=price - .1, tick_volume=1, completed=True)
        for i in range(1, 60)]
    report = evaluate_policy([row, deepcopy(row)], bars, now=source.now + timedelta(hours=2), windows=[], extra_cost_points=10)
    assert report["eligible"] == 2
    assert report["exposure_clusters"] == 1
    assert report["overlap_excluded"] == 1
    assert report["labelled"] == 1
    assert report["hypothetical_cost_stress"][1]["extra_points_per_observation"] == 10
    assert report["net_profit"] is None
    assert report["confidence"]["state"] == "NOT_ESTABLISHED"
    assert report["confidence"]["live_probability"] is None
    assert report["cohorts"][0]["exposures"] == 1
    assert report["duration_diagnostics"]["live_duration_prediction"] is None
    assert report["duration_diagnostics"]["promotion"] == "NOT_APPROVED"
    assert report["duration_diagnostics"]["eligible_cases"] == 0


def test_withheld_policy_cannot_become_an_audited_signal(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    row["response"]["live_research_watch"]["signal_proof"]["checks"][0]["passed"] = False
    report = evaluate_policy([row], [], now=source.now, windows=[], extra_cost_points=10)
    assert report["eligible"] == 0
    assert report["labelled"] == 0


def test_cost_scenario_uses_bid_reference_and_charges_recorded_spread_once(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    row["inputs"]["quote"].update(bid=2000., ask=2000.2, point=.01, spread_points=20.)
    row["response"]["live_research_watch"]["reference_levels"].update(entry=2000.2, stop_loss=1999.2, take_profit_1=2001.2, take_profit_2=2002.2)
    bars = [Candle(open_time_utc=source.now.replace(second=0)+timedelta(minutes=i), open=2000.2,
        close=2001.2, high=2001.3, low=2000.1, tick_volume=1, completed=True) for i in range(1, 60)]
    report = evaluate_policy([row], bars, now=source.now+timedelta(hours=2), windows=[], extra_cost_points=10)
    assert report["hypothetical_cost_stress"][0]["close_movement_points_after_spread_and_stress"] == pytest.approx(100.)
    assert report["net_profit"] is None


def test_reserved_outcomes_are_hidden_until_window_end(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    window = {"start_utc": (source.now - timedelta(minutes=1)).isoformat(), "end_utc": (source.now + timedelta(days=1)).isoformat(),
        "frozen_at_utc": (source.now - timedelta(days=1)).isoformat(), "policy_version": row["inputs"]["policy_version"]}
    report = evaluate_policy([row], [], now=source.now, windows=[window], extra_cost_points=0)
    assert report["reserved_rows_withheld"] == 1
    assert report["eligible"] == 0


def test_finished_pre_registered_period_is_recognized_without_promotion(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    window = {"start_utc": (source.now - timedelta(minutes=1)).isoformat(), "end_utc": (source.now + timedelta(hours=1)).isoformat(),
        "frozen_at_utc": (source.now - timedelta(days=1)).isoformat(), "policy_version": row["inputs"]["policy_version"]}
    price = row["response"]["live_research_watch"]["reference_levels"]["entry"]
    bars = [Candle(open_time_utc=source.now.replace(second=0) + timedelta(minutes=i), open=price,
        close=price, high=price + 1, low=price - 1, tick_volume=1, completed=True) for i in range(1, 60)]
    report = evaluate_policy([row], bars, now=source.now + timedelta(hours=2), windows=[window], extra_cost_points=0)
    assert report["prospective_labels"] == 1
    assert report["reserved_rows_withheld"] == 0
    assert report["promotion"] == "NOT_APPROVED"


def test_policy_horizon_does_not_end_four_hour_research_at_one_hour(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    price = row["response"]["live_research_watch"]["reference_levels"]["entry"]
    bars = [Candle(open_time_utc=source.now.replace(second=0) + timedelta(minutes=i),
        open=price, close=price, high=price + .01, low=price - .01,
        tick_volume=1, completed=True) for i in range(1, 240)]
    report = evaluate_policy([row], bars, now=source.now + timedelta(hours=2), windows=[],
                             extra_cost_points=10, horizon_minutes=240)
    assert report["horizon_minutes"] == 240
    assert report["labelled"] == 0
    assert report["unresolved_or_gapped"] == 1
    assert report["observations"][0]["state"] == "TRACKING"


def test_policy_reports_price_friction_and_publication_delay_without_inventing_fees(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    report = evaluate_policy([row], [], now=source.now, windows=[], extra_cost_points=10)
    diagnostic = report["observations"][0]
    assert diagnostic["spread_to_reference_risk"] >= 0
    assert diagnostic["publication_delay_seconds"] >= 0
    assert diagnostic["quote_observation_age_seconds"] >= 0
    assert report["net_profit"] is None


def test_policy_does_not_reveal_a_pre_reservation_signal_outcome_inside_reserved_time(world):
    from app.analysis.policy_audit import evaluate_policy
    source, row = frozen_row(world)
    window = {"start_utc": (source.now+timedelta(minutes=10)).isoformat(), "end_utc": (source.now+timedelta(days=1)).isoformat(),
              "frozen_at_utc": (source.now-timedelta(days=1)).isoformat(), "policy_version": row["inputs"]["policy_version"]}
    report = evaluate_policy([row], [], now=source.now+timedelta(hours=2), windows=[window], extra_cost_points=0)
    assert report["reserved_rows_withheld"] == 1
    assert report["observations"] == []
