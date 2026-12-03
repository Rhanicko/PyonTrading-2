"""Monitoring must observe real work without writing business records or secrets."""

import json
import sqlite3
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_trace_preserves_parentage_and_reports_rollback_without_secret_text():
    from app.observability import Recorder

    recorder = Recorder(limit=12)
    with pytest.raises(ValueError):
        with recorder.span("api", "request", correlation_id="case-1"):
            with recorder.span("database", "transaction"):
                raise ValueError("password=never-record-this")
    rows = recorder.snapshot()["events"]
    ends = [row for row in rows if row["phase"] == "end"]
    assert len(ends) == 2
    assert all(row["status"] == "failed" for row in ends)
    assert ends[0]["parent_id"] == ends[1]["span_id"]
    assert {row["correlation_id"] for row in rows} == {"case-1"}
    assert "never-record" not in json.dumps(rows)
    assert ends[0]["reason"] == "ValueError"


def test_recorder_is_bounded_and_slow_is_warning_not_failure():
    from app.observability import Recorder

    recorder = Recorder(limit=4, warning_seconds=0)
    for _ in range(3):
        with recorder.span("api", "request"):
            pass
    snapshot = recorder.snapshot()
    assert len(snapshot["events"]) == 4
    assert snapshot["dropped_events"] == 2
    assert snapshot["events"][-1]["status"] == "warning"


def test_runtime_endpoint_uses_cached_state_and_readonly_database(tmp_path):
    from app.observability import router, TraceMiddleware
    from app.storage.database import initialize_database

    path = tmp_path / "main.sqlite"
    initialize_database(path)
    before = path.read_bytes()
    app = FastAPI()
    app.add_middleware(TraceMiddleware)
    app.include_router(router)
    from fastapi import APIRouter

    nested = APIRouter(prefix="/api")

    @nested.get("/nested-health")
    def nested_health():
        return {"ready": True}

    app.include_router(nested)
    app.state.database_path = path
    app.state.live_service = SimpleNamespace(
        latest_quote=None, configured_symbol="XAUUSD", clients=[]
    )
    app.state.research_pipeline = SimpleNamespace(
        _task=None, _last_cycle_at_utc=None, _last_error=None
    )
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get(
            "/api/observability",
            headers={"Authorization": "secret", "Cookie": "secret"},
        )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source"] == "PYON_WORKFLOW_RUNTIME"
    assert payload["quote"]["status"] == "UNAVAILABLE"
    assert payload["database"]["status"] == "passed"
    assert payload["database"]["schema_version"] == 18
    assert {"path": "/api/nested-health", "methods": ["GET"]} in payload["endpoints"]
    assert "secret" not in json.dumps(payload)
    assert path.read_bytes() == before


def test_monitor_refuses_foreign_origin_and_host_and_has_no_mutation_probes(tmp_path):
    from monitoring.service import create_app

    app = create_app(
        "http://127.0.0.1:8765", tmp_path / "monitor.sqlite", collect=False
    )
    with TestClient(app, base_url="http://127.0.0.1:8766") as client:
        assert (
            client.get("/api/state", headers={"Host": "evil.example"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/checks", headers={"Origin": "https://evil.example"}
            ).status_code
            == 403
        )
        state = client.get("/api/state").json()
        assert state["connected"] is False
        assert not any(node["status"] == "passed" for node in state["nodes"])
        assert client.get("/").status_code == 200
        assert client.get("/api/export").json()["source"] == "PYON_WORKFLOW_MONITOR"


def test_monitor_deduplicates_events_and_detects_stale_without_inventing_success(
    tmp_path,
):
    from monitoring.service import Monitor

    monitor = Monitor("http://127.0.0.1:8765", tmp_path / "monitor.sqlite")
    payload = {
        "source": "PYON_WORKFLOW_RUNTIME",
        "boot_id": "boot-1",
        "pid": 123,
        "events": [
            {
                "seq": 1,
                "timestamp": "2026-11-29T00:00:00+00:00",
                "span_id": "span-1",
                "parent_id": None,
                "correlation_id": "case-1",
                "node": "api",
                "operation": "request",
                "phase": "end",
                "status": "failed",
                "duration_ms": 3,
                "reason": "HTTP_500",
            }
        ],
        "active": [],
        "database": {"status": "passed", "duration_ms": 2},
        "quote": {"status": "STALE"},
        "worker": {"state": "STOPPED"},
        "review": None,
        "endpoints": [],
        "websocket_clients": 0,
        "dropped_events": 0,
    }
    monitor.accept(payload, 10)
    monitor.accept(payload, 11)
    state = monitor.state()
    assert state["connected"] is True
    assert next(n for n in state["nodes"] if n["id"] == "source")["status"] == "warning"
    assert (
        next(n for n in state["nodes"] if n["id"] == "analysts")["status"]
        == "unverified"
    )
    with sqlite3.connect(tmp_path / "monitor.sqlite") as connection:
        assert connection.execute("SELECT count(*) FROM events").fetchone()[0] == 1
    monitor.disconnect("ConnectError")
    assert monitor.state()["connected"] is False
    assert not any(n["status"] == "passed" for n in monitor.state()["nodes"])


def test_monitor_rejects_nonloopback_targets(tmp_path):
    from monitoring.service import Monitor

    with pytest.raises(ValueError, match="loopback"):
        Monitor("http://evil.example", tmp_path / "monitor.sqlite")


def test_isolated_test_runner_rejects_arbitrary_commands_and_executes_real_storage_checks(
    tmp_path,
):
    import asyncio
    from monitoring.service import Monitor

    monitor = Monitor("http://127.0.0.1:8765", tmp_path / "monitor.sqlite")
    with pytest.raises(ValueError, match="Unknown"):
        asyncio.run(monitor.run_tests("../../main.py"))
    with monitor.connect() as db:
        db.executemany(
            "INSERT INTO checks(observed,payload) VALUES (?,?)", [("old", "[]")] * 101
        )
    report = asyncio.run(monitor.run_tests("storage"))
    assert report["exit_code"] == 0
    assert report["passed"] >= 10
    assert report["failed"] == 0
    assert report["scope"] == "ISOLATED_TEMPORARY_DATA"
    with monitor.connect() as db:
        assert db.execute("SELECT count(*) FROM checks").fetchone()[0] == 100


def test_http_trace_records_real_validation_and_server_errors_without_query_leak():
    from app.observability import TraceMiddleware, recorder

    app = FastAPI()
    app.add_middleware(TraceMiddleware)

    @app.get("/api/signals/{signal_id}")
    def endpoint(signal_id: int):
        raise RuntimeError("password=hidden")

    with TestClient(
        app, base_url="http://127.0.0.1", raise_server_exceptions=False
    ) as client:
        response = client.get("/api/signals/42?api_key=hidden")
    assert response.status_code == 500
    event = recorder.snapshot()["events"][-1]
    assert event["status"] == "failed"
    assert event["reason"] == "RuntimeError"
    assert "hidden" not in json.dumps(event)


def test_websocket_delivery_is_instrumented_without_recording_payload():
    import asyncio
    from app.observability import recorder
    from app.services.live import LiveService

    class Socket:
        async def send_json(self, event):
            self.delivered = event

    socket = Socket()
    asyncio.run(
        LiveService(SimpleNamespace(), "XAUUSD").send(
            socket, "quote", {"private": "never-record"}
        )
    )
    row = recorder.snapshot()["events"][-1]
    assert row["node"] == "stream"
    assert row["phase"] == "end" and row["status"] == "passed"
    assert socket.delivered["payload"] == {"private": "never-record"}
    assert "never-record" not in json.dumps(row)


def test_atomic_failure_rolls_back_and_emits_confirmed_failure(tmp_path):
    from app.observability import recorder
    from app.storage.connection import unit_of_work

    path = tmp_path / "atomic.sqlite"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE items(id INTEGER PRIMARY KEY)")
    with pytest.raises(sqlite3.IntegrityError):
        with unit_of_work(path) as db:
            db.execute("INSERT INTO items VALUES (1)")
            db.execute("INSERT INTO items VALUES (1)")
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM items").fetchone()[0] == 0
    row = recorder.snapshot()["events"][-1]
    assert row["operation"] == "atomic_review"
    assert row["status"] == "failed" and row["reason"] == "IntegrityError"


def test_successful_readiness_cannot_hide_overdue_request_or_failed_transaction(
    tmp_path,
):
    from datetime import UTC, datetime
    from monitoring.service import Monitor

    monitor = Monitor("http://127.0.0.1:8765", tmp_path / "monitor.sqlite")
    payload = {
        "source": "PYON_WORKFLOW_RUNTIME",
        "boot_id": "test-boot",
        "pid": 1,
        "database": {"status": "passed"},
        "worker": {},
        "quote": {},
        "review": None,
        "active": [{"node": "api", "elapsed_ms": 90000}],
        "events": [
            {
                "seq": 1,
                "span_id": "failed-write",
                "correlation_id": "case-2",
                "node": "database",
                "operation": "atomic_review",
                "timestamp": datetime.now(UTC).isoformat(),
                "phase": "end",
                "status": "failed",
                "duration_ms": 4,
                "reason": "IntegrityError",
            }
        ],
    }
    monitor.accept(payload, 3)
    nodes = {row["id"]: row for row in monitor.state()["nodes"]}
    assert nodes["api"]["status"] == "warning"
    assert nodes["database"]["status"] == "failed"
