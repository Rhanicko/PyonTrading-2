from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from test_intelligence_lab import recorded


def client_for(tmp_path):
    from app.api.intelligence import router
    app = FastAPI()
    app.include_router(router)
    app.state.database_path = tmp_path / "lab.db"
    app.state.live_service = SimpleNamespace(
        configured_symbol="XAUUSD", adapter=SimpleNamespace(connection=lambda symbol: SimpleNamespace(broker_server="Broker-A")),
    )
    return TestClient(app)


def test_archive_coordinator_replay_is_bounded_operator_only_and_preserves_empty_scope(tmp_path, monkeypatch):
    from app.api import routes
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    client = client_for(tmp_path)
    path = "/api/research/intelligence/archive-replay"
    assert client.post(path, json={}).status_code == 403
    headers = {"X-Pyon-Operator-Token": "test-owner"}
    assert client.post(path, headers=headers, json={"limit": 1001}).status_code == 422
    result = client.post(path, headers=headers, json={"limit": 2})
    assert result.status_code == 202
    job = result.json()
    import time
    for _ in range(200):
        job = client.get(path+"/"+job["job_id"]).json()
        if job["job_state"] != "RUNNING":
            break
        time.sleep(.01)
    assert job["job_state"] == "COMPLETE"
    assert job["result"]["evaluated"] == 0
    assert job["result"]["broker_server"] == "Broker-A"
    assert job["result"]["net_profit"] is None
    assert job["result"]["experiment_id"]
    client.app.state.shadow_validation.close()


def test_lab_returns_scoped_empty_state_and_safe_missing_replay(tmp_path):
    client = client_for(tmp_path)
    result = client.get("/api/research/intelligence")
    assert result.status_code == 200
    assert result.json()["funnel"]["evaluated"] == 0
    assert result.json()["probability"]["state"] == "NOT_ESTABLISHED"
    assert client.get("/api/research/intelligence/replay/" + "a" * 64).status_code == 404


def test_policy_audit_requires_operator_and_bounded_cost(tmp_path, monkeypatch):
    from app.api import routes
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    client = client_for(tmp_path)
    path = "/api/research/intelligence/policy-audit"
    assert client.post(path, json={"extra_cost_points": 10}).status_code == 403
    headers = {"X-Pyon-Operator-Token": "test-owner"}
    assert client.post(path, headers=headers, json={"extra_cost_points": -1}).status_code == 422
    result = client.post(path, headers=headers, json={"extra_cost_points": 10})
    assert result.status_code == 200
    assert result.json()["confidence"]["state"] == "NOT_ESTABLISHED"
    assert result.json()["promotion"] == "NOT_APPROVED"


def test_live_collection_is_visible_and_replay_has_no_extra_archive_writes(tmp_path):
    from app.storage.intelligence import record_decision
    client = client_for(tmp_path)
    inputs, response = recorded(tmp_path)
    record_decision(tmp_path / "lab.db", broker="Broker-A", symbol="XAUUSD", anchor=response.analysis_timeframes[0].source_timestamp_utc, inputs=inputs, response=response)
    result = client.get("/api/research/intelligence").json()
    assert result["funnel"]["evaluated"] == 1
    assert result["latest_decision_id"] == response.decision_trace.decision_id
    replay = client.get("/api/research/intelligence/replay/" + result["latest_record_id"])
    assert replay.status_code == 200
    assert replay.json()["state"] == "MATCH"
    assert client.get("/api/research/intelligence").json()["funnel"]["evaluated"] == 1


def test_freezing_holdout_requires_operator_authority(tmp_path):
    client = client_for(tmp_path)
    start = datetime.now(UTC) + timedelta(days=1)
    response = client.post("/api/research/intelligence/forward-window", json={"start_utc": start.isoformat(), "end_utc": (start + timedelta(days=7)).isoformat()})
    assert response.status_code == 403


def test_source_registry_preserves_exact_broker_context_key():
    from app.api.intelligence import source_contracts
    sources = source_contracts({"cross_market": [{"key": "DXY", "data_status": "NOT_CONFIGURED"}]})
    assert next(item for item in sources if item["source"] == "DXY")["state"] == "NOT_CONFIGURED"


def test_source_registry_exposes_latest_recorded_reference_values_without_duplicate_cot():
    from app.api.intelligence import source_contracts
    sources = source_contracts({"published_macro": {
        "source": "BLS_PUBLIC_API_V1", "kind": "PUBLISHED_MACRO_NOT_TICK", "state": "READY", "observations": [],
        "reference_sources": [{"source": "CFTC_COT", "kind": "FUTURES_POSITIONING_NOT_LIVE_FLOW", "cadence": "WEEKLY_LAGGED",
                               "state": "DELAYED", "retrieved_at_utc": "2026-11-16T12:00:00Z", "period_age_days": 13,
                               "reason_codes": ["LATEST_PUBLISHED_PERIOD_OLD"], "observations": [
                                   {"series_id": "GOLD_MANAGED_MONEY_NET", "period": "2026-11-03", "value": 100000, "units": "FUTURES_CONTRACTS"},
                                   {"series_id": "GOLD_MANAGED_MONEY_NET", "period": "2026-10-27", "value": 90000, "units": "FUTURES_CONTRACTS"},
                               ]}],
    }})
    cot = [item for item in sources if item["source"] == "CFTC_COT"]
    assert len(cot) == 1
    assert cot[0]["state"] == "DELAYED"
    assert cot[0]["period_age_days"] == 13
    assert cot[0]["purpose"] == "SHADOW_CONTEXT_ONLY_NO_VOTES_OR_CONFIDENCE"
    assert cot[0]["latest_observations"] == [{"series_id": "GOLD_MANAGED_MONEY_NET", "period": "2026-11-03", "value": 100000, "units": "FUTURES_CONTRACTS"}]


def test_outcome_experiments_are_operator_only_and_do_not_promote(tmp_path, monkeypatch):
    from app.api import routes
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    client = client_for(tmp_path)
    assert client.post("/api/research/intelligence/horizons").status_code == 403
    response = client.post("/api/research/intelligence/horizons", headers={"X-Pyon-Operator-Token": "test-owner"})
    assert response.status_code == 200
    assert response.json()["state"] == "INSUFFICIENT_DATA"
    assert response.json()["experiment_id"]
    now = datetime.now(UTC)
    forecast = {"probability": 0.5, "outcome": 1, "trained_until": (now - timedelta(days=2)).isoformat(), "predicted_at": (now - timedelta(days=1)).isoformat(), "resolved_at": now.isoformat()}
    result = client.post("/api/research/intelligence/probability-audit", headers={"X-Pyon-Operator-Token": "test-owner"}, json={"observations": [forecast]})
    assert result.status_code == 200
    assert result.json()["state"] == "INSUFFICIENT_LABELS"
    assert result.json()["live_probability"] is None


def test_shadow_workbench_is_scoped_authorized_and_has_a_persistent_trial_registry(tmp_path, monkeypatch):
    from app.api import routes
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    client = client_for(tmp_path)
    path = "/api/research/intelligence/shadow-validation"
    assert client.get(path).status_code == 200
    assert client.post(path, json={"sample_limit": 500, "extra_cost_points": 10}).status_code == 403
    headers = {"X-Pyon-Operator-Token": "test-owner"}
    assert client.post(path, headers=headers, json={"sample_limit": 5001}).status_code == 422
    result = client.post(path, headers=headers, json={"sample_limit": 500, "extra_cost_points": 10})
    assert result.status_code == 200
    assert result.json()["promotion"] == "NOT_APPROVED"
    assert result.json()["experiment_id"]
    latest = client.get(path).json()
    assert latest["latest_experiment"]["experiment_id"] == result.json()["experiment_id"]
    assert latest["registry"]["registered_trials"] == 9
    assert latest["shadow_status"]["prospective_forecasts"] == 0


def test_failed_shadow_attempt_is_counted_without_a_success_report(tmp_path, monkeypatch):
    from app.services.shadow_research import ShadowValidationService
    from app.services import shadow_research
    service = ShadowValidationService(tmp_path / "failed.db")
    def fail(*args, **kwargs):
        raise ValueError("ARCHIVE_READ_FAILED")
    monkeypatch.setattr(shadow_research, "read_completed_candles", fail)
    import pytest
    with pytest.raises(ValueError):
        service.run("A", "XAUUSD", sample_limit=500, extra_cost_points=10)
    result = service.snapshot("A", "XAUUSD")
    assert result["registry"]["registered_trials"] == 9
    assert result["registry"]["failed_runs"] == 1
    assert result["latest_experiment"] is None
    assert not result["running"]


def test_recorded_fred_source_does_not_also_appear_as_not_connected():
    from app.api.intelligence import source_contracts
    sources = source_contracts({"published_macro": {"source": "BLS_PUBLIC_API_V1", "kind": "REFERENCE", "state": "READY", "observations": [],
        "reference_sources": [{"source": "FRED_ALFRED", "kind": "DAILY_REFERENCE", "state": "NOT_CONFIGURED", "cadence": "DAILY", "observations": []}]}})
    assert len([item for item in sources if item["source"] == "FRED_ALFRED"]) == 1


def test_source_card_bounds_notices_without_dropping_the_total_count():
    from app.api.intelligence import reference_contract
    contract = reference_contract({"source": "BEA", "kind": "NOTICES", "cadence": "RSS", "state": "READY",
        "observations": [{"series_id": str(i), "period": f"2026-11-{i+1:02d}", "value": 1, "units": "NOTICE"} for i in range(15)]})
    assert len(contract["latest_observations"]) == 12
    assert contract["observation_series_total"] == 15
    assert contract["latest_observations"][0]["period"] == "2026-11-15"
