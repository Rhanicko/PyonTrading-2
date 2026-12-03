"""Append-only shadow models/forecasts, separate from signal history and votes."""
import json
import sqlite3
import zlib
from datetime import UTC, datetime
from math import ceil
from uuid import uuid4

from app.analysis.shadow_research import eligible, predict_shadow, stamp
from app.services.intelligence import POLICY_VERSION
from app.storage.connection import transaction


def migrate(db):
    if db.execute("SELECT 1 FROM schema_migrations WHERE version=13").fetchone():
        return
    db.execute("CREATE TABLE research_shadow_models (model_id TEXT PRIMARY KEY, broker TEXT NOT NULL, symbol TEXT NOT NULL, policy_version TEXT NOT NULL, created_at_utc TEXT NOT NULL, trained_until_utc TEXT NOT NULL, payload_json TEXT NOT NULL)")
    db.execute("CREATE INDEX idx_shadow_models_scope ON research_shadow_models(broker,symbol,policy_version,created_at_utc DESC)")
    db.execute("CREATE TABLE research_shadow_forecasts (forecast_id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES research_shadow_models(model_id), broker TEXT NOT NULL, symbol TEXT NOT NULL, record_id TEXT NOT NULL, predicted_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL, UNIQUE(model_id,record_id))")
    db.execute("CREATE INDEX idx_shadow_forecasts_scope ON research_shadow_forecasts(broker,symbol,predicted_at_utc DESC)")
    db.execute("INSERT INTO schema_migrations VALUES (13,?)", (datetime.now(UTC).isoformat(),))


def _initialize(path):
    from app.storage.database import initialize_database
    initialize_database(path)


def read_shadow_sample(path, *, broker, symbol, limit=500):
    _initialize(path)
    if not broker or not symbol:
        return []
    with transaction(path) as db:
        db.row_factory = sqlite3.Row
        published = {json.loads(row[0]).get("watch", {}).get("decision_id") for row in db.execute(
            "SELECT payload_json FROM signal_history WHERE symbol=? AND analysis_mode='AUTOMATIC_RESEARCH_WATCH_V1' AND json_extract(payload_json,'$.broker_server')=?", (symbol, broker))}
        result = []
        cursor = db.execute("SELECT record_id,observed_at_utc,inputs_blob,response_json FROM intelligence_decisions WHERE broker=? AND symbol=? AND policy_version=? ORDER BY anchor_utc DESC LIMIT ?", (broker, symbol, POLICY_VERSION, min(max(limit, 1), 5000)))
        for row in cursor:
            inputs = json.loads(zlib.decompress(row["inputs_blob"]))
            full_response = json.loads(row["response_json"])
            response = {key: full_response.get(key) for key in ("strategy_ensemble", "top_down", "data_quality", "analysis_timeframes", "session_regime")}
            watch = full_response.get("live_research_watch") or {}
            response["live_research_watch"] = {key: watch.get(key) for key in ("reference_levels", "expires_at_utc", "signal_proof")}
            result.append({"record_id": row["record_id"], "observed_at_utc": row["observed_at_utc"], "response": response,
                "published": full_response["decision_trace"]["decision_id"] in published,
                "inputs": {key: inputs.get(key) for key in ("quote", "policy_version", "observed_at_utc")}})
            calendar = inputs.get("calendar") or {}
            known = stamp(row["observed_at_utc"])
            source_time = stamp(calendar["source_timestamp_utc"]) if calendar.get("source_timestamp_utc") else None
            if calendar.get("data_status") == "LIVE" and source_time and -60 <= (known-source_time).total_seconds() <= 900:
                result[-1]["news_events"] = [event for event in calendar.get("events", [])
                    if abs((stamp(event["event_time_utc"])-known).total_seconds()) <= 3600]
                result[-1]["release_references"] = [item for item in (inputs.get("published_macro") or {}).get("reference_sources", [])
                    if item.get("source") in {"PHILADELPHIA_FED_MBOS", "DOL_WEEKLY_CLAIMS", "CENSUS_RESIDENTIAL_CONSTRUCTION", "BEA_NIPA_GDP"}]
        return result


def _insert_model(db, *, broker, symbol, model_id, model, trained_until, created_at):
    if not broker or not symbol or not stamp(trained_until) < stamp(created_at):
        raise ValueError("SHADOW_MODEL_CHRONOLOGY_OR_SCOPE_INVALID")
    db.execute("INSERT INTO research_shadow_models VALUES (?,?,?,?,?,?,?)", (model_id, broker, symbol, POLICY_VERSION,
        stamp(created_at).isoformat(), stamp(trained_until).isoformat(), json.dumps(model, allow_nan=False)))
    db.execute("INSERT INTO model_versions(model_version_id,created_at_utc,model_kind,model_version,state,symbol,timeframe,dataset_start_utc,dataset_end_utc,dataset_candles,feature_set_version,metrics_json,payload_json,reason_codes_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        ("shadow-"+model_id, stamp(created_at).isoformat(), "SHADOW_CANDIDATE_FILTER", model["version"], "REVIEW_REQUIRED", symbol, "M5",
         model.get("training_start_utc"), stamp(trained_until).isoformat(), model.get("training_labels", 0), "frozen-policy-shadow-v1",
         json.dumps({"calibration_labels": model.get("calibration_labels", 0)}), json.dumps({"broker_server": broker, "shadow_model_id": model_id}),
         json.dumps(["SHADOW_ONLY_NO_PUBLICATION_AUTHORITY", "MANUAL_REVIEW_REQUIRED", "COSTS_INCOMPLETE"])))


def save_shadow_model(path, *, broker, symbol, model_id, model, trained_until, created_at):
    _initialize(path)
    with transaction(path) as db:
        _insert_model(db, broker=broker, symbol=symbol, model_id=model_id, model=model, trained_until=trained_until, created_at=created_at)


def save_shadow_run(path, *, broker, symbol, report, now):
    _initialize(path)
    experiment_id = str(uuid4())
    result = {**report, "experiment_id": experiment_id, "broker_server": broker, "symbol": symbol, "policy_version": POLICY_VERSION}
    with transaction(path) as db:
        db.execute("INSERT INTO intelligence_experiments VALUES (?,?,?,?,?,?,?)", (experiment_id, now.isoformat(), broker, symbol,
                   "SHADOW_VALIDATION_PACK", POLICY_VERSION, json.dumps(result, allow_nan=False)))
        candidate = result["candidate_filter"]
        if candidate.get("model") and candidate["state"] == "REVIEW_REQUIRED":
            _insert_model(db, broker=broker, symbol=symbol, model_id=experiment_id, model=candidate["model"],
                          trained_until=candidate["trained_until_utc"], created_at=now)
    return result


def shadow_registry(path, *, broker, symbol):
    _initialize(path)
    with transaction(path) as db:
        row = db.execute("SELECT COUNT(*),COALESCE(SUM(COALESCE(json_extract(payload_json,'$.registered_configurations_this_run'),0)),0) FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND (kind='SHADOW_VALIDATION_ATTEMPT' OR (kind='SHADOW_VALIDATION_PACK' AND json_extract(payload_json,'$.attempt_id') IS NULL))", (broker, symbol, POLICY_VERSION)).fetchone()
        failed = db.execute("SELECT COUNT(*) FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND kind='SHADOW_VALIDATION_FAILURE'", (broker, symbol, POLICY_VERSION)).fetchone()[0]
        latest = db.execute("SELECT payload_json FROM intelligence_experiments WHERE broker=? AND symbol=? AND policy_version=? AND kind='SHADOW_VALIDATION_PACK' ORDER BY created_at_utc DESC LIMIT 1", (broker, symbol, POLICY_VERSION)).fetchone()
    return {"runs": row[0], "failed_runs": failed, "registered_trials": row[1], "legacy_search_count": "UNKNOWN", "append_only": True}, json.loads(latest[0]) if latest else None


def record_forward_forecast(path, *, broker, symbol, row, now=None):
    _initialize(path)
    with transaction(path) as db:
        model = db.execute("SELECT model_id,created_at_utc,trained_until_utc,payload_json FROM research_shadow_models WHERE broker=? AND symbol=? AND policy_version=? ORDER BY created_at_utc DESC LIMIT 1", (broker, symbol, POLICY_VERSION)).fetchone()
        if model is None:
            return {"state": "NO_SHADOW_MODEL"}
        known = stamp(row["observed_at_utc"])
        if not stamp(model[2]) < stamp(model[1]) < known:
            return {"state": "FORECAST_NOT_PROSPECTIVE"}
        recorded = now or datetime.now(UTC)
        first_bar = datetime.fromtimestamp(ceil(known.timestamp()/60)*60, UTC)
        if not known <= recorded <= first_bar:
            return {"state": "FORECAST_RECORDING_TOO_LATE"}
        if not eligible(row):
            return {"state": "WITHHELD_NOT_ELIGIBLE"}
        artifact = json.loads(model[3])
        probability = predict_shadow(artifact, row)
        if probability is None:
            return {"state": "FROZEN_FEATURES_UNAVAILABLE"}
        payload = {"model_id": model[0], "record_id": row["record_id"], "probability": probability,
                   "predicted_at_utc": recorded.isoformat(), "recorded_at_utc": recorded.isoformat(), "decision_observed_at_utc": known.isoformat(),
                   "baseline_probability": artifact.get("baseline_probability"), "trained_until_utc": model[2], "authority": "SHADOW_ONLY_NOT_PUBLICATION",
                   "target_version": artifact.get("target_version"),
                   "target": "POSITIVE_ONE_HOUR_CLOSE_MOVEMENT_AFTER_RECORDED_SPREAD_NOT_TP_OR_PROFIT"}
        changed = db.execute("INSERT OR IGNORE INTO research_shadow_forecasts VALUES (?,?,?,?,?,?,?)",
            (str(uuid4()), model[0], broker, symbol, row["record_id"], recorded.isoformat(), json.dumps(payload, allow_nan=False))).rowcount
    return {"state": "RECORDED_SHADOW_FORECAST" if changed else "ALREADY_RECORDED"}


def read_shadow_status(path, *, broker, symbol):
    _initialize(path)
    with transaction(path) as db:
        model = db.execute("SELECT model_id,created_at_utc,trained_until_utc FROM research_shadow_models WHERE broker=? AND symbol=? AND policy_version=? ORDER BY created_at_utc DESC LIMIT 1", (broker, symbol, POLICY_VERSION)).fetchone()
        count = db.execute("SELECT COUNT(*) FROM research_shadow_forecasts f JOIN research_shadow_models m ON m.model_id=f.model_id WHERE f.broker=? AND f.symbol=? AND m.policy_version=?", (broker, symbol, POLICY_VERSION)).fetchone()[0]
        latest = db.execute("SELECT f.payload_json FROM research_shadow_forecasts f JOIN research_shadow_models m ON m.model_id=f.model_id WHERE f.broker=? AND f.symbol=? AND m.policy_version=? ORDER BY f.predicted_at_utc DESC LIMIT 1", (broker, symbol, POLICY_VERSION)).fetchone()
    return {"state": "SHADOW_ONLY" if model else "NO_SHADOW_MODEL", "model_id": model[0] if model else None,
            "created_at_utc": model[1] if model else None, "trained_until_utc": model[2] if model else None,
            "prospective_forecasts": count, "latest_forecast": json.loads(latest[0]) if latest else None, "promotion": "NOT_APPROVED"}


def read_forward_forecasts(path, *, broker, symbol):
    _initialize(path)
    with transaction(path) as db:
        rows = db.execute("SELECT f.payload_json,m.created_at_utc FROM research_shadow_forecasts f JOIN research_shadow_models m ON m.model_id=f.model_id WHERE f.broker=? AND f.symbol=? AND m.policy_version=? ORDER BY f.predicted_at_utc DESC LIMIT 5000", (broker, symbol, POLICY_VERSION)).fetchall()
    return [{**json.loads(row[0]), "created_at_utc": row[1]} for row in rows]
