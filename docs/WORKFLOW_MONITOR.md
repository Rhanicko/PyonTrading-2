# Local workflow monitor

The companion is a separate Python/FastAPI process, not a second trading engine.
The supported launcher starts the workstation on 8765, waits for readiness,
starts or reuses the matching monitor on 8766, then opens the workstation in
Chrome and the monitor in the default browser. Both listeners bind to 127.0.0.1.

## Start and recover

From the project root in PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/launch.py
# No browser tabs:
.\.venv\Scripts\python.exe scripts/launch.py --no-browser
# Independent foreground observer; keep the terminal open:
.\.venv\Scripts\python.exe scripts/monitor.py --target http://127.0.0.1:8765 --port 8766
```

Direct development `uvicorn` invocations do not start companions; use the
launcher or the independent command above. `PYON_MONITOR_PORT` changes the
companion port; `PYON_MONITOR_WARN_SECONDS` sets the overdue-operation warning
threshold (minimum 5 seconds, default 60). These are environment settings,
not changes to the Windows power plan or broker configuration.

The launcher serializes startup, checks identity **and target** before reuse,
and never stops an unrelated listener. If startup fails, inspect
`logs/monitor-error.log` and `logs/launcher.log`. The main workstation remains
available. Restarting the launcher is safe. A launcher-owned monitor reconnects
across short backend restarts and exits cleanly after 60 seconds without a
valid runtime response. A manually started monitor stays available while offline.
Closing its browser tab does not stop background monitoring.

## Architecture and data flow

```text
React / API calls --------> HTTP trace middleware
MT5 cached quote --------> quote-poll spans
Research worker ---------> job / analyst / eligibility spans
SQLite transactions -----> commit / rollback spans
WebSocket server sends --> delivery spans
                            |
                    bounded in-memory recorder
                            |
               GET /api/observability (read-only)
                            |
                 independent Python monitor
                   |                  |
             own SQLite          SSE /api/stream
                   |                  |
              diagnostics <---- interactive browser graph
```

Runtime instrumentation is in `backend/app/observability.py`; the companion is
`backend/monitoring/service.py`, its static UI is `backend/monitoring/static/`,
and its entry point is `scripts/monitor.py`. No new third-party dependency or
main-database migration is required. The main app remains FastAPI + React/Vite
and the existing SQLite archive. Existing architecture documentation is in
`docs/codebase/`.

## Source-mapped modules

| Module | Observed boundary | Important limitation |
| --- | --- | --- |
| Workstation UI | Built asset check and HTTP requests | Dispatch/render acknowledgment not instrumented |
| HTTP API | Request completion, duration, status and correlation ID | 200 does not prove business correctness |
| Protected controls | Existing operator-token route requests | No broker login, role system or orders added |
| Market source | Actual quote-poll spans and cached timestamp/status | Connected terminal is not a fresh price |
| Research sources | Source/calendar API requests | Provider internals and individual feeds not traced |
| Candle collector | Actual worker-cycle start/end | A completed cycle is not necessarily a new archived bar |
| Research jobs | Durable job span, job correlation ID | Source waits may prevent a new job |
| Coordinated analysts | Shared-snapshot execution and stored decision IDs | Agreement is not independent accuracy |
| Publication gates | Eligibility-check execution and stored proof state | A passing check is not a publication or fill |
| SQLite persistence | Transaction results, schema and bounded relationship query | Nested writes are not committed until outer atomic span succeeds |
| Signals/outcomes | History API requests | Touches are not fills or P&L |
| Replay/validation | API execution spans | Monitoring does not establish model quality |
| Live notifications | Successful or failed server sends | No browser receipt/render proof |
| Reports/exports | Actual monitoring JSON export | Business report workflow remains unverified |

There are 14 module groups and 15 mapped dependency edges. Additional animated
edges require recorded parent/child spans. The mapped workflow families are
UI/API reads, protected controls, completed-bar collection, atomic research
reviews/publication checks, streaming delivery, history/validation requests,
and companion checks/tests/reporting. Not every family is verified end to end.

## Reading the dashboard

The default Workflow view fits the available browser viewport. Activity,
errors, performance, tests and coverage open as separate tabs rather than
stacked sections. Long logs and expanded technical details scroll inside their
own panels, not the page. The compact inspector keeps its essential status,
timings and trace action visible; API/storage details are expandable. On phones,
selecting a node opens the inspector over the graph with a Back to workflow
control. Fit restores the complete graph after panning or zooming.

The near-black theme uses blue and purple for controls/selection, and red/crimson
for failures. Status labels remain explicit; healthy evidence stays green.
Streamed snapshots update existing graph nodes, counters, inspector fields and
activity rows in place, preserving focus, selection and manual pan/zoom.

**Live telemetry** means the companion is sending snapshots, not that the market
source is live. It samples the main runtime every 3 seconds and sends browser
snapshots every 2 seconds; it is not tick-by-tick tracing. The header shows the
age of the last runtime evidence. If no browser snapshot arrives for 10 seconds,
the UI marks modules unverified until fresh telemetry arrives. The graph footer
shows the latest recorded completion. Short operation pulses and animated edges
require recent evidence, expire automatically and respect reduced-motion settings.

- Green: the specifically described check/execution passed; not an entire module certification.
- Blue: a captured span is executing.
- Yellow: slow, stale, blocked, withheld or awaiting evidence; timeout alone is not confirmed failure.
- Red: a recorded exception/server error or an unavailable required source.
- Gray: no recent evidence, inactive or disconnected. Previous green states are not carried across disconnection.

Select a node for dependencies, endpoint templates, recent counts, durations
and the last trace. Drag nodes/canvas, zoom, fit, or select a workflow section.
The Activity tab accepts a correlation ID. HTTP responses expose their generated
ID in `X-Pyon-Trace-ID`; a background review uses its durable job ID. Nested
events retain parent IDs. A successful child write is provisional until its
outer atomic transaction commits. Recent counts are not lifetime success rates.

Errors identify the module, expected and actual result, observation time,
severity, available correlation ID and an investigation suggestion. Graph motion
requires an observed parent-child relationship, not just a green node.

Performance reports the main PID's Windows working set and CPU-time deltas,
disk usage, diagnostic query time and observer round-trip latency. Unavailable
metrics stay unavailable. These are samples including monitoring overhead, not
an SLA or an external-provider latency benchmark.

## Health checks versus isolated tests

**Run health checks** performs read-only HTTP identity/frontend checks and
evaluates actual cached source, worker, stored review and database evidence.
The main database is opened with `mode=ro`, `query_only` and a bounded query
budget. The relationship check covers the latest 100 runs, not every record.
Unknown UI workflows, live CRUD, role permissions and full replay/report
integration are skipped, never shown as passed. A source failure remains visible.

**Run isolated tests** executes only an allowlisted pytest command, without a
shell or user-supplied paths. Suites cover operator/WebSocket authorization,
temporary SQLite storage/transaction behavior and fake-adapter streaming
integration. One suite may run at a time, with a 120-second bound. Temporary
test files are cleaned by the test runner. Main-record CRUD, live MT5, paid
providers and trading profitability are outside this test runner's claims.
Check history and JSON exports include actual results; raw exception messages,
stdout and stack traces are not exported.

Developer verification commands:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
Set-Location ..\frontend
npm.cmd test
npm.cmd run build
npm.cmd exec playwright test -- --config playwright.monitor.config.ts
```

## Retention, safety and gaps

`data/workflow-monitor-<port>.sqlite` is separate from the business database.
It retains 20,000 events, 1,200 sampled metrics and 100 check reports. The main
in-memory ring holds 1,200 events; events can be missed during long disconnects
or bursts. The UI reports buffer turnover, not a guaranteed lossless event log.
Statistics and errors are scoped to recent retained windows. Earlier check
reports can be loaded explicitly. No trading records are deleted or rewritten.

No request bodies, header values, full SQL, bind values, credentials, account
balances, quote prices or raw stack traces are captured by the recorder.
Module labels, route templates and exception class names are retained. The
monitor rejects foreign Host/Origin/cross-site browser requests, disallows
framing and remote assets, and uses no external CDN. This is a same-computer
boundary, not authentication against other local programs/users.

Uninstrumented frontend dispatch/render acknowledgments, provider internals,
individual-query traces, full database integrity scans and long-duration
reliability remain unverified. The monitor diagnoses source blocks; it must
not guess broker clocks, invent quotes, relax publication gates or claim profit.
