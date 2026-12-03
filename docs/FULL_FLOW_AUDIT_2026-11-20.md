# PyonTrading 2: full-flow audit, 20 November 2026

## Verdict and scope

The core signal-research flow is operating, but it is not yet a validated
profitable signal provider or a proven unattended 24/7 service. Software test
success does not remove the reliability, authorization and research gaps below.

This was an audit, not a remediation pass. No application code, broker account,
operator configuration, power setting or publication rule was changed. No orders
or fabricated signals were created. Real-instance probes used GET/WebSocket or
read-only SQLite connections. Failure injection and write probes used isolated
temporary services/databases, not the running app.

## Verification ledger

| Check | Fresh result |
| --- | --- |
| Backend `pytest -q` | 522 passed in 420.01s; one existing Starlette/AnyIO deprecation warning |
| Frontend `npm.cmd test` | 101 passed, 17 files |
| Full browser suite | 192 passed across desktop/tablet/mobile Chromium in 14.6 minutes |
| TypeScript and Vite production build | Passed into `output/full-flow-audit-build`; served assets were not replaced |
| Ruff / pip check | Passed / no broken requirements |
| Live GET sweep | All 28 selected endpoints returned HTTP 200; success is not a claim all optional data is configured |
| Candle integrity | M1/M5/M15/M30/H1/H4/D1: each returned 300 bars, 299 completed + one forming; ordered, valid OHLC, no future completed closes |
| SQLite | 177.7 MB; read-only quick_check `ok`; zero foreign-key violations |
| Frozen replay | Five recent current-policy records returned MATCH, no differing fields; not an exhaustive replay of all historical versions |
| Signal integrity | All 10 published automatic records had positive, correctly ordered levels, all frozen checks passed, ELIGIBLE proof and publication before review expiry |
| Live stream | Two concurrent clients: 15 packets each, strictly increasing sequence, XAUUSD only, quote/bar/heartbeat events, no errors |
| Actual production UI | Six views at 375px and 1440px: reachable, no horizontal page overflow or visible alert elements at sampled points; clean console; desktop Monitoring/History screenshots visually inspected |
| Post-stress recovery sample | 63.5s, 20 GETs, four complete cycles, zero errors; all 11 bots aligned, replay MATCH, source LIVE |

The full browser suite uses intercepted API fixtures on Vite port 5173; it is not
an end-to-end test against real MT5. The actual UI/API probes used port 8765.
No Safari/Firefox, actual broker disconnection, OS sleep/resume, reboot launcher,
notification delivery or actual news-release surprise was exercised live.

## Confirmed bugs and operational gaps

### F1. High: live processing degrades under concurrent load

Evidence: the 340.2-second read-only audit recorded 49 successful requests, nine
complete aligned cycles and two 15-second TimeoutErrors. Successful-request p95
was 10,797 ms, maximum 14,047 ms. In the independent endpoint sweep,
`/api/research/validation` took 13,035.64 ms and intelligence took 9,382.14 ms.
The quote sweep itself was fast; this is not evidence of a total MT5 outage.

During this stress period the pipeline exposed RESEARCH_CYCLE_BACKPRESSURE,
worker-health ERROR and publication BLOCKED. Its cumulative worker-failure
counter subsequently read four. The system recovered without a restart; at the
20:51 PHT sample it was RUNNING with no current error and a 20:50 review.
Complete sampled cycles kept all 11 bot IDs aligned and replays matching.

The later recovery sample had nearest-rank p95 4,219 ms and maximum 8,766 ms,
with zero errors across 20 requests. At 20:59 PHT, HTTP health and market data
were LIVE; the worker was RUNNING with last_error=null. Recovery does not erase
the stress failures or establish long-duration reliability.

The load included full regression tests, browser tests and read probes running
on the same PC. This is a local stress observation, not a quiet-use SLA or proof
of a specific CPU/disk/MT5 root cause. Profiling is still needed. The audit helper
does not retain the failing request path, so the two timeout routes are unknown.

Relevant boundaries: `frontend/src/services/api.ts:14` (15-second read timeout),
`backend/app/services/pipeline.py:196` (cycle timeout/backpressure), and repeated
read-path initialization in `backend/app/storage/database.py:25` and
`backend/app/storage/intelligence.py:75` (profiling candidates, not proven causes).

Recommended: profile the hot paths, cache derived reads by immutable archive/
decision version, remove unnecessary read-time initialization and isolate costly
research work. Preserve freshness and publication expiry checks; do not hide the
problem by displaying old data as live or merely increasing every timeout.

### F2. High: owner authorization is inconsistent across mutations

With owner access configured, an isolated app accepted `PUT /api/settings`
without a token and wrote max_risk_percent=0.25 into its temporary database.
Unauthenticated POSTs to `/api/research/analyze`, `/api/backtests/run` and
`/api/backtests/validate` reached stub service handlers. Those handlers deliberately
returned HTTP 418 as a reachability marker; that is not a production error.
The token-protected pipeline controller correctly returned 403 in the same test.

Source: `backend/app/api/routes.py:493`, `:520`, `:526` and `:567` lack the owner
dependency used by other controls. The manual review handler persists a history
record; settings can change source selection/context, not just presentation.

Impact: another client able to reach this local service can alter configuration
or trigger costly/persisted work without its owner token. Localhost binding limits
exposure. A remote/cross-origin browser exploit was not demonstrated.

Recommended: define the mutation policy consistently, enforce owner access after
bootstrap, and update the frontend plus first-run source setup together. Simply
adding a token dependency without a usable bootstrap/token UI would break setup.

### F3. Medium: failed job creation leaves a ghost RUNNING job

Source: `backend/app/services/shadow_research.py:40-44` inserts the in-memory job
before recording it and submitting its worker. An exception before submission
does not roll that state back.

Isolated reproduction: make the first record_experiment call raise
sqlite3.OperationalError, restore it, and retry the same request. The retry
returned RUNNING / READING_ARCHIVE 0/0, while executor_exists=false and no database
had been created. Matching requests keep reusing the ghost job until restart.
The live database was not subjected to this failure injection.

Recommended: make persistence/submission failure explicit, clear or mark failed
the cached job, return a bounded error, and add regression coverage for storage
failure and executor rejection. Never acknowledge RUNNING without scheduled work.

### F4. Medium: shadow validation is still a synchronous long request

Archive replay has tracked jobs, but the other workbench action still runs the
entire validation inside its POST and uses a 60-second browser timeout.
See `backend/app/api/intelligence.py:68`,
`backend/app/services/shadow_research.py:92` and
`frontend/src/services/api.ts:97`.

The last stored run remains the earlier 20:12-20:13 PHT run, not a new run from
this read-only audit. Its wall time was already about 50 seconds. Larger samples
or contention can leave the browser reporting a timeout while server work
continues. That timeout scenario was not newly triggered for this POST here.

Recommended: use the same tracked-job/progress/recovery contract as archive
replay, with source scoping, bounded polling and cancellation semantics explained.

### F5. Low: freshness display can be confusing even when the guard is correct

The real UI briefly displayed STALE with an Observed age of 0.0s. Header age uses
retrieval time, while the eligibility guard also considers broker tick age.
See `frontend/src/App.tsx:637-650` and
`frontend/src/services/liveFreshness.ts:7-16`.

This did not demonstrate stale prices being permitted as live. Show broker-tick
age separately from retrieval age to explain why a newly retrieved old tick is
still withheld.

### F6. Low: diagnostic/documentation coverage has drifted

- `scripts/audit-realtime.py:92` POSTs a manual review and therefore writes to
  signal history; it is not interchangeable with the read-only intelligence
  audit. Its main routine was deliberately not used against the live instance.
- The read-only audit omits the failing path/time in its error record, which
  weakens timeout diagnosis.
- `docs/ROADMAP.md:12-16` still lists the scanner as deferred and older 78/7/15
  test counts. Current source/test evidence has moved on. Keep method and current
  state documents synchronized; do not treat historical reports as current state.

## Research and source gaps: not defects to bypass

1. There are 10 real automatic publications, not zero. The latest remains
   19 November 2026, 23:25 PHT. Current history has 36 total entries, including 26
   on-demand reviews. No new automatic signal was observed in this audit.
2. Price outcomes: three TP2 observations, five stop-first observations and two
   TP1-then-stop observations. The separate one-hour close labels are six
   favorable/four adverse. Neither summary is an account win rate or net profit.
   The ten publications reduce to only two overlapping evidence clusters.
3. The candidate-filter report still has two usable one-hour labels against a
   minimum of 150. NO_SHADOW_MODEL, zero prospective forecasts and no forward
   monitor report are expected at that stage, not proof of a stopped worker.
4. Eleven bot reports are coordinated deterministic observer roles, not eleven
   independently trained forecasters. The live core voting set contains structure,
   momentum and range-breakout rules. Shared inputs make votes correlated.
5. Current publication is correctly withheld for missing MTF/rule agreement,
   source-backed levels, completed-close trigger and top-down confirmation. A
   watch direction is not automatically a valid entry. Do not loosen gates just
   to force a publication.
6. FRED/structured BEA keys and exact synchronized DXY/US10Y context remain
   unconfigured. Licensed CME/GC flow remains explicitly unavailable by user
   choice. Broker tick activity is not genuine futures executions.
7. The stored news study has five releases and zero comparable official-actual/
   pre-release-consensus surprises. Current revisable references and schedules
   do not constitute a complete original-release/consensus wire.
8. Historical bar coverage is much larger than full-policy knowledge coverage.
   Current archive includes about 32,707 M5 / 30,053 M1 bars at the queried sample,
   but historical bid/ask, original calendar vintages and complete costs remain
   insufficient for full profitability validation. Counts can grow normally.
9. Keep-awake was OFF in the live check. This audit did not change it. PC sleep,
   network failure, native MT5 hangs and long unattended operation remain
   operational risks; a short live sample does not prove 24/7 coverage.
10. The final coverage response was CURRENT_WITH_GAPS: 2,205 archived M5 opens
    lacked matching historical decisions, starting 22 October. Its identity
    scope was SYMBOL_ONLY_LEGACY_RUNS. This is a historical decision-coverage
    gap, not proof that those price candles are missing. Historical backfill
    must remain separate from new live publications and cannot invent original
    quote/calendar knowledge.

## Recommended repair order

1. Fix failed-job creation rollback and cover failure injection permanently.
2. Close the authorization inconsistency with a coherent bootstrap/frontend flow.
3. Profile the slow paths and isolate workload so normal monitoring has headroom.
4. Convert synchronous shadow validation into tracked jobs.
5. Improve freshness/error telemetry and align audit tools/documentation.
6. Continue prospective collection and verify free-source configuration. Keep
   unknown costs, unavailable feeds and unvalidated confidence explicit.

## Artifacts and verification limits

- `output/full-flow-audit-baseline-2026-11-20.json`
- `output/full-flow-audit-live-2026-11-20.json` (stress run: two timeouts; exit 1)
- `output/full-flow-audit-recovery-2026-11-20.json` (20 GETs, zero errors)
- `output/full-flow-audit-build/` (isolated production build)
- `output/playwright/full-flow-audit-monitoring.png`
- `output/playwright/full-flow-audit-history.png`

All automated suites listed above finished successfully. The independent live
stress audit did not pass. Runtime account switching, provider outage, sleep/
resume, reboot startup, notification delivery and long unattended operation were
not exercised against the live instance. Existing automated tests cover selected
simulations, not every real failure mode. No fixes have been implemented during
this audit; the findings above remain unresolved.
