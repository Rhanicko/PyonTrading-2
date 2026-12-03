# Workflow monitoring audit — 29 November 2026 PHT

## Later dark-theme and live-rendering regression pass

Reproduced a real rendering bug: each SSE snapshot replaced graph nodes,
metrics and inspector content, losing keyboard focus. Graph, metrics, inspector
fields and immutable log rows now update in place; unchanged detail/test content
is retained. The UI uses the supplied blue/purple/red palette over near-black
surfaces. Real-event pulses and edges expire without replaying on duplicates.
Silent-stream recovery and late bootstrap responses have regression coverage.

Fresh verification for this frontend-only pass:

- 20 Chromium monitor tests passed, including real SSE DOM/focus persistence,
  changed status/counts and latest-trace selection, activity-row focus,
  reduced motion, expired traffic, bootstrap races, silence/recovery, mobile
  controls and compact screen-fit cases.
- 146 frontend unit tests, Vite/TypeScript build and JavaScript syntax passed.
- 11 backend monitoring tests passed from `backend/`, with two existing
  dependency deprecations. An initial root-directory invocation failed imports;
  no application change was needed to correct that invocation.
- Actual monitor on 8766 received SSE frames and displayed live telemetry.
  1366x650 and 1920x980 both had exact viewport-height documents, no horizontal
  overflow, no default inspector scrolling and no browser page errors.
- Screenshots: `output/playwright/workflow-dark-live-1366.png` and
  `output/playwright/workflow-dark-live-1920.png`.

No Python runtime or signal/database behavior changed. The main source still
reports `SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING`; telemetry connectivity
is not market-price availability. Full backend and main-workstation E2E suites
were not repeated for this later pass. Earlier broad results below are retained
as historical verification, not claimed as fresh runs for this refinement.

## Assessment

The separate Python/FastAPI companion is running at `http://127.0.0.1:8766`,
connected to the instrumented workstation at `http://127.0.0.1:8765`. It
captures actual HTTP, quote-poll, worker, analyst, publication-check,
transaction and WebSocket-send executions. This is a diagnostic tool, not
certification of every business feature, a lossless tracing platform or a
trading-performance validator. No broker-order functionality was introduced.

The normal launcher opened the dashboard and reused both existing process IDs
on a subsequent launch. Before activation, the database backup's SQLite
`quick_check` returned `ok`.

## Inventory

| Item | Verified scope |
| --- | --- |
| Module groups | 14, documented in `WORKFLOW_MONITOR.md` |
| Workflow families mapped | 7: UI/API reads, controls, collection, research/publication, streaming, history/validation, companion diagnostics/reporting |
| Mapped dependency edges | 15; additional animation requires captured parent-child spans |
| API inventory | 48 OpenAPI path templates / 50 HTTP method operations |
| Other instrumentation | Hidden `/api/observability` read endpoint and actual `/ws/live` server sends |
| Active HTTP probes | Readiness identity, built frontend and runtime evidence contract |
| Persistence check | Schema, job-state counts, source-scoped last review/archive and latest-100-run parent relationship query |
| Main schema | 18, unchanged by monitoring |
| Main signal history | 36 rows before activation and 36 at final verification |

Inventory is not a list of 50 passing integration tests. Requests are
instrumented when they execute; not every endpoint was manually exercised
against live services. UI-render acknowledgment and provider internals remain
uninstrumented and explicitly unverified.

## Verification results

| Check | Final result |
| --- | --- |
| Full backend pytest suite | 787 passed, 0 failed, 0 errors, 0 skipped |
| Focused monitoring/launcher regressions | 23 passed; repeated subset |
| Frontend unit suite | 146 passed across 30 files |
| TypeScript / Vite production build | Passed |
| New monitoring Playwright suite | 8 passed |
| Isolated suites invoked through live dashboard | 41 passed, 0 failed, 0 skipped; repeats existing backend cases |
| Focused Ruff / JavaScript syntax checks | Passed |
| Scoped diff whitespace check | Passed; CRLF conversion notices only |
| Foreign Origin against running monitor | HTTP 403 |
| Live browser tracing | Real request correlation appeared automatically; no page errors |
| Graph behavior | Actual dragging moved a node; zoom/fit and section filtering verified |
| Responsive checks | 375, 390, 768, 1024, 1440 and 1920 pixels |
| Real mobile screenshot | No page-wide horizontal overflow at 390 pixels |
| Short availability check | Six successful readiness/monitor observations; no monitoring storage errors |

The three main test categories contain **941 passing cases**: 787 backend,
146 frontend unit and 8 browser cases. Focused reruns and the 41-test dashboard
run overlap the backend tests and are not additional independent coverage.
The previous audit's 198-case workstation browser suite was **not rerun** for
this change; the standalone monitor has its own suite.

The full JUnit-producing backend run emitted 73 warnings: two dependency
deprecations and 71 `record_property`/JUnit xunit2 compatibility warnings.
The focused run emitted the two dependency deprecations. These are not test
failures but are not presented as resolved. No app dependency was added or
upgraded; the formatter was temporary tooling only.

## Problems found and corrected during implementation

1. No cross-module runtime trace existed. Added bounded correlated spans,
   without collecting bodies, credentials, SQL or bind values.
2. FastAPI lazy included routers produced an empty inventory. A failing
   nested-router test now verifies the OpenAPI-based inventory.
3. SVG pointer capture prevented selection. Browser tests reproduced the
   problem; selection now works alongside dragging.
4. A trace selected before ingestion stayed empty. It now keeps listening,
   with ordering protection when the filter changes or clears.
5. Successful readiness/DB reads could mask overdue requests or failed
   transactions. Actual failures and overdue executions now retain priority.
6. Event-stream loss left old green indicators visible. Disconnection now
   clears current health and marks previous execution evidence historical.
7. Isolated-test history was not capped. A temporary-database regression
   verifies the 100-report retention limit.
8. Windows can measure a tiny operation as zero milliseconds. Corrected and
   tested the zero-threshold warning boundary.

Additional focused checks verify real SQLite rollback after a duplicate-key
failure, event deduplication, bounded buffers, parent IDs, secret exclusion,
non-loopback target rejection, foreign Host/Origin rejection, read-only main
database access and rejection of arbitrary test-command paths.

## Live findings

At approximately 12:05 PHT, runtime collection and schema/job queries passed,
with zero missing parents among the latest 100 research runs. The core worker
was running, but its required market source remained:

```text
SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING
```

The latest source-scoped completed M5 archive open was
`2026-11-27T14:40:00+00:00`. The stored v12 review had 11 matching analyst
decision IDs and `WITHHELD` proof, but was historical, not a current review.
The monitor does not guess a clock offset or relabel an old quote as live.

The final read-only health run reported **3 passed, 1 failed, 7 skipped**.
The failure was the unavailable required market source. Skips included
unobserved recent research/publication execution and UI/CRUD/full-integration
paths not exercised by these probes. Those skips are not software-test passes.
The separate 41 isolated regressions do not prove fresh MT5 data or profitable
signals.

Combined main-health/monitor-state request times across six observations were
810, 159, 109, 120, 681 and 175 ms while tests also ran. This is a small
operational sample, not a load test, SLA, overhead comparison or reliability soak.

## Remaining limits / next verification

- Verify fresh MT5 timestamps, completed bars, new coordinated jobs and normal
  publication/withholding once advancing source-backed ticks return.
- Frontend dispatch-to-rendered-record confirmation is not captured.
- Individual queries, provider internals, every source refresh and full stack
  traces are not collected. Their absence is not evidence of success.
- Recent-window statistics are not lifetime rates. Buffers can lose events
  during bursts or prolonged monitoring disconnects.
- Bounded relationship queries are not a full database integrity audit.
- The dashboard runner exposes allowlisted temporary-data suites, not
  unrestricted commands or live CRUD against business records.
- Startup/reuse was exercised; the entire 60-second offline-exit grace path,
  extended restart stress and overnight reliability were not separately soaked.
- Profitability, fills, complete costs and prediction calibration remain outside
  the monitoring feature's claims.

## Evidence

- Guide: `docs/WORKFLOW_MONITOR.md`
- Backend XML: `output/playwright/workflow-backend-results.xml`
- Focused XML: `output/playwright/workflow-focused-results.xml`
- Browser XML: `output/playwright/workflow-browser-results.xml`
- Real screenshots: `output/playwright/workflow-monitor-live-1440.png` and
  `output/playwright/workflow-monitor-live-390.png`
- Backup: `data/backups/before-workflow-monitor-20261129.sqlite`

No commits, pushes, deployments, signal-rule relaxation, synthetic live signals,
main-schema migrations, trading-account changes or broker orders were made.
Unrelated existing worktree changes were preserved.
