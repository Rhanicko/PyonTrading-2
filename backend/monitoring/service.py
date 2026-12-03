"""Read-only companion service with its own bounded diagnostic history."""

import asyncio
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from time import monotonic
from urllib.parse import urlsplit

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse


HERE = Path(__file__).parent
# Topology is source-mapped; status is always evidence-based, never inferred from an edge.
MODULES = [
    ("frontend", "Workstation UI", "React client and built assets", [], ["/"]),
    (
        "api",
        "HTTP API",
        "FastAPI requests and response completion",
        [],
        ["/api/health"],
    ),
    (
        "controls",
        "Protected controls",
        "Local operator authorization; monitoring never changes controls",
        ["local_settings", "research_operations_controls"],
        ["/api/settings", "/api/research/pipeline/control"],
    ),
    (
        "source",
        "Market source",
        "Cached MT5 quote status; terminal connectivity is not fresh pricing",
        [],
        ["/api/quote"],
    ),
    (
        "sources",
        "Research sources",
        "Calendar and official source APIs; cached context is advisory",
        ["calendar_snapshots"],
        ["/api/sources/research-status", "/api/news/intelligence"],
    ),
    (
        "collector",
        "Candle collector",
        "Completed-bar archive and serialized worker cycles",
        ["market_candles", "research_jobs"],
        ["/api/research/pipeline"],
    ),
    (
        "research",
        "Research jobs",
        "Durable completed-M5 review workflow",
        ["research_jobs", "research_runs"],
        ["/api/research/jobs"],
    ),
    (
        "analysts",
        "Coordinated analysts",
        "Shared decision snapshot; agreement is not prediction accuracy",
        ["research_evidence"],
        ["/api/research"],
    ),
    (
        "publication",
        "Publication gates",
        "Eligibility evaluation, not automatic order execution",
        ["signal_history", "frozen_research_decisions"],
        ["/api/research/live-watch"],
    ),
    (
        "database",
        "SQLite persistence",
        "Read-only diagnostics plus observed transaction commit/rollback",
        ["schema_migrations", "research_runs"],
        ["/api/observability"],
    ),
    (
        "history",
        "Signals & outcomes",
        "Frozen signal levels and observed price follow-ups, not fills",
        ["signal_history", "signal_forward_outcomes"],
        ["/api/signals/history"],
    ),
    (
        "validation",
        "Replay & validation",
        "Requested evidence checks; not proof of profitability",
        ["model_versions", "research_labels"],
        ["/api/research/validation", "/api/backtests"],
    ),
    (
        "stream",
        "Live notifications",
        "WebSocket server send results, not browser rendering confirmation",
        [],
        ["/ws/live"],
    ),
    (
        "reports",
        "Reports & exports",
        "Monitoring JSON export; business report completion unverified",
        [],
        ["monitor:/api/export"],
    ),
]
EDGES = [
    ("frontend", "api"),
    ("api", "controls"),
    ("api", "source"),
    ("sources", "analysts"),
    ("source", "collector"),
    ("collector", "database"),
    ("collector", "research"),
    ("research", "analysts"),
    ("analysts", "publication"),
    ("publication", "database"),
    ("database", "history"),
    ("history", "validation"),
    ("database", "stream"),
    ("stream", "frontend"),
    ("validation", "reports"),
]
NODE_IDS = {row[0] for row in MODULES}
TEST_SUITES = {
    "authorization": [
        "tests/test_operator_access.py",
        "tests/test_websocket_security.py",
    ],
    "storage": ["tests/test_research_pipeline_storage.py"],
    "streaming": ["tests/test_live_service.py"],
}


def utc():
    return datetime.now(UTC).isoformat()


def age(value):
    try:
        return (datetime.now(UTC) - datetime.fromisoformat(value)).total_seconds()
    except (ValueError, TypeError):
        return None


class Monitor:
    def __init__(self, target, database, warning_seconds=60):
        parsed = urlsplit(target)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username
            or parsed.password
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("Monitoring target must be a plain loopback HTTP origin")
        self.target = target.rstrip("/")
        self.database = database
        self.warning_seconds = max(5, warning_seconds)
        self.runtime = None
        self.connected = False
        self.last_received = None
        self.error = None
        self.checks = []
        self.last_check_at = None
        self.check_lock = asyncio.Lock()
        self.check_started = 0
        self.test_lock = asyncio.Lock()
        self.test_report = None
        self.test_process = None
        self.latency_ms = None
        self.storage_error = None
        database.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                "PRAGMA journal_mode=WAL; CREATE TABLE IF NOT EXISTS events (boot TEXT, seq INTEGER, trace TEXT, payload TEXT, PRIMARY KEY(boot,seq));"
                "CREATE INDEX IF NOT EXISTS monitor_trace ON events(trace);"
                "CREATE TABLE IF NOT EXISTS samples (id INTEGER PRIMARY KEY, observed TEXT, payload TEXT);"
                "CREATE TABLE IF NOT EXISTS checks (id INTEGER PRIMARY KEY, observed TEXT, payload TEXT);"
            )

    def connect(self):
        return closing_transaction(self.database)

    def accept(self, payload, latency_ms):
        if payload.get("source") != "PYON_WORKFLOW_RUNTIME" or not payload.get(
            "boot_id"
        ):
            raise ValueError("Unexpected runtime identity")
        self.runtime, self.connected, self.error = payload, True, None
        self.last_received, self.latency_ms = utc(), latency_ms
        try:
            with self.connect() as db:
                for row in payload.get("events", [])[-1200:]:
                    if row.get("node") not in NODE_IDS:
                        continue
                    db.execute(
                        "INSERT OR IGNORE INTO events VALUES (?,?,?,?)",
                        (
                            payload["boot_id"],
                            row["seq"],
                            row["correlation_id"],
                            json.dumps(row),
                        ),
                    )
                db.execute(
                    "DELETE FROM events WHERE rowid NOT IN (SELECT rowid FROM events ORDER BY rowid DESC LIMIT 20000)"
                )
                sample = {
                    "latency_ms": latency_ms,
                    "database_ms": payload.get("database", {}).get("duration_ms"),
                    "active": len(payload.get("active", [])),
                    "metrics": process_metrics(payload.get("pid")),
                }
                db.execute(
                    "INSERT INTO samples(observed,payload) VALUES (?,?)",
                    (utc(), json.dumps(sample)),
                )
                db.execute(
                    "DELETE FROM samples WHERE id NOT IN (SELECT id FROM samples ORDER BY id DESC LIMIT 1200)"
                )
            self.storage_error = None
        except (sqlite3.Error, OSError) as error:
            self.storage_error = type(error).__name__

    def disconnect(self, reason):
        self.connected, self.error = False, reason

    async def collect(self, client):
        started = monotonic()
        try:
            response = await client.get(self.target + "/api/observability")
            response.raise_for_status()
            if len(response.content) > 2_000_000:
                raise ValueError("Runtime response exceeds bounded size")
            await asyncio.to_thread(
                self.accept, response.json(), round((monotonic() - started) * 1000, 2)
            )
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            self.disconnect(type(error).__name__)

    def recent_events(self, trace=None, limit=180):
        try:
            with self.connect() as db:
                rows = (
                    db.execute(
                        "SELECT payload FROM events WHERE trace=? ORDER BY rowid DESC LIMIT ?",
                        (trace, limit),
                    )
                    if trace
                    else db.execute(
                        "SELECT payload FROM events ORDER BY rowid DESC LIMIT ?",
                        (limit,),
                    )
                )
                return [json.loads(row[0]) for row in rows]
        except sqlite3.Error as error:
            self.storage_error = type(error).__name__
            return []

    def state(self):
        runtime = self.runtime or {}
        connected = self.connected and (age(self.last_received) or 0) < 12
        events = self.recent_events()
        nodes = []
        for identity, title, description, tables, endpoints in MODULES:
            rows = [r for r in events if r["node"] == identity and r["phase"] == "end"]
            active = (
                [r for r in runtime.get("active", []) if r["node"] == identity]
                if connected
                else []
            )
            recent = (
                rows[0]
                if rows
                and age(rows[0]["timestamp"]) is not None
                and 0 <= age(rows[0]["timestamp"]) < 90
                else None
            )
            status = recent["status"] if connected and recent else "unverified"
            detail = "No recent completed execution observed"
            if recent and connected:
                detail = recent.get("reason") or recent["operation"]
            if active:
                status = (
                    "warning"
                    if max(r["elapsed_ms"] for r in active)
                    > self.warning_seconds * 1000
                    else "processing"
                )
                detail = (
                    "Operation overdue; not a confirmed failure"
                    if status == "warning"
                    else "Execution in progress"
                )
            if connected and identity == "api":
                status, detail = (
                    "passed",
                    "Runtime identity and cached-state contract received; not all endpoints verified",
                )
            if connected and identity == "database":
                status, detail = (
                    runtime.get("database", {}).get("status", "unverified"),
                    "Read-only schema and job queries; not a complete integrity audit",
                )
                if runtime.get("database", {}).get("recent_orphan_runs"):
                    detail = "Recent research runs have missing job parents; inspect preserved evidence, do not delete it"
            if connected and identity == "source":
                quote = runtime.get("quote", {})
                fresh = quote.get("status") == "LIVE" and all(
                    age(quote.get(key)) is not None and -2 <= age(quote.get(key)) <= 5
                    for key in ("observed_at_utc", "source_timestamp_utc")
                )
                status = (
                    "passed"
                    if fresh
                    else "warning"
                    if quote.get("status") in {"STALE", "DELAYED", "MARKET_CLOSED"}
                    else "failed"
                )
                detail = (
                    "Fresh cached quote"
                    if fresh
                    else "Quote freshness unverified (cached LIVE)"
                    if quote.get("status") == "LIVE"
                    else "Source not live: " + quote.get("status", "UNAVAILABLE")
                )
                if not fresh and quote.get("reasons"):
                    detail += " / " + ", ".join(quote["reasons"][:6])
            if connected and identity == "collector":
                worker = runtime.get("worker", {})
                if worker.get("last_error"):
                    status, detail = "failed", worker["last_error"]
                elif worker.get("state") != "RUNNING":
                    status, detail = (
                        "warning",
                        "Worker stopped or paused; inspect Monitoring controls",
                    )
                elif (
                    age(worker.get("last_cycle_at_utc")) is None
                    or age(worker.get("last_cycle_at_utc")) > self.warning_seconds
                ):
                    status, detail = (
                        "warning",
                        "No recent completed cycle; source wait or backpressure needs investigation",
                    )
                if (
                    worker.get("cycle_elapsed_ms")
                    and worker["cycle_elapsed_ms"] > self.warning_seconds * 1000
                ):
                    status, detail = (
                        "warning",
                        "Worker cycle overdue; awaiting completion, not assumed failed",
                    )
            if connected and identity in {"analysts", "publication"}:
                review = runtime.get("review")
                if (
                    review
                    and age(review.get("observed_at_utc")) is not None
                    and -2 <= age(review["observed_at_utc"]) < 600
                ):
                    if identity == "analysts":
                        status, detail = (
                            ("passed" if review.get("aligned") else "failed"),
                            f"{review.get('bot_count', 0)} analysts; shared decision {review.get('decision_id')}",
                        )
                    else:
                        status, detail = (
                            "warning",
                            f"Last stored proof: {review.get('publication_state')}. Eligibility is not publication or a fill.",
                        )
            # Reachability / a successful read must never erase a confirmed
            # transaction error or an overdue executing operation.
            if connected and recent and recent["status"] == "failed":
                status, detail = "failed", recent.get("reason") or recent["operation"]
            elif active and status != "failed":
                overdue = (
                    max(r["elapsed_ms"] for r in active) > self.warning_seconds * 1000
                )
                status = "warning" if overdue else "processing"
                detail = (
                    "Operation overdue; not a confirmed failure"
                    if overdue
                    else "Execution in progress"
                )
            successful = sum(r["status"] == "passed" for r in rows)
            failed = sum(r["status"] == "failed" for r in rows)
            nodes.append(
                {
                    "id": identity,
                    "title": title,
                    "description": description,
                    "status": status,
                    "detail": detail,
                    "tables": tables,
                    "endpoints": endpoints,
                    "active": len(active),
                    "successes": successful,
                    "failures": failed,
                    "average_ms": round(
                        sum(r["duration_ms"] or 0 for r in rows) / len(rows), 2
                    )
                    if rows
                    else None,
                    "last_event": rows[0] if rows else None,
                }
            )
        trends = []
        try:
            with self.connect() as db:
                trends = [
                    {"at": r[0], **json.loads(r[1])}
                    for r in db.execute(
                        "SELECT observed,payload FROM samples ORDER BY id DESC LIMIT 60"
                    )
                ][::-1]
        except sqlite3.Error:
            pass
        errors = [
            {
                "module": r["node"],
                "timestamp": r["timestamp"],
                "severity": "error",
                "expected": "Operation completes without an exception or server error",
                "actual": r["reason"],
                "trace": r["correlation_id"],
                "suggestion": "Inspect the correlated spans and local server log; no credentials are collected.",
            }
            for r in events
            if r["phase"] == "end" and r["status"] == "failed"
        ]
        errors = [
            {
                "module": node["id"],
                "timestamp": self.last_received,
                "severity": "error" if node["status"] == "failed" else "warning",
                "expected": node["description"],
                "actual": node["detail"],
                "trace": node["last_event"]["correlation_id"]
                if node["last_event"]
                else None,
                "suggestion": "Check the module inspector and source-doctor diagnostics. Unavailable dependencies must not be bypassed.",
            }
            for node in nodes
            if node["status"] in {"warning", "failed"}
        ] + errors
        return {
            "source": "PYON_WORKFLOW_MONITOR",
            "connected": connected,
            "target": self.target,
            "observed_at_utc": utc(),
            "last_received": self.last_received,
            "connection_error": self.error,
            "nodes": nodes,
            "edges": EDGES,
            "events": events,
            "errors": errors,
            "active": runtime.get("active", []) if connected else [],
            "checks": self.checks,
            "last_check_at": self.last_check_at,
            "trends": trends,
            "test_report": self.test_report,
            "tests_running": self.test_lock.locked(),
            "endpoints": runtime.get("endpoints", []),
            "runtime_boot_id": runtime.get("boot_id"),
            "review": runtime.get("review"),
            "database": runtime.get("database"),
            "worker": runtime.get("worker"),
            "storage_error": self.storage_error,
            "dropped_events": runtime.get("dropped_events", 0),
            "retention": "20,000 events / 1,200 samples / 100 health checks. Statistics cover the latest 180 events, not lifetime rates.",
            "gaps": runtime.get("gaps", [])
            + [
                "Topology shows source-mapped dependencies; only recorded spans animate.",
                "Provider internals, individual SQL statements, browser render acknowledgments and full stack traces are not collected.",
                "CRUD and experiments are never run against business records by this dashboard.",
            ],
        }

    async def run_checks(self, client):
        if self.check_lock.locked() or monotonic() - self.check_started < 10:
            raise HTTPException(
                429, "Checks already running or cooldown active (10 seconds)"
            )
        async with self.check_lock:
            self.check_started = monotonic()
            await self.collect(client)
            rows = []
            for name, path in [
                ("HTTP readiness contract", "/api/health"),
                ("Built frontend", "/"),
            ]:
                start = monotonic()
                try:
                    response = await client.get(self.target + path)
                    if path == "/api/health":
                        value = response.json()
                        valid = (
                            response.status_code == 200
                            and value.get("source") == "PYONTRADING2"
                            and value.get("ready") is True
                        )
                    else:
                        valid = (
                            response.status_code == 200
                            and "text/html" in response.headers.get("content-type", "")
                            and '<div id="root"' in response.text
                        )
                    rows.append(
                        {
                            "name": name,
                            "status": "passed" if valid else "failed",
                            "reason": "Expected contract received; not end-to-end UI proof"
                            if valid
                            else "Expected identity/asset contract missing",
                            "duration_ms": round((monotonic() - start) * 1000, 2),
                        }
                    )
                except (httpx.HTTPError, ValueError, AttributeError) as error:
                    rows.append(
                        {
                            "name": name,
                            "status": "failed",
                            "reason": type(error).__name__,
                        }
                    )
            state = self.state()
            for identity in (
                "database",
                "source",
                "collector",
                "analysts",
                "publication",
            ):
                node = next(n for n in state["nodes"] if n["id"] == identity)
                rows.append(
                    {
                        "name": node["title"],
                        "status": "skipped"
                        if node["status"] == "unverified"
                        else node["status"],
                        "reason": node["detail"],
                    }
                )
            for name in (
                "Browser form to rendered-record workflow",
                "Live CRUD / mutations",
                "Authorization and role regression suite",
                "Full replay / report integration suite",
            ):
                rows.append(
                    {
                        "name": name,
                        "status": "skipped",
                        "reason": "Not exercised by read-only checks. Run the isolated repository test suites; no business data is changed.",
                    }
                )
            self.checks, self.last_check_at = rows, utc()
            try:
                with self.connect() as db:
                    db.execute(
                        "INSERT INTO checks(observed,payload) VALUES (?,?)",
                        (self.last_check_at, json.dumps(rows)),
                    )
                    db.execute(
                        "DELETE FROM checks WHERE id NOT IN (SELECT id FROM checks ORDER BY id DESC LIMIT 100)"
                    )
            except sqlite3.Error as error:
                self.storage_error = type(error).__name__
            return rows

    async def run_tests(self, suite):
        if suite not in {*TEST_SUITES, "all"}:
            raise ValueError("Unknown isolated test suite")
        if self.test_lock.locked():
            raise HTTPException(429, "An isolated test suite is already running")
        async with self.test_lock:
            from xml.etree import ElementTree

            files = (
                [path for values in TEST_SUITES.values() for path in values]
                if suite == "all"
                else TEST_SUITES[suite]
            )
            started = monotonic()
            with tempfile.TemporaryDirectory(prefix="pyon-monitor-tests-") as directory:
                result = Path(directory) / "results.xml"
                # Fixed allowlist, no shell, no user-selected paths or command arguments.
                command = [
                    sys.executable,
                    "-m",
                    "pytest",
                    *files,
                    "-q",
                    "--tb=no",
                    "--junitxml",
                    str(result),
                ]
                environment = {
                    key: value
                    for key, value in os.environ.items()
                    if not key.startswith("PYON_")
                    and key not in {"PYTEST_ADDOPTS", "PYTEST_PLUGINS", "PYTHONPATH"}
                }
                environment["PYON_MT5_AUTO_START"] = "0"
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                process = await asyncio.create_subprocess_exec(
                    *command,
                    cwd=HERE.parent,
                    env=environment,
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                    creationflags=flags,
                )
                self.test_process = process
                try:
                    await asyncio.wait_for(process.wait(), timeout=120)
                except (TimeoutError, asyncio.CancelledError):
                    process.kill()
                    await process.wait()
                    self.test_report = {
                        "suite": suite,
                        "status": "warning",
                        "reason": "TEST_TIMEOUT_OR_SHUTDOWN",
                        "observed_at_utc": utc(),
                    }
                    raise
                finally:
                    self.test_process = None
                cases = (
                    ElementTree.parse(result).getroot().findall(".//testcase")
                    if result.exists()
                    else []
                )
                failed = sum(
                    case.find("failure") is not None or case.find("error") is not None
                    for case in cases
                )
                skipped = sum(case.find("skipped") is not None for case in cases)
                self.test_report = {
                    "suite": suite,
                    "scope": "ISOLATED_TEMPORARY_DATA",
                    "observed_at_utc": utc(),
                    "status": "passed"
                    if process.returncode == 0 and cases
                    else "failed",
                    "exit_code": process.returncode,
                    "passed": len(cases) - failed - skipped,
                    "failed": failed,
                    "skipped": skipped,
                    "duration_ms": round((monotonic() - started) * 1000, 2),
                    "cases": [
                        {
                            "name": case.get("name"),
                            "status": "failed"
                            if case.find("failure") is not None
                            or case.find("error") is not None
                            else "skipped"
                            if case.find("skipped") is not None
                            else "passed",
                        }
                        for case in cases
                    ],
                    "limitation": "Temporary-data regressions only; not live MT5, external-provider or profitability validation. Raw output and stack traces are not exported.",
                }
            with self.connect() as db:
                db.execute(
                    "INSERT INTO checks(observed,payload) VALUES (?,?)",
                    (utc(), json.dumps([self.test_report])),
                )
                db.execute(
                    "DELETE FROM checks WHERE id NOT IN (SELECT id FROM checks ORDER BY id DESC LIMIT 100)"
                )
            return self.test_report


@asynccontextmanager
async def http_client():
    async with httpx.AsyncClient(
        timeout=3, trust_env=False, follow_redirects=False
    ) as client:
        yield client


@contextmanager
def closing_transaction(path):
    with closing(sqlite3.connect(path, timeout=0.3)) as db, db:
        yield db


def process_metrics(pid):
    """Windows working set and cumulative CPU time; unavailable elsewhere, never invented."""
    disk = shutil.disk_usage(HERE)
    result = {
        "pid": pid,
        "working_set_mb": None,
        "cpu_time_seconds": None,
        "logical_processors": os.cpu_count() or 1,
        "disk_free_gb": round(disk.free / 1024**3, 2),
        "disk_used_percent": round(disk.used / disk.total * 100, 1),
    }
    if os.name != "nt" or not isinstance(pid, int) or pid <= 0:
        return result
    import ctypes
    from ctypes import wintypes

    class Memory(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            *[
                (key, ctypes.c_size_t)
                for key in (
                    "PeakWorkingSetSize",
                    "WorkingSetSize",
                    "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage",
                    "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage",
                    "PagefileUsage",
                    "PeakPagefileUsage",
                )
            ],
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.GetProcessTimes.argtypes = [
        wintypes.HANDLE,
        *([ctypes.POINTER(wintypes.FILETIME)] * 4),
    ]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(Memory),
        wintypes.DWORD,
    ]
    handle = kernel.OpenProcess(0x1000 | 0x10, False, pid)
    if handle:
        try:
            memory = Memory()
            memory.cb = ctypes.sizeof(memory)
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.cb):
                result["working_set_mb"] = round(memory.WorkingSetSize / 1024**2, 1)
            times = [wintypes.FILETIME() for _ in range(4)]
            if kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
                result["cpu_time_seconds"] = (
                    sum((t.dwHighDateTime << 32) + t.dwLowDateTime for t in times[2:])
                    / 10_000_000
                )
        finally:
            kernel.CloseHandle(handle)
    return result


def create_app(target, database, *, collect=True, stop_when_offline=False):
    monitor = Monitor(
        target,
        database,
        warning_seconds=float(os.getenv("PYON_MONITOR_WARN_SECONDS", "60")),
    )

    @asynccontextmanager
    async def lifespan(app):
        async def poll():
            offline_at = None
            async with http_client() as client:
                while True:
                    try:
                        await monitor.collect(client)
                    except Exception as error:
                        monitor.disconnect(type(error).__name__)
                    offline_at = (
                        None if monitor.connected else offline_at or monotonic()
                    )
                    # Launcher-owned companion exits gracefully after a restart grace period.
                    if (
                        stop_when_offline
                        and offline_at
                        and monotonic() - offline_at > 60
                    ):
                        app.state.server.should_exit = True
                        return
                    await asyncio.sleep(3)

        task = asyncio.create_task(poll()) if collect else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            if monitor.test_process and monitor.test_process.returncode is None:
                monitor.test_process.kill()
                await monitor.test_process.wait()

    app = FastAPI(
        title="PyonTrading Workflow Monitor",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.monitor = monitor

    @app.middleware("http")
    async def local_boundary(request, call_next):
        host = request.headers.get("host", "")
        try:
            valid = urlsplit("//" + host).hostname in {"127.0.0.1", "localhost", "::1"}
        except ValueError:
            valid = False
        origin = request.headers.get("origin")
        if (
            not valid
            or (origin and origin != f"{request.url.scheme}://{host}")
            or request.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse(
                {"detail": "Loopback, same-origin access required"}, status_code=403
            )
        response = await call_next(request)
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    @app.get("/health")
    def health():
        return {
            "source": "PYON_WORKFLOW_MONITOR",
            "ready": True,
            "target": monitor.target,
        }

    @app.get("/api/state")
    def state():
        return monitor.state()

    @app.get("/api/events")
    def events(trace: str = ""):
        if len(trace) > 100:
            raise HTTPException(422, "Trace ID too long")
        return monitor.recent_events(trace or None, 400)

    @app.get("/api/check-history")
    def check_history():
        with monitor.connect() as db:
            return [
                {"at": row[0], "results": json.loads(row[1])}
                for row in db.execute(
                    "SELECT observed,payload FROM checks ORDER BY id DESC LIMIT 100"
                )
            ]

    @app.post("/api/checks")
    async def checks():
        async with http_client() as client:
            return await monitor.run_checks(client)

    @app.get("/api/export")
    def export():
        return JSONResponse(
            monitor.state(),
            headers={
                "Content-Disposition": 'attachment; filename="pyon-workflow-report.json"'
            },
        )

    @app.post("/api/tests/{suite}")
    async def tests(suite: str):
        try:
            return await monitor.run_tests(suite)
        except ValueError:
            raise HTTPException(422, "Unknown allowlisted suite") from None
        except TimeoutError:
            raise HTTPException(
                504, "Isolated tests exceeded 120 seconds; owned process stopped"
            ) from None

    @app.get("/api/stream")
    async def stream(request: Request):
        async def generate():
            while not await request.is_disconnected():
                value = await asyncio.to_thread(monitor.state)
                yield "data: " + json.dumps(value) + "\n\n"
                await asyncio.sleep(2)

        return StreamingResponse(
            generate(),
            media_type="text/event-stream",
            headers={"X-Accel-Buffering": "no"},
        )

    @app.get("/")
    def index():
        return FileResponse(HERE / "static/index.html")

    @app.get("/monitor.js")
    def javascript():
        return FileResponse(HERE / "static/monitor.js", media_type="text/javascript")

    @app.get("/monitor.css")
    def css():
        return FileResponse(HERE / "static/monitor.css", media_type="text/css")

    return app
