"""Additive, broker-scoped research evidence. Existing audit rows are never rewritten."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import zlib
from app.storage.connection import transaction
from datetime import UTC, datetime
from pathlib import Path

from app.schemas.market import ResearchResponse
from app.services.intelligence import fingerprint


def migrate(connection: sqlite3.Connection) -> None:
    from app.storage.news_consensus import migrate as migrate_consensus
    migrate_consensus(connection)
    from app.storage.shadow_research import migrate as migrate_shadow
    migrate_shadow(connection)
    if not connection.execute("SELECT 1 FROM schema_migrations WHERE version=12").fetchone():
        connection.execute("CREATE TABLE IF NOT EXISTS intelligence_events (event_id INTEGER PRIMARY KEY AUTOINCREMENT, broker TEXT NOT NULL, symbol TEXT NOT NULL, record_id TEXT NOT NULL UNIQUE, decision_id TEXT NOT NULL, observed_at_utc TEXT NOT NULL, lifecycle TEXT NOT NULL)")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_intelligence_events_scope ON intelligence_events(broker, symbol, event_id)")
        connection.execute("INSERT INTO schema_migrations VALUES (12, ?)", (datetime.now(UTC).isoformat(),))
    if not connection.execute("SELECT 1 FROM schema_migrations WHERE version=11").fetchone():
        connection.execute("CREATE TABLE IF NOT EXISTS intelligence_macro_vintages (provider TEXT NOT NULL, series_id TEXT NOT NULL, period TEXT NOT NULL, value REAL NOT NULL, first_observed_at_utc TEXT NOT NULL, payload_json TEXT NOT NULL, PRIMARY KEY(provider, series_id, period, value))")
        connection.execute("INSERT INTO schema_migrations VALUES (11, ?)", (datetime.now(UTC).isoformat(),))
    if connection.execute("SELECT 1 FROM schema_migrations WHERE version=10").fetchone():
        return
    connection.execute("CREATE TABLE IF NOT EXISTS intelligence_decisions ("
                       "record_id TEXT PRIMARY KEY, broker TEXT NOT NULL, symbol TEXT NOT NULL, anchor_utc TEXT NOT NULL, "
                       "policy_version TEXT NOT NULL, decision_id TEXT NOT NULL, observed_at_utc TEXT NOT NULL, "
                       "inputs_blob BLOB NOT NULL, response_json TEXT NOT NULL, "
                       "UNIQUE(broker, symbol, anchor_utc, policy_version))")
    connection.execute("CREATE INDEX IF NOT EXISTS idx_intelligence_scope ON intelligence_decisions(broker, symbol, anchor_utc DESC)")
    connection.execute("CREATE TABLE IF NOT EXISTS intelligence_forward_windows ("
                       "window_id TEXT PRIMARY KEY, broker TEXT NOT NULL, symbol TEXT NOT NULL, policy_version TEXT NOT NULL, "
                       "start_utc TEXT NOT NULL, end_utc TEXT NOT NULL, frozen_at_utc TEXT NOT NULL)")
    connection.execute("CREATE TABLE IF NOT EXISTS intelligence_experiments ("
                       "experiment_id TEXT PRIMARY KEY, created_at_utc TEXT NOT NULL, broker TEXT NOT NULL, symbol TEXT NOT NULL, "
                       "kind TEXT NOT NULL, policy_version TEXT NOT NULL, payload_json TEXT NOT NULL)")
    connection.execute("INSERT OR IGNORE INTO schema_migrations(version, applied_at_utc) VALUES (10, ?)", (datetime.now(UTC).isoformat(),))


def _initialize(path: Path) -> None:
    from app.storage.database import initialize_database
    initialize_database(path)


def record_decision(path: Path, *, broker: str, symbol: str, anchor: datetime, inputs: dict, response: ResearchResponse) -> bool:
    if not broker or not symbol or not response.decision_trace:
        raise ValueError("BROKER_SCOPED_DECISION_REQUIRED")
    if inputs.get("input_fingerprint") != fingerprint(inputs) or response.decision_trace.input_fingerprint != inputs["input_fingerprint"]:
        raise ValueError("DECISION_INPUT_FINGERPRINT_MISMATCH")
    if inputs.get("policy_version") != response.decision_trace.policy_version:
        raise ValueError("DECISION_POLICY_VERSION_MISMATCH")
    if inputs["symbol"] != symbol or response.symbol != symbol:
        raise ValueError("DECISION_SYMBOL_MISMATCH")
    _initialize(path)
    identity = f"{broker}|{symbol}|{anchor.isoformat()}|{response.decision_trace.policy_version}"
    record_id = hashlib.sha256(identity.encode()).hexdigest()
    with transaction(path) as db:
        changed = db.execute(
            "INSERT OR IGNORE INTO intelligence_decisions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (record_id, broker, symbol, anchor.isoformat(), response.decision_trace.policy_version,
             response.decision_trace.decision_id, response.observed_at_utc.isoformat(),
             zlib.compress(json.dumps(inputs, sort_keys=True, allow_nan=False).encode()), response.model_dump_json()),
        ).rowcount > 0
        if changed:
            db.execute("INSERT INTO intelligence_events(broker, symbol, record_id, decision_id, observed_at_utc, lifecycle) VALUES (?, ?, ?, ?, ?, ?)",
                       (broker, symbol, record_id, response.decision_trace.decision_id, response.observed_at_utc.isoformat(), response.live_research_watch.lifecycle))
        return changed


def read_decisions(path: Path, *, broker: str | None, symbol: str | None, limit: int = 500, include_inputs: bool = False) -> list[dict]:
    from app.services.intelligence import POLICY_VERSION
    _initialize(path)
    if not broker or not symbol:
        return []
    with transaction(path) as db:
        db.row_factory = sqlite3.Row
        # Do not fetch/decompress large raw windows for a diagnostics refresh.
        columns = "record_id, broker, symbol, anchor_utc, observed_at_utc, response_json" + (", inputs_blob" if include_inputs else "")
        rows = db.execute(f"SELECT {columns} FROM intelligence_decisions WHERE broker=? AND symbol=? AND policy_version=? ORDER BY anchor_utc DESC LIMIT ?", (broker, symbol, POLICY_VERSION, min(max(limit, 1), 100 if include_inputs else 1000))).fetchall()
        published_ids = {json.loads(row[0]).get("watch", {}).get("decision_id") for row in db.execute(
            "SELECT payload_json FROM signal_history WHERE symbol=? AND analysis_mode='AUTOMATIC_RESEARCH_WATCH_V1' AND json_extract(payload_json, '$.broker_server')=?", (symbol, broker)
        )}
    result = []
    for row in rows:
        response = json.loads(row["response_json"])
        item = {key: row[key] for key in ("record_id", "broker", "symbol", "anchor_utc", "observed_at_utc")}
        item.update(response=response, published=response["decision_trace"]["decision_id"] in published_ids)
        if include_inputs:
            item["inputs"] = json.loads(zlib.decompress(row["inputs_blob"]))
        result.append(item)
    return result


def read_replay_record(path: Path, *, broker: str, symbol: str, record_id: str) -> dict | None:
    _initialize(path)
    with transaction(path) as db:
        row = db.execute("SELECT inputs_blob, response_json FROM intelligence_decisions WHERE broker=? AND symbol=? AND record_id=?", (broker, symbol, record_id)).fetchone()
    return {"record_id": record_id, "inputs": json.loads(zlib.decompress(row[0])), "response": json.loads(row[1])} if row else None


def freeze_forward_window(path: Path, *, broker: str, symbol: str, start: datetime, end: datetime, now: datetime) -> dict:
    from app.services.intelligence import POLICY_VERSION
    if not broker or not symbol or any(value.tzinfo is None for value in (start, end, now)) or not now < start < end:
        raise ValueError("FORWARD_WINDOW_MUST_BE_FUTURE_DATED_AND_SCOPED")
    start, end, now = (value.astimezone(UTC) for value in (start, end, now))
    _initialize(path)
    window_id = hashlib.sha256(f"{broker}|{symbol}|{POLICY_VERSION}|{start.isoformat()}|{end.isoformat()}".encode()).hexdigest()
    with transaction(path) as db:
        db.execute("INSERT OR IGNORE INTO intelligence_forward_windows VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (window_id, broker, symbol, POLICY_VERSION, start.isoformat(), end.isoformat(), now.isoformat()))
    return {"window_id": window_id, "state": "FROZEN_FUTURE", "start_utc": start.isoformat(), "end_utc": end.isoformat(), "policy_version": POLICY_VERSION}


def read_forward_windows(path: Path, *, broker: str, symbol: str) -> list[dict]:
    _initialize(path)
    with transaction(path) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM intelligence_forward_windows WHERE broker=? AND symbol=? ORDER BY start_utc", (broker, symbol))]


def training_cutoff(path: Path, *, broker: str, symbol: str) -> datetime | None:
    from app.services.intelligence import POLICY_VERSION
    windows = read_forward_windows(path, broker=broker, symbol=symbol)
    windows = [window for window in windows if window["policy_version"] == POLICY_VERSION]
    return min(datetime.fromisoformat(item["start_utc"]) for item in windows) if windows else None


def record_experiment(path: Path, *, broker: str, symbol: str, kind: str, payload: dict) -> str:
    from uuid import uuid4
    from app.services.intelligence import POLICY_VERSION
    _initialize(path)
    experiment_id = str(uuid4())
    with transaction(path) as db:
        db.execute("INSERT INTO intelligence_experiments VALUES (?, ?, ?, ?, ?, ?, ?)",
                   (experiment_id, datetime.now(UTC).isoformat(), broker, symbol, kind, POLICY_VERSION, json.dumps(payload, sort_keys=True, allow_nan=False)))
    return experiment_id


def read_events(path: Path, *, broker: str, symbol: str, after_id: int, limit: int = 100) -> list[dict]:
    _initialize(path)
    with transaction(path) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM intelligence_events WHERE broker=? AND symbol=? AND event_id>? ORDER BY event_id LIMIT ?", (broker, symbol, after_id, min(max(limit, 1), 100)))]
