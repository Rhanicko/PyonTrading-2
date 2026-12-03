"""Bounded, in-memory instrumentation. Never retain bodies, SQL or credentials."""

from collections import deque
from contextlib import contextmanager, closing
from contextvars import ContextVar
from datetime import UTC, datetime
from functools import wraps
from inspect import iscoroutinefunction
import os
from pathlib import Path
import sqlite3
from threading import Lock
from time import monotonic
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request


_context = ContextVar("workflow_trace", default=None)


class Recorder:
    def __init__(self, limit=1200, warning_seconds=5):
        self.boot_id = str(uuid4())
        self.limit = limit
        self.warning_seconds = warning_seconds
        self.events = deque(maxlen=limit)
        self.active = {}
        self.sequence = 0
        self.lock = Lock()

    def emit(self, event):
        with self.lock:
            self.sequence += 1
            self.events.append(
                {
                    **event,
                    "seq": self.sequence,
                    "timestamp": datetime.now(UTC).isoformat(),
                }
            )

    @contextmanager
    def span(self, node, operation, *, correlation_id=None):
        parent = _context.get()
        identity = str(uuid4())
        start = monotonic()
        row = {
            "node": node,
            "operation": operation,
            "span_id": identity,
            "parent_id": parent[1] if parent else None,
            "correlation_id": correlation_id or (parent[0] if parent else str(uuid4())),
        }
        token = _context.set((row["correlation_id"], identity))
        with self.lock:
            self.active[identity] = (row, start)
        self.emit(
            {
                **row,
                "phase": "start",
                "status": "processing",
                "duration_ms": None,
                "reason": None,
            }
        )
        status, reason = "passed", None
        result = {"status": None, "reason": None}
        try:
            yield result
        except BaseException as error:
            status, reason = "failed", type(error).__name__
            raise
        finally:
            elapsed = monotonic() - start
            status = result["status"] or (
                "warning"
                if status == "passed" and elapsed >= self.warning_seconds
                else status
            )
            self.emit(
                {
                    **row,
                    "phase": "end",
                    "status": status,
                    "duration_ms": round(elapsed * 1000, 2),
                    "reason": result["reason"] or reason,
                }
            )
            with self.lock:
                self.active.pop(identity, None)
            _context.reset(token)

    def snapshot(self):
        with self.lock:
            return {
                "boot_id": self.boot_id,
                "events": list(self.events),
                "dropped_events": max(0, self.sequence - len(self.events)),
                "active": [
                    {**row, "elapsed_ms": round((monotonic() - start) * 1000, 2)}
                    for row, start in self.active.values()
                ],
            }


recorder = Recorder()


def observed(node, operation):
    def decorate(function):
        if iscoroutinefunction(function):

            @wraps(function)
            async def run_async(*args, **kwargs):
                with recorder.span(node, operation):
                    return await function(*args, **kwargs)

            return run_async

        @wraps(function)
        def run(*args, **kwargs):
            job = args[1] if len(args) > 1 and isinstance(args[1], dict) else {}
            with recorder.span(node, operation, correlation_id=job.get("job_id")):
                return function(*args, **kwargs)

        return run

    return decorate


def request_node(path):
    if (
        path.startswith("/api/sources")
        or path.startswith("/api/news")
        or path.startswith("/api/macro")
    ):
        return "sources"
    if (
        path.startswith("/api/backtests")
        or path.startswith("/api/intelligence")
        or path == "/api/research/validation"
    ):
        return "validation"
    if path.startswith("/api/signals") or path == "/api/strategy-journal":
        return "history"
    if (
        path.startswith("/api/settings")
        or path.endswith("/control")
        or path.endswith("kill-switch")
        or path.startswith("/api/power")
    ):
        return "controls"
    return "api" if path.startswith("/api/") else "frontend"


class TraceMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["path"] == "/api/observability"
            or scope["path"].startswith("/assets/")
        ):
            return await self.app(scope, receive, send)
        # No user-supplied correlation IDs, paths, headers or query strings in events.
        node = request_node(scope["path"])
        with recorder.span(node, "http_request") as result:

            async def traced_send(message):
                if message["type"] == "http.response.start":
                    status = message["status"]
                    result["status"] = (
                        "failed"
                        if status >= 500
                        else "warning"
                        if status >= 400
                        else None
                    )
                    result["reason"] = f"HTTP_{status}"
                    trace = _context.get()
                    message["headers"] = [
                        *message.get("headers", []),
                        (b"x-pyon-trace-id", trace[0].encode()),
                    ]
                await send(message)

            await self.app(scope, receive, traced_send)
            route = scope.get("route")
            # Route templates contain field names, never actual signal IDs or secrets.
            result["reason"] = (
                f"{scope['method']} {getattr(route, 'path', 'unmatched')} {result['reason'] or ''}"
            )


def database_snapshot(path: Path, symbol: str | None, broker: str | None = None):
    started = monotonic()
    deadline = started + 1.5
    try:
        with closing(
            sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2)
        ) as db:
            db.execute("PRAGMA query_only=ON")
            db.set_progress_handler(lambda: int(monotonic() > deadline), 1000)
            version = db.execute(
                "SELECT max(version) FROM schema_migrations"
            ).fetchone()[0]
            jobs = dict(
                db.execute(
                    "SELECT state,count(*) FROM research_jobs GROUP BY state"
                ).fetchall()
            )
            row = db.execute(
                "SELECT job_id, state, started_at_utc FROM research_jobs WHERE state='RUNNING' ORDER BY started_at_utc LIMIT 1"
            ).fetchone()
            # Extract only tiny proof/trace subdocuments, not multi-MB response payloads.
            review = (
                db.execute(
                    "SELECT r.observed_at_utc, r.job_id, json_extract(r.response_json,'$.decision_trace'), "
                    "json_extract(r.response_json,'$.live_research_watch.signal_proof'), "
                    "json_extract(r.response_json,'$.bots') FROM research_runs r JOIN research_jobs j ON j.job_id=r.job_id "
                    "WHERE r.symbol=? AND json_extract(j.payload_json,'$.broker_server')=? "
                    "ORDER BY r.anchor_time_utc DESC LIMIT 1",
                    (symbol, broker),
                ).fetchone()
                if broker
                else None
            )
            orphan_runs = db.execute(
                "SELECT count(*) FROM (SELECT job_id FROM research_runs ORDER BY rowid DESC LIMIT 100) r "
                "LEFT JOIN research_jobs j ON j.job_id=r.job_id WHERE r.job_id IS NOT NULL AND j.job_id IS NULL"
            ).fetchone()[0]
            latest_bar = (
                db.execute(
                    "SELECT max(open_time_utc) FROM market_candles WHERE broker_server=? AND symbol=? AND timeframe='M5'",
                    (broker, symbol),
                ).fetchone()[0]
                if broker
                else None
            )
            counts = None
            if review:
                trace, proof, bots = (json_load(review[i], {}) for i in (2, 3, 4))
                counts = {
                    "observed_at_utc": review[0],
                    "job_id": review[1],
                    "decision_id": trace.get("decision_id"),
                    "policy_version": trace.get("policy_version"),
                    "publication_state": proof.get("publication_state"),
                    "bot_count": len(bots),
                    "aligned": bool(bots and trace.get("decision_id"))
                    and all(
                        bot.get("decision_id") == trace.get("decision_id")
                        for bot in bots
                    ),
                }
            return {
                "status": "failed" if orphan_runs else "passed",
                "schema_version": version,
                "jobs": jobs,
                "running_job": row,
                "recent_orphan_runs": orphan_runs,
                "relationship_scope": "LATEST_100_RUNS",
                "latest_completed_m5_open_utc": latest_bar,
                "duration_ms": round((monotonic() - started) * 1000, 2),
            }, counts
    except (sqlite3.Error, OSError, ValueError, TypeError, AttributeError):
        return {
            "status": "warning",
            "reason": "READONLY_DATABASE_CHECK_UNAVAILABLE",
            "duration_ms": round((monotonic() - started) * 1000, 2),
        }, None


def json_load(text, default):
    import json

    return json.loads(text) if text else default


router = APIRouter()


@router.get("/api/observability", include_in_schema=False)
def runtime_snapshot(request: Request):
    from urllib.parse import urlsplit

    try:
        allowed_host = urlsplit("//" + request.headers.get("host", "")).hostname in {
            "127.0.0.1",
            "localhost",
            "::1",
        }
    except ValueError:
        allowed_host = False
    if not allowed_host:
        raise HTTPException(403, "Loopback Host required")
    origin = request.headers.get("origin")
    if origin and origin != f"{request.url.scheme}://{request.headers.get('host')}":
        raise HTTPException(403, "Same-origin required")
    live = request.app.state.live_service
    pipeline = request.app.state.research_pipeline
    quote = getattr(live, "latest_quote", None)
    broker = getattr(pipeline, "_broker_servers", {}).get(live.configured_symbol)
    database, review = database_snapshot(
        request.app.state.database_path, live.configured_symbol, broker
    )
    task = getattr(pipeline, "_task", None)
    # Cached state only: no terminal calls, external fetches or recalculation.
    return {
        "source": "PYON_WORKFLOW_RUNTIME",
        "pid": os.getpid(),
        "observed_at_utc": datetime.now(UTC),
        **recorder.snapshot(),
        "database": database,
        "review": review,
        "quote": {
            "status": quote.data_status.value if quote else "UNAVAILABLE",
            "observed_at_utc": quote.observed_at_utc if quote else None,
            "source_timestamp_utc": quote.source_timestamp_utc if quote else None,
            "reasons": quote.reason_codes if quote else [],
        },
        "worker": {
            "state": "RUNNING" if task and not task.done() else "STOPPED",
            "last_cycle_at_utc": getattr(pipeline, "_last_cycle_at_utc", None),
            "last_error": type_name(getattr(pipeline, "_last_error", None)),
            "cycle_elapsed_ms": round(
                (monotonic() - pipeline._cycle_started_monotonic) * 1000, 2
            )
            if getattr(pipeline, "_cycle_started_monotonic", None)
            and getattr(pipeline, "_cycle_future", None)
            and not pipeline._cycle_future.done()
            else None,
        },
        "websocket_clients": len(getattr(live, "clients", [])),
        # OpenAPI flattens included routers, including FastAPI's lazy router branches.
        "endpoints": [
            {
                "path": path,
                "methods": sorted(
                    method.upper()
                    for method in operations
                    if method
                    in {"get", "post", "put", "patch", "delete", "head", "options"}
                ),
            }
            for path, operations in request.app.openapi().get("paths", {}).items()
            if path.startswith("/api/")
        ],
        "gaps": [
            "Browser form dispatch and rendered records are not instrumented; HTTP success is not UI completion.",
            "Stored review summaries require the current worker's cached broker identity; legacy unscoped rows are excluded.",
            "Source cache status is not proof of current external availability.",
            "No fills, P&L, profitability or model accuracy is verified by this monitor.",
        ],
    }


def type_name(value):
    # Worker errors are normally exception class names. Reject arbitrary messages.
    return (
        value
        if isinstance(value, str) and value.isidentifier() and len(value) < 80
        else "WORKER_ERROR"
        if value
        else None
    )
