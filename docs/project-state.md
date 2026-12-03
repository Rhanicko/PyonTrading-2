# Current state — 4 December 2026 PHT, publication verification

Prepared the accumulated signal-only application, tests, diagnostics and dark
workflow monitor for publication to `Rhanicko/PyonTrading-2` on `main`. The
publication branch starts from the existing remote main merge, not an older
local main checkout. Local databases/backups, `.env`, output, logs, dependencies
and a stray temporary frontend artifact are excluded. Nested database backup
patterns were added to `.gitignore`; no local records were deleted.

Fresh checks: 146 frontend unit tests, 20 Chromium monitor tests, TypeScript/Vite
build and staged whitespace check passed. Gitleaks 8.30.1 (official download,
SHA256 checked) found no secrets in the staged changes after one reviewed false
positive: `BLS_PUBLISHED_CPI_V1` is a SQLite cache identifier, not a credential;
its inline allow annotation is limited to that constant.

The full backend baseline was **786 passed / 1 failed**, with 73 warnings.
`test_slow_calibration_cannot_hold_live_reviews_or_queue_duplicate_training`
hit its three-second startup wait before cold archive/schema work reached
calibration. It passed alone. The test now allows 15 seconds for that startup
handshake while retaining the separate two-second nonblocking assertion.
All 43 pipeline tests then passed. A process-local deliberately blocking
calibration control correctly failed the retained two-second assertion; no
blocking implementation was written to source or staged. The entire backend
suite was not repeated after this test-only timing adjustment. Next independent
verification: repeat the full backend suite from `backend/`.

No runtime signal rules or broker-order functionality were changed for this
publication. Live MT5/provider health and trading accuracy were not revalidated
by these publication checks. Earlier runtime/source observations below are dated
checkpoints, not current 4 December source-health claims.

## Previous checkpoint — 29 November 2026 PHT, independent workflow monitor

Latest refinement: darker near-black monitor with the supplied blue/purple/red
palette. Streamed updates now retain SVG nodes, counter cards, inspector fields
and immutable activity rows instead of rebuilding them. Real operation pulses
and parent-child traffic expire; duplicate snapshots do not restart pulses.
Telemetry age, silent-stream detection (10 seconds), recovery and a bootstrap
response race are covered. Current checks: 20 Chromium monitoring tests,
146 frontend unit tests, 11 focused backend monitoring tests and Vite build
passed. The first backend invocation used the wrong working directory and
failed imports; rerunning from `backend/` passed, with two dependency warnings.
Live 1366x650 and 1920x980 browser checks had no document overflow or page
errors, and the default inspector needed no internal scrolling. Screenshots:
`output/playwright/workflow-dark-live-{1366,1920}.png`. Main source still reports
`SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING`. No Python runtime, source,
signal rules or database code changed in this visual refinement. Full backend
and workstation E2E suites were not rerun for this latest frontend-only patch.

Earlier compact UI refinement: the monitor uses a viewport-height shell, a default
Workflow tab, compact metrics and inspector, and separate full-height detail
tabs. Expanded logs/details scroll within panels rather than the document.
Thirteen monitoring browser tests passed, including no document overflow at
1024x640, 1280x620, 1366x650, 1440x900 and 1920x1080 with long fixture logs.
Live 1366x650 verification measured document height exactly 650, no inspector
scroll in its default state and no browser page errors. This was a standalone
monitor frontend change; no source, signal, backend or database logic changed.

The supported launcher now starts/reuses the separate Python workflow monitor
on `127.0.0.1:8766` and opens it in the default browser. The main workstation
remains on 8765. `WORKFLOW_MONITOR.md` documents operation and limits;
`WORKFLOW_MONITOR_AUDIT_2026-11-29.md` records evidence and residual gaps.
The monitor reads bounded HTTP/worker/transaction/WebSocket-send spans and a
read-only runtime endpoint. Its own SQLite history is separate; the main schema
remains 18. No orders, signal-rule changes or synthetic live signals were added.

Verified: full backend suite 787 passed; frontend unit suite 146 passed and
production build passed; eight monitoring browser tests passed at six widths.
The live dashboard's allowlisted isolated runner passed 41 repeated backend
checks. Actual browser request tracing, dragging, restart/reuse and foreign
Origin rejection were checked. Full JUnit output had two dependency deprecations
and 71 record_property format warnings. Prior workstation E2E coverage was not
rerun. Main signal-history count remained 36.

Live readiness and monitor collection work, but market pricing is still blocked
by `BROKER_CLOCK_CALIBRATION_PENDING`; the final read-only health run was
3 passed / 1 failed source / 7 skipped. Old v12 analyst alignment is historical,
not current live analysis. UI render acknowledgments, provider internals,
extended reliability and profitable-signal validation remain unverified.

## Previous checkpoint — 28 November 2026 PHT, reliability and security audit

The workstation is signal-only. The 28 November audit, historical results and limitations are in `FULL_SYSTEM_AUDIT_2026-11-28.md`; source-backed architecture notes are in `codebase/`. A 30,000-bar standalone M5 diagnostic was deterministic across two repeats, but is not full-policy live replay, a new untouched holdout, or net P&L. A separate 34,034-bar chronological calibration found no strategy with positive spread-only expectancy in both validation and held-out partitions; it also lacks complete costs and a fresh holdout. Ten recorded full-policy decisions matched replay. Do not infer profitability from those checks.

The source now rejects non-loopback or mismatched browser WebSocket origins, extracts only proof subdocuments for validation summaries, and keeps the review control visible at desktop heights while preserving timeframe context in the detailed review. Frozen legacy evidence was not rewritten. FastAPI 0.140.0, Starlette 1.3.1 and pytest 9.0.3 are installed in the local virtual environment; `pip check` and the active-environment dependency audit reported no known vulnerabilities on 28 November. A foreign-origin live WebSocket received HTTP 403, while a same-origin client received a heartbeat. The database backup immediately before the upgrade passed SQLite `quick_check`.

The clean final browser run passed 198 tests, the frontend unit suite passed 146 tests and its production build passed. The earlier original-stack backend run passed 773 tests. An upgraded-stack run under concurrent browser load had one three-second calibration-test timeout; that test passed in isolation and its non-SLA wait bound was increased while retaining its result checks. The final installed-stack backend run passed all 774 tests with two dependency deprecation warnings.

At the last live check, MT5 was connected to MetaQuotes-Demo but advancing ticks were unavailable and broker-clock calibration was pending. The service kept market data blocked and showed recorded history, not live prices. Unscoped legacy observations, unavailable commission/slippage/fills, incomplete session/regime validation, optional source limitations and unproven signal profitability remain. Do not loosen safety gates or create synthetic history to clear these states.

## Previous checkpoint — 27 November 2026 PHT, analysis reliability corrections

Six analysis-flow findings were addressed in source. Legacy symbol-only,
potentially overlapping and mixed-version candidate labels retain descriptive
counts but no longer claim a held-out result or accuracy. A genuinely scoped,
purged, cost-adjusted validation still needs suitable evidence; this is not an
accuracy or profit claim.

Worker review records, scoped decisions, automatic signal insertion, strategy
journal and job completion now use one SQLite unit of work. Publication still
rechecks source, controls and freshness under the write lock. Interrupted legacy
jobs with already-persisted runs are retained for audit, not recomputed with a
new quote. If a failure-status write temporarily fails, the serialized worker
retries that status write on its next cycle. SQLite migration 18 appends safe
failed-job reason codes and timestamps; it does not include raw exception text.

Worker diagnostics are separated from foreground review timings. The analyst
API distinguishes unavailable genuine order flow from the live tick proxy, and
top-down reasons distinguish missing direction from opposing directions.
Reporting corrections use policy v12; v11 replay remains supported. The active
backend must be restarted to load these changes and apply migration 18. Do not
backfill old decisions with current source state.

Verification: 764 backend tests passed with one dependency deprecation warning;
145 frontend tests, the production build and focused Ruff checks passed.
Browser status rendering used fixture data at 375, 768, 1024 and 1440 pixels
without page-wide overflow or console errors. An archived v11 case reproduced
exactly. Current live MT5 behavior after restart remains unverified.

## Previous checkpoint — duration research groundwork

Signal History can load source-scoped 15-minute, one-hour, four-hour and
24-hour completed-candle follow-ups on demand. It keeps the scheduled review,
observed threshold touches and setup invalidation separate. Invalidation is
not yet tracked; candle touches are not fills or P&L. New publications freeze
the available decision-time context; older signals are not backfilled with
information that may not have been known when they were published. Restart the
workstation backend to load the new endpoint.

The existing protected policy audit includes exploratory competing-target and
stop incidence and, when enough non-overlapping complete cases exist, a
chronological descriptive holdout. It excludes partial publication bars,
ambiguous or incomplete evidence and may therefore have selection bias. It
does not establish profitability or a live holding-time prediction. Execution
costs and fills are not known; this diagnostic is not a cost-adjusted execution
backtest. Setup invalidation tracking, prospective duration-forecast storage,
forward calibration, an untouched evaluation and a promotion gate for an
actual duration model remain unfinished.

A read-only local diagnostic on 27 November found 37 in-scope frozen
decisions and 36,262 M1 bars, but zero eligible policy cases for this audit.
Those figures are a snapshot, not proof of current market availability. The
current running backend predates the new endpoint; a real browser request
returned 404 before restart, while a browser fixture exercised the new display.
Verification: 752 backend tests passed with one dependency deprecation
warning; 142 frontend tests, the production frontend build and focused Ruff
checks passed. The fixture-based History view had no page-wide overflow at
390 pixels. A prior combined focused pytest invocation had fixture-collection
errors; the affected tests passed in their focused run and the full suite.

## Previous checkpoint — signal lifetime observation

The History journal now shows a bounded elapsed-time interval for the first
recorded TP1 or SL threshold after publication when existing one-hour broker
candle evidence is complete and ordered. Bounds describe the source candle,
not an exact tick, a fill, P&L, trade duration, or a forecast. Partial publication
bars are excluded and disclosed in Details. Gaps, ambiguous order, inconsistent
timestamps and incompatible state do not produce an interval. The desk separates
the next review from the expected duration, which remains not established.
This is a frontend interpretation of existing same-broker, same-symbol history;
there is no new database write, model, automatic order, or publication change.

Verified 140 frontend unit tests and the TypeScript/Vite build. Playwright CLI
showed existing XAUUSD history records with bounded threshold intervals and
review status, plus the separate unavailable-duration text on Market desk;
390px, 768px, 1024px and 1440px History page widths had no page-wide horizontal
overflow and console errors were zero. More work is required for an actual duration estimate:
separately recorded comparable setup cohorts, 15m/1h/4h and longer follow-up,
gap/censoring and overlapping-event treatment, chronology and cost checks,
forward calibration, and a stable availability gate. No accuracy or profit
claim follows from the displayed observations.

## Previous checkpoint — multiple timeframe context

The market desk now compares minute (M1/M5/M15), hour (M15/H1/H4), and day
(H1/H4/D1) completed-candle structure from the same existing coordinator review.
These are frontend context views, not independent strategy engines, signals,
holding-period predictions, validated confidence, or additional publications.
Missing, duplicate, stale, future, prior-session, incomplete, or timezone-less
evidence is shown unavailable. The source review and quote must also be current.
No backend policy, persistence, trading gate or research replay was changed.

Research references checked 27 November 2026: [CME timeframe examples](https://www.cmegroup.com/education/courses/using-the-trading-simulator/trading-sim-in-30-seconds-chart-time-frames)
describe combining 5-minute, hourly, and daily charts; [multi-signal backtest
research](https://papers.ssrn.com/sol3/Delivery.cfm/nber_w21329.pdf?abstractid=2629935&mirid=1&type=2)
warns about selecting combinations after testing; [FINRA's frequent intraday
trading guide](https://syndication.finra.org/content/frequent-intraday-trading-understanding-basics)
discusses how frequent-trading costs can reduce returns. These sources do not
validate these XAUUSD profile mappings or establish a profitable strategy.

Frontend verification after the final logic edit: 135 unit tests and the
TypeScript/Vite production build passed. Browser checks at widths 390, 768,
1024, and 1440 found no page-wide horizontal overflow; no console errors were
reported. After the final build and reload, the panel transitioned from awaiting
current review to displaying live shared-review context. The width sweep preceded
the final timezone-validation logic edit. Separate
horizon-specific evidence capture, chronological cost-adjusted replay, independent
forward outcomes, entry/stop/target methods, and publication/notification/history
contracts remain to be designed and validated before calling them new signals.

## Previous checkpoint — Cleveland nowcast pilot

P0–P6 available-source integrations are connected; P7 now includes the Cleveland
Fed current-period inflation-nowcast pilot for source coverage and archived
research evidence; no analyst currently calculates a view from its values.
Philadelphia SPF remains unconnected. P8 EIA weekly reference, P9
source-consumer ledger and cache-only recovery diagnostics are wired. P8 GDELT
is unavailable from this machine; keyed FRED/BEA GDP are `NOT_CONFIGURED`. P10
has not demonstrated predictive improvement. Research remains signal-only with
v11/core gates intact; the nowcast does not vote, change eligibility, or set
signal levels.

Latest checks: 740 backend tests passed after the review fixes in 352.81 seconds,
with one existing Starlette/AnyIO deprecation warning; focused Ruff passed.
Frontend has 129 passing unit
tests and the TypeScript/Vite production build passed. The Cleveland live source
contract returned READY with 12 current observations using a temporary database;
this verifies retrieval/parsing, not forecast accuracy. The frontend browser
matrix was not fully rerun after its earlier test-only assertion updates (the
nine affected cases passed separately). Database schema remains 17, SQLite
`quick_check` is `ok`, foreign-key violations 0, and the 10 historical automatic
research records remain unchanged (latest 19 Nov). Prior source doctor reported
17/19 ready; EIA was READY with 49 cached observations, FRED and BEA GDP were
not configured.

The previously running app process was not restarted for the new adapter; its
source panel will reflect the Cleveland integration after the next normal app
restart/reload. Prior runtime checks remain 6/6 cycles over 62 seconds and 14/14
cycles over 180 seconds with 11 analysts aligned and replay `MATCH`. GDELT timed
out; no 24/72-hour soak or profitability result is claimed. Continue from
SOURCE_EXPANSION_IMPLEMENTATION_2026-11-22.md and the staged implementation plan.

Review after the earlier 736-test baseline found and fixed three nowcast integration
defects: previous-period caches could be marked READY across New York month or
quarter boundaries; transient errors waited the full 18-hour success TTL; and
the consumer ledger named analysts that do not use these values. Period rollover
now marks retained data DELAYED, ordinary failures retry after five minutes, and
the ledger names source coverage. Focused post-fix tests: 36 passed, including
provider rate-limit cooldown; focused Ruff passed.

## Previous checkpoint — first free-API implementation slice

Connected both official Fed RSS metadata feeds, with strict document contracts,
append-only SQLite migration 15, bounded separate document scheduling, persistent
rate-limit recovery and independent cached API/UI states. Added an expandable
Fed section in News intelligence without growing the dashboard. Fixed slow-source
starvation, parser-upgrade cooldown bypass and a blank no-event selector. Numeric
actuals, document notices and signal authority remain separate. Existing user
changes and old frozen policy semantics were preserved.

Fresh verification: 615 backend tests (one existing dependency warning), 113
frontend tests, TypeScript/Vite build, focused Ruff/whitespace, 246/246 frozen
replays MATCH, ten runtime GET checks, 11 same-decision analysts and Chrome
375/768/1024/1440px layout/failure/recovery checks. Both actual feeds READY with
15 notices each; SQLite quick_check ok and foreign-key violations zero. A
consistent private pre-migration backup is in ignored `output/backups/`.

Broker quotes are still SOURCE_ERROR/BROKER_CLOCK_CALIBRATION_PENDING, so this is
not live-price recovery or evidence of higher accuracy/profitability. Automatic
XAUUSD journal count remains ten. No fake signals, orders, credential/MT5/power
changes, model promotion or Git publication. Full linked-article comparison,
deduplicated attention, forecast-contract expansion and P3+ remain pending.
Next: finish the rest of P2 safely, then P3 SOFR/EFFR matched-date funding context.
See `FREE_API_FED_IMPLEMENTATION_2026-11-22.md` and the updated staged plan.

## Previous checkpoint — reliability and source validation

Reproduced and fixed ghost archive jobs after creation/submission failure,
unprotected settings/review/backtest mutations, unbounded/wrong-job browser
polling, invalid official-news timestamp exceptions, a cold concurrent History
HTTP 500 from lazy Pydantic schema rebuild, and hidden manual-review save errors.
Added free Fed H.10 broad USD plus strictly matched-date Treasury real-yield
reference context on Validation. It is lagged/advisory, not DXY, a live vote or
win probability. Fixed the actual Fed HTTP 406 Accept contract and preserved
429/503 cooldown across parser-version recovery. All old policy inputs remain
immutable; live v11 rules, gates and evidence requirements are unchanged.

Verified 589 backend tests (one existing dependency warning), 109 frontend tests,
typecheck/build, Ruff/pip/whitespace, 28 real GET checks, ordered WebSocket packets,
11 same-decision analysts and all 246 frozen replays MATCH. SQLite quick_check
is ok, foreign-key violations zero, automatic XAUUSD journal count still ten.
Six-page/four-width browser sweep passed; actual lagged-reference content and
intercept-only owner/save error paths also verified without live writes.

Real Fed/Treasury downloads succeeded, but their latest shared date is November
13 (nine days old); no intraday signal confirmation follows from that. Broker
quotes remain SOURCE_ERROR/BROKER_CLOCK_CALIBRATION_PENDING, levels null. Legacy
training still has only two usable one-hour labels; no new v11 prospective
decision evidence. No demonstrated accuracy/profit improvement. Synchronous
shadow-run timeout, longer contention/soak and reopening validation remain.
No fake signals, orders, account/MT5/power changes, access configuration,
commit/push/deployment. Full evidence and reproductions:
docs/ANALYSIS_RELIABILITY_UPGRADE_2026-11-22.md.

## Implementation queue

The free-data implementation queue is recorded in
docs/FREE_API_IMPLEMENTATION_PLAN_2026-11-22.md. See the current checkpoint above
and SOURCE_EXPANSION_IMPLEMENTATION_2026-11-22.md for completed slices and exact
remaining work. Statistical promotion is separate from software verification.
Preserve user edits, old frozen decisions, signal-only operation and all required
publication gates. Do not treat older checkpoints below as current queue status.

## Previous checkpoint — 2026-11-22 PHT, blueprint implementation

Read and visually reviewed all four pages of the Intelligent Signal Analyst Bot
Blueprint. Implemented bounded separate tick-activity history (864 completed M5
bars; one 865-bar captured request), live policy v11 and standalone VWAP v2,
without enlarging the original price/VWAP/indicator windows. Old v8/v9/v10
semantics remain replayable. Added a one-hour pre-split buffer plus label-end
purging to shadow candidate train/calibrate/test, and training-reference PSI
diagnostics with an explicitly unvalidated advisory threshold. No live drift
veto, calibrated confidence, core-rule relaxation, orders, position sizing,
schema migration or automatic model promotion. The volatility split is unchanged.

Actual read-only results: all 246 frozen decisions MATCH (55 v8 / 77 v9 / 114
v10); latest archived activity ratio 1.3241082410824108 versus legacy null, same
price VWAP. Two 6,000-bar passes matched hashes, with 2,059 price-only trials
each. VWAP v2 now has 354 completed trials, but recorded-spread-adjusted aggregate
movement is -2,870 points (not net P&L). Legacy candidate diagnostics still have
only two usable one-hour labels. No evidence of higher live signal accuracy.
SQLite quick_check passed and the automatic XAUUSD journal still has 10 records.

Frontend 103 tests/build/typecheck passed; new safeguard details verified at
375/768/1024/1440px with no horizontal page overflow or page/console errors,
using a browser-only GET fixture of the actual read-only legacy diagnostic.
Fixture removed afterward. One verified local backend restart loaded policy v11;
actual browser/GET confirm HTTP ready and 11 analyst reports. Broker quotes remain
SOURCE_ERROR/BROKER_CLOCK_CALIBRATION_PENDING with null bid/ask/reference levels.
The new policy has no manufactured forward evidence; old policy-scoped models
and reports are not silently reused as v11 training data. Final checks: 555 backend
tests passed (72 warnings: one dependency deprecation and 71 JUnit property/export
compatibility warnings), Ruff/pip/whitespace passed. JUnit evidence is under
output/blueprint-backend-tests-2026-11-22.xml; detailed caveats in the blueprint
report. No higher-confidence or profitability claim is justified by these tests.

Full blueprint disposition, limits, reproducible commands and evidence:
docs/BLUEPRINT_IMPLEMENTATION_2026-11-22.md. Heavier ML, authentic trade/depth bars,
paid order flow, a live PSI circuit breaker, 72h reliability and 150ms latency
remain deferred/unverified; the entire eight-week blueprint is not implemented.
Previously documented authorization/job/concurrency gaps remain outside this
patch. No Git publication or MT5/account/power-setting changes.

## Previous checkpoint — 21 November 2026

Extended read-only signal study completed: fixed 15/30/45/60-minute horizons,
session/direction/month splits, all 246 frozen decisions MATCH, and all 10
published signals checked at 15m/1h/4h using complete eligible M1 coverage.
Raw one-hour outcomes: 3 TP2 / 5 SL-first / 2 TP1-then-SL; all review windows
expired separately. Ten records are overlapping, not ten independent trials.
All 24 nonempty strategy/horizon cases failed joint validation/held-out positivity
under double spread + 10 points. A promising 30m overlap-session baseline turned
negative with one-bar delay; nominal block intervals also crossed zero.

New confirmed gap: the historical VWAP rule gets only 80 bars, and the live
professional analysis gets 144, but the activity baseline needs at least 289
and two earlier same-time-of-day values. All 246 frozen volume-momentum reports
had null activity baselines. Actual 864-bar input produced a measurable ratio.
This reporting-only turn did NOT change the strategy; next repair needs a bounded
separate activity history, a policy version and forward/replay verification.
62 focused tests passed (51 + 11); SQLite quick_check and analysis-script Ruff
passed. No app/source/history/model changes or restart/Git publication. Report:
docs/EXTENDED_SIGNAL_BACKTEST_2026-11-21.md. Full local generated artifacts and
analysis procedures are under output/extended-signal-study-* and
output/overlap-uncertainty-study-*. The M5 archive still ends 20 November; this
study expands scenarios, not the available calendar history.

Repeated backtesting/risk diagnostics patch loaded locally. Fixed missing-point
gross zeros, invalid spread credits, non-finite archive values and mixed-timezone
sorting crashes. New review-only stress diagnostics expose adverse/favorable
excursions, per-strategy non-overlap, split-boundary exclusions, wider-spread/delay
scenarios, point-path drawdown and loss streaks. Validation has a collapsed Risk
stress analysis panel; label-count text no longer implies a profitability gate.
No live votes, policy thresholds, model promotion, orders or schema changes.

Three read-only passes of 32,714 same-broker M5 bars yielded identical hashes and
9,187 price-only trials each. A final post-hardening pass matched both fingerprints
again (61.859s). All 10 sampled frozen policy replays MATCH. Six
active strategy rows failed joint validation/held-out positivity under double
spread + 10 points. Current-policy full M1 audit: 114 reviews / 7 eligible /
2 labelled one-hour exposure clusters (one SL, one TP2), zero prospective labels;
confidence remains NOT_ESTABLISHED. This is not evidence of higher live accuracy.
Normal UI backtest completed/persisted 6,000 bars / 1,705 price-only trials; null
point kept costs unavailable without erasing measurable price excursions.

Final checks: 544 backend / 102 frontend / 9 affected desktop-tablet-mobile cases
passed; build/typecheck, Ruff, pip, whitespace and SQLite quick_check passed.
Actual risk-panel fit checked at 375/768/1024/1440px with no horizontal page
overflow; strategy/period selectors updated data. Screenshots under
output/playwright/risk-panel-*.png. Fresh loaded browser console had no errors;
served main asset index-CzNl1NIb.js (315.39 kB). Backend was restarted only after
verifying the exact local project server process; MT5/account settings untouched.
HTTP is ready, but quote remains SOURCE_ERROR/BROKER_CLOCK_CALIBRATION_PENDING
with null bid/ask while market is closed. Reopening/reliability, complete costs,
profitability and earlier auth/job/concurrency gaps remain unverified/unresolved.
Report: docs/RISK_BACKTEST_REVIEW_2026-11-21.md; repeatable read-only command in
docs/BACKTEST_METHOD.md and scripts/risk-backtest-audit.py. No Git publication.

Source/chart recovery patch loaded locally. A cold start during a frozen/closed
feed now displays exact-broker normalized archive candles with STALE/recorded
labels, without restoring quotes or bypassing signal gates. M30 can derive only
complete contiguous M5 buckets with a distinct aggregate source. The first
verified stream recovery triggers a complete native refresh, rather than waiting
for a bar close. Added on-chart help/retry, Check-Market-Source.bat, read-only
source-doctor.py and an independent troubleshooting guide. Verified 529 backend /
102 frontend tests, 12 affected Chromium desktop/tablet/mobile cases, build,
Ruff/pip/diff/SQLite checks and actual 375/768/1024/1440px fit. Actual seven-frame
archive recovery checked; quote/levels still withheld while calibration pending.
One verified local-backend restart; MT5/account/settings/evidence left intact.
Real market reopening and long unattended reliability remain unverified. Prior
authorization/job/performance audit findings are not fixed by this scoped patch.
Report: `docs/SOURCE_RECOVERY_FIX_2026-11-21.md`; self-help:
`docs/SOURCE_TROUBLESHOOTING.md`. No Git publication.

20 November full-flow audit completed without application fixes or live mutation requests.
Fresh verification: 522 backend / 101 frontend / 192 desktop-tablet-mobile browser
tests passed; build, Ruff, pip and read-only SQLite integrity checks passed.
Live API/candle/stream/replay/source-scope checks passed in sampled responses.
However, the 340.2s concurrent-load audit recorded two request timeouts and
temporary RESEARCH_CYCLE_BACKPRESSURE/publication blocking. Later 63.5s sample:
20 GETs, zero errors, 11 aligned bots, MATCH replay; final worker RUNNING/no error.
Isolated tests also reproduced missing owner authorization on four mutation
routes and a ghost RUNNING archive job after persistence failure. Synchronous
shadow-validation timeout risk, freshness-age presentation and diagnostic/docs
drift remain. No production fixes, fake signals, settings changes or Git push.
Ten automatic signals remain too little independent evidence (two exposure
clusters); candidate filter still has only two usable 1h labels. Full findings,
source pointers, limitations and repair order:
`docs/FULL_FLOW_AUDIT_2026-11-20.md`.

History UI polish loaded locally: compact desktop journal rows, responsive stacked
cards, visible publication time/direction/entry/SL/TPs/outcome, one collapsed
Details section per signal, and a single explanatory guide. Review expiry stays
separate from price outcome; original evidence, source and follow-up remain
available. Older-page responses now reject a mismatched broker/symbol and permit
retry without dropping the current page. No backend/outcome-rule/history writes.
Verified 101 frontend unit tests, 12 targeted desktop/tablet/mobile browser cases,
build/typecheck and whitespace. Actual collapsed/expanded fit at
375/768/1024/1440px; zero console errors/warnings. At 1280px, default journal text
fell from 8,014 to 1,766 characters for the same 10 signals; first record height
623.8 to 123.5px. Price/timestamp/summary/proof hash unchanged for 36 returned
records. Screenshots: output/playwright/history-1440.png, history-375.png and
history-evidence-1440.png. No backend restart or Git publication.

Research phase 2 loaded locally: historical coordinator coverage and scoped
background replay jobs, append-only pre-release consensus ledger (migration 14),
free Census construction bulk references, optional keyed BEA GDP, exact-symbol
completed-M1 context, actual-time prospective scoring/deterioration monitoring,
private owner-token provisioning and contained lazy frontend modules. Fixed the
research cost scenario's double-spread risk with a versioned bid-reference target;
legacy target/recording metadata cannot count as new forward evidence. No gates
weakened, model promoted, paid feed bought or broker orders added. CME/GC remains
unavailable per explicit user choice.

Verified 522 backend / 101 frontend tests, build/typecheck/Ruff/pip/whitespace,
six final polling/module-recovery browser cases after 15 earlier split-module
cases, and actual 375/768/1024/1440px Validation fit. Main JS 308.62 kB versus
512.81 kB. Owner-only token exists outside Git; token never printed. Live protected
replay returned a job and completed; protected shadow run sampled 101 decisions.
Broad replay: 250 reviews / 42 price-only candidates, 84 frozen replays MATCH;
missing historical quotes/calendar prevent complete-policy reconstruction.
Inspected price-only held-out movement -3.91, not net profitability. Candidate
filter still only two usable 1h labels (150 minimum), no trained candidate model
or prospective probabilities. Range-only held-out MAE 5.891 vs baseline 7.239
does not validate direction. Five news releases / zero comparable surprises.

Read-only live soak: 617.5s / 175 requests / zero errors, 11 aligned bots and
matching replays. Under regression/replay load p95 6.27s, max 10.95s; browser lab
read timed out once and recovered on refresh. Final 66.8s check: 25 requests /
zero errors, p95 2.66s, max 3.55s, LIVE. Not 24/7 reliability certification.
Census READY; FRED/BEA GDP lack keys, DXY/US10Y symbols remain unconfigured,
genuine futures flow unavailable. Shadow-training action is still synchronous
(live run 49.66s vs browser 60s); larger history needs further job conversion.
No account, power-plan, rule settings or Git publication changed. Report:
`docs/RESEARCH_PHASE2_IMPLEMENTATION_2026-11-20.md`.

## Earlier checkpoints (superseded where noted above)

Research upgrade loaded locally: operator-protected shadow workbench for full
frozen-policy 15/60/240m outcomes, spread/delay diagnostics, vote omissions, a
predefined regime challenger, chronological calibrated candidate filtering,
multiscale range forecasts, news studies and prospective-only forecast scoring.
Append-only model/forecast/attempt records preserve broker/policy scope; no live
publication voter or automatic promotion added. DOL claims and BEA notice readers
are live; optional FRED/ALFRED needs a server key. Census and BEA structured
actuals/consensus remain unconnected. Live token is unset, so persisted runs stay
disabled; isolated DB-copy diagnostic found only two usable 1h labels (150 needed),
no candidate model/live probability. Historical range result is exploratory, not
profitability evidence. Verified 496 backend / 96 frontend tests, nine targeted
browser cases, actual 375/768/1024/1440px fit, clean console, build/Ruff/pip/diff,
and short read-only smoke (11 aligned bots, replay MATCH, zero errors). Fixed
Validation's raw-VWAP mobile overflow with a red/green regression. Backend healthy
with LIVE market data at final check; main bundle advisory remains. No accounts,
operator settings, signal history, orders or Git publication changed. See
`docs/RESEARCH_UPGRADE_IMPLEMENTATION_2026-11-20.md` for evidence and remaining
source/data limits, including the earlier isolated temporary-copy cleanup residue.

Feed/UI stability patch: signed subsecond future tick ages now mature against the
current clock; a still-fresh same-source observation bridges only that wait.
Hard failure/source changes clear the buffer; five-second price freshness remains.
Desk errors keep the fitted grid; chart notices overlay rather than resize it.
Resumed LIVE packets trigger bounded failed-snapshot recovery. Verified 469 backend
and 93 frontend tests, 27 targeted browser cases, typecheck/build/Ruff/diff. Final
hard-failure buffer regression included in the frontend suite. Live 20s observation
changed from 4 LIVE/STALE transitions / 39px chart movement before to 0 transitions /
0 movement after, with 8 distinct bids and 9 timestamps. Short observations, not an
uptime guarantee. Responsive 375–1920px checks passed; main bundle advisory remains.
No backend/MT5 restart, account/settings change or Git publication.
Report: `docs/FEED_STABILITY_FIX_2026-11-20.md`.

News confirmation v2 loaded locally: completed-M1 early observations, first-window
M5 persistence/reversal metrics, source-labelled surprise deltas, official/public
MBOS value conflicts and official-only actual fallback without double-counting.
Source freshness/broker-scope failures withhold calculations in panel and dialog.
Recent events remain selectable and selected through release. UoM sentiment now
has scenarios; issuer links are manual verification, not fabricated current feeds.
Verified 469 backend / 86 frontend tests, 18 targeted Chromium browser cases across
desktop/tablet/mobile, typecheck/build/Ruff/diff. Vite reports a 502.13 kB main-chunk
advisory; code splitting remains separate. Live API v2 was LIVE / MetaQuotes-Demo
around 11:39 PHT, with real past-event M1/M5 observations. Calendar export has no
actual fields; official coverage, low-latency actuals/consensus, synchronized USD/
real-yield response and calibrated prediction skill remain incomplete. No signal
authority, broker orders, history rewrite or Git publication added.
Report: `docs/NEWS_CONFIRMATION_UPGRADE_2026-11-20.md`.
Final actual-browser pass: 375/768/1024/1440px, no horizontal/calendar outer
overflow, zero console errors/warnings. Intermittent quote STALE remained visibly
guarded; recorded news-window observations are not current-price signals.

Sources/rules remediation loaded locally: required terminal/quote/candles/calendar
checks separated from supporting tick proxies and optional depth/context/futures
limitations. Explicit quote status, isolated provider/archive failures, partial
context diagnostics and broker-scope recheck preserve source truth. Settings UI
refreshes every 30s while visible, keeps local feedback/drafts, serializes bounded
rule writes, explains missing operator setup and avoids expanding layout gaps.
Fast settings/rules/history responses no longer wait for unrelated validation.
Verified 442 backend / 79 frontend units, build/typecheck/Ruff/diff, 36 targeted
browser cases plus 9 final layout reruns across desktop/tablet/mobile. Actual
production checks at 375/768/1024/1440px had no horizontal overflow. Around 07:30
PHT sources were LIVE / 4 required checks available; worker RUNNING, no error,
zero failures; 11 real reports shared a decision ID. Three default rules enabled,
editing locked because PYON_OPERATOR_TOKEN is unset; optional symbols unchanged.
No live controls/accounts changed, orders or Git publication. Optional depth and
licensed futures flow still unavailable; profitability/confidence unvalidated.
Report: `docs/SOURCES_RULES_REVIEW_2026-11-20.md`.

Prior signal-only cleanup remains: six full-width views, Monitoring replaces
Automation (legacy URL supported), HFM account/financial routes and UI removed,
read-only MT5 retained, unknown APIs JSON404, bounded archive catch-up and overdue
review detection. Its recovery/history evidence is recorded in
`docs/SIGNAL_ONLY_WORKSPACE_REMEDIATION_2026-11-20.md`.

Approved bot audit implemented: v10 resilient input boundary, optional per-source
isolation/cache repair, finite contract guards, deterministic SQLite closure,
failure-specific UI, contribution/timing ledger, signed context values, full-policy
M1 shadow/cost-stress reporting, prospective-window protection, confidence/cohort
adequacy and a verified Philadelphia Fed MBOS reference adapter/news panel.
Final backend 429 / frontend units 75 passed; build/Ruff/whitespace passed. Browser
147 unique cases passed across three screen projects, including targeted reruns
after fixture wording updates and one load-timeout rerun. Additional live-browser
form/ledger/news and four-width checks passed. Live quotes advanced, 11 IDs aligned,
two WS clients ordered; all six automatic v9 replays MATCH and 32 original history
hashes unchanged. Local app restarted on verified port 8765; no account/control,
Git publication or broker-order changes. Six watches yield only two non-overlapping
historical clusters; probability/profitability remain unvalidated. New-policy
prospective evidence still needs collecting; no period or model silently promoted.
Report: `docs/BOT_REMEDIATION_IMPLEMENTATION_2026-11-19.md`.

Latest capability-testing pass: added `backend/tests/test_signal_capabilities.py`.
33 scenarios exercise real coordinator/11 observers, replay, publication and typed
history API with synthetic sources/clocks, including 21 published fixture signals,
18 long/short outcome paths, and 250 mirrored paths / 500 classifications plus
250 future/forming contamination checks. All 32 fixture databases removed; initial
14 cleanup residues removed safely. Real history still 32 rows / six automatic;
automatic payload digest unchanged and no synthetic markers. Final 372 backend,
71 frontend units, production build/Ruff/diff and all 147 browser checks passed.
Real 62.8s / 30-GET audit: 11 aligned bots, replay MATCH, LIVE, zero errors;
two live WS clients received ordered updates. Historical diagnostic on 32,299 M5
bars: ICT liquidity reversal alone positive in validation and held-out after
spreads, but six hypothetical extra points per observation erase both positives;
training negative, costs incomplete, no promotion. Funnel snapshot: 57 decisions,
8 candidates / 6 confirmed / 6 eligible / 6 published, zero anomalies. Newly
reproduced concern: real SQLite reads retain file handles until GC (10/10 Windows
cleanup attempts), explicit production closure remains recommended, not patched.
No production algorithm/config/account changes, orders, commit or push. Next:
complete-cost inputs, fresh prospective validation, deterministic DB closure and
independent-evidence calibration. Report: `docs/SYSTEM_CAPABILITY_TEST_2026-11-19.md`.

Latest reliability audit loaded locally: bounded/serialized WebSocket delivery,
provider-error withdrawal and source-generation isolation, idempotent poller start,
one refreshed quote shared by analysis/frozen evidence, replay-before-publication,
actual-time/source/tick/deadline guards with atomic final pause checks, total-age
browser freshness, source-scoped monotonic history and recovered-alert cursors.
Verified 339 backend / 71 frontend tests, build/Ruff/diff, 18 affected browser
regressions, four-width actual history UI and browser-only stale/recovery/late-AJAX
checks. Actual MT5 ticks advanced; worker RUNNING; all 11 reports had matching
nonempty decision IDs; two WS clients received ordered updates; SQLite quick_check
ok and all six saved automatic signals linked to replay evidence. Current review
still withheld; no new eligible live publication witnessed. No orders, thresholds,
frozen policy changes, schema changes or historical rewrites. External outages,
native MT5 hangs and profitability remain unproven/unresolved; no overnight soak.
Local only, no commit/push. Report: `docs/RELIABILITY_GAP_AUDIT_2026-11-19.md`.

Latest signal-outcome patch loaded locally. Reviewed all 32 saved history records:
six automatic short watches, 26 manual reviews. Same-broker completed M1 evidence
shows four stop-first observations and two TP1-then-stop observations, with one
overlapping evidence cluster; existing hourly close labels are two favorable /
four adverse. Review expiry is now separate from the fixed one-hour price-level
observation. Versioned derived outcomes expose entry/TP/SL thresholds, timestamps,
coverage, ambiguity and excursion distances without claiming fills or P&L.
History filters, pagination/retry, broker-scope guards and postmortem UI feedback
use the same typed history data. Complete M1 preferred, otherwise M5; partial
publication/future/forming bars excluded. No signal threshold/policy promotion,
schema change or frozen evidence rewrite. Verified 319 backend, 64 frontend,
build/Ruff/diff, 12 affected Playwright regressions and four-width live UI plus
controlled outcome/retry/source-switch flows. Remaining: tiny correlated sample,
partial first-minute exclusion, unknown tick-order/costs, no proof of higher
profitability. Local only, no commit/push. Full report:
`docs/SIGNAL_OUTCOME_REVIEW_2026-11-19.md`.

Broker-clock recovery patch loaded locally. Replaced per-tick age-based offset
guessing with terminal/broker/account-scoped calibration from advancing ticks;
bounded same-broker visible-FX probes can bootstrap while gold is paused. Frozen
gold ticks remain STALE, historical candles remain visible with a clear notice,
and future-timestamp/source-identity guards remain fail-closed. Verified 301 backend
tests, 59 frontend units/build, Ruff/diff, and 18 affected browser regressions.
Live cold start restored 300 M5 candles with +7200s correction; at 07:00 PHT gold
resumed and the same process recovered LIVE without another restart. Final
07:01:53 PHT tick age 0.79s; health market_data_live=true. Four-width live UI and
M15/M5 switching passed. True broker clock changes require a fresh adapter session;
no advancing visible instrument means calibration stays pending. No trading-rule
loosening, schema change, order execution or historical evidence rewrite. Local
only; no commit/push. Report: `docs/BROKER_CLOCK_FIX_2026-11-19.md`.

Earlier state snapshots below are time-specific.

Latest dashboard polish: compact one-row chart controls, readable navigation,
flatter panels and a content-sized setup rail with bounded evidence scrolling
and visible actions. Indicative entry/stop/TP1/TP2 levels are visually separated
from actual publication eligibility; zero-bot initial state no longer claims all
sources are ready. Adaptive tick-activity pane retains more price-chart room.
Archive API adds server start/finish timestamps; UI shows elapsed time and
background/rejoin guidance, not an invented progress percentage or completion ETA.
Verified 283 backend tests, 56 frontend units/build, Ruff/diff, 147 browser cases
(145 passed, two spacing failures), then 18 final affected regressions all passed
after the final CSS correction. Six-width controlled rendering and all six live
views at desktop/mobile passed. Real archive job: 2.14s acknowledgement,
32,178 bars / nine results / 334.44s under load; job identity/timestamps/scope
retained. Live service ready, quote LIVE, 11 decision-aligned reports; final
watch active with publication still WITHHELD. Real horizontal zoom survived
live updates and reload. No signal thresholds, frozen policy payloads, database schema,
providers or order boundary changed for this task. Local only; no push.
Report: `docs/DASHBOARD_POLISH_2026-11-18.md`. Earlier audits below are time-specific.

Latest full-system audit: corrected broker-scope leaks/cancellation in archive,
backtest and manual-review UI flows; backend rejects cross-source results.
Corrected zero/missing momentum descriptions and unknown spread quality. Policy
v9 preserves exact v8 replay (51 historical MATCH). Full-archive validation now
uses a single background job with short status polling, not a long HTTP wait:
real acknowledgement 1.58s; 32,164 bars / nine results completed in 143.03s.
Verified 283 backend tests, 53 frontend unit tests/build, Ruff/diff checks,
147 full browser cases plus nine affected reruns and additional CLI job/source
checks. Live UI fits seven widths, no page exceptions/horizontal overflow.
22 read-only endpoints and SQLite quick_check passed. Initial post-patch
345.4s live integration audit: 86 checks, zero errors, all 11 reports aligned,
14 MATCH replays after four initial no-v9-record samples. Final job-period
monitoring: 331.9s / 130 HTTP checks / 26 MATCH replays / zero audit errors;
current-policy evaluations advanced 4 to 5. Existing realtime-audit archive helper
also updated/tested for polling. Final 22 endpoints and database check passed.

Signal availability is still unresolved: zero automatic publications, zero
automatic forward outcomes. Later quality CLEAR and basic timeframe alignment
passed (7/11 checks); agreement and completed-close/top-down entry confirmation
still withheld publication. Frozen 32,156-bar
standalone M5 test: liquidity reversal positive validation/held-out using recorded
spread only; not full-policy or complete-cost profit proof, no model promotion.
Signal-only boundary preserved; MetaQuotes-Demo active, not HFM. Local only,
no orders/commit/push. Report: `docs/FULL_SYSTEM_AUDIT_2026-11-18.md`.

Latest layout follow-up: calendar events and selected-event conditional analysis
now share the existing 124px desktop support strip. Four event rows fit without
scrolling; tablet/mobile stack the preview vertically. Inline preview and full
dialog share one desk-active, abortable five-second poll, preserving selection.
No stale/error active calls or unrelated fallback when selected evidence is absent.
Verified frontend 49 unit tests/build, six desk regressions, final live CLI at
1920/1440/1366/1280/1024/768/375 widths: no clipping/overflow; chart height retained;
503 recovery, missing-event handling, continued polling after dialog close and
cleanup off-desk passed, no page exceptions. No backend/signal-policy changes.
Updated report: `docs/NEWS_INTELLIGENCE_2026-11-18.md`. Local only; no push.

Latest news intelligence: added read-only `/api/news/intelligence` and the market
desk calendar's accessible, responsive scenario dialog. Shares the calendar cache
with the macro watcher; shows conditional gold up/down/two-way channels, safe
post-release numeric comparisons, overlapping events, sources/gaps and completed
M5 reaction/range observations. No changes to publication gates, strategy votes,
database schema or order boundary. Source refresh is still cached, not tick news.
Verified 271 backend tests/Ruff, frontend unit/build, six existing desk browser
regressions and new CLI flows at 375/768/1024/1440 widths (polling, no reload,
selection retention, 503 recovery, wrong-symbol rejection, Escape/focus, cleanup).
Live API: ten upcoming events; calendar identity/retrieval timestamp matched.
Actual post-release predictive accuracy remains unvalidated. Report:
`docs/NEWS_INTELLIGENCE_2026-11-18.md`. Local changes only; no push.

Latest bot-continuity work: fixed stranded failed-current-bar jobs (three scoped
claims only before any persisted run), duplicate startup tasks, per-timeframe
history retry/isolation, context-symbol/depth exception cascades and false live
return labels. Historical calibration now uses a separate single-flight worker;
errors do not kill the live queue. Network UI shows actual heartbeat, source
limitations, evaluation age and direct configuration actions with abortable polling.
Verified final backend 232 passed/Ruff, frontend 41 unit tests/build, full browser
147 passed and nine final affected reruns. First live audit 349.1 seconds/85 checks/
17 matching replays; a startup timeout prompted calibration isolation. Concurrent
final run: 331.8 seconds/120 checks/24 MATCH replays, zero audit errors, one
transient recovered worker failure. Subsequent standalone startup: 71.8 seconds/
35 checks/seven MATCH replays, zero worker failures and no current errors.
Two completed-M5 reviews arrived 5.5 and 1.2 seconds after close. Eight baseline
tables retained unchanged; SQLite checks passed. Stress delay remains a profiling
limitation. No risk gates weakened, fabricated signals, orders, commits or push.
Report: `docs/BOT_CONTINUITY_REVIEW_2026-11-17.md`. Local changes only, no push.

Latest signal-availability diagnosis: Windows slept Nov 16 22:23:43 to Nov 17
07:40:33 PHT, matching an overnight review gap. Added optional token-protected
AC-only idle-sleep protection (off by default), same-thread native lease/release,
and current-policy review-gap diagnostics in Validation. No power-plan/lid or
signal gates changed. Live audit: 63.5 seconds, 30 HTTP checks, six matching
replays, zero errors; all 11 bots/watch share the decision trace, zero automatic
publications. Final backend full suite 221 passed; affected 46 passed;
frontend 39 unit tests/build and 21 affected browser cases passed. Native
Windows acquire/release passed, production setting remains off. Price-only
1,000-close diagnostic had five reachable contexts, not five verified signals.
Final readiness-checked restart audit: 21.9 seconds, 15 HTTP checks, three matching
replays, zero errors; live MT5 and keep-awake OFF verified.
Evidence, constraints and enablement:
`docs/SIGNAL_AVAILABILITY_DIAGNOSIS_2026-11-17.md`. Local only, no orders or push.
Earlier milestones below are historical results.

Objective: apply the user's nine-phase testing/intelligence request to the existing signal-only workstation. No broker execution or model promotion is authorized here.

Latest free-official-source phase: Treasury 5/10-year daily real yields and exact
CFTC gold futures-only positioning now join the BLS published-CPI envelope.
Independent six-hour caches/backoff, append-only observed vintages, frozen replay
and compact Validation source details are connected. They remain shadow context;
no live votes, gates or probability were changed. Treasury was READY (Nov 13);
CFTC was DELAYED (latest returned Nov 3). Final backend 210 tests/Ruff passed,
39 frontend unit tests/build passed, full browser suite 141 passed. Live audit:
333 seconds, 95 checks, 19 MATCH replays, no errors, zero signals published. Final
readiness-checked restart: 31.5 seconds, 15 checks/three MATCH replays, no errors.
Baseline rows across eight audit/archive tables remained unchanged; SQLite checks
passed. Source contracts: `docs/FREE_OFFICIAL_SOURCES.md`; evidence/report:
`docs/INTELLIGENCE_IMPLEMENTATION_2026-11-16.md`. Local only; no commit/push/orders.

Latest intelligence milestone: versioned raw-input capture and full coordinator
replay, common bot/watch trace, broker-scoped compressed decision/event archive,
availability diagnostics, offline horizon/probability experiments, forward-period
selection protection, and a bounded BLS published-CPI reader. The Validation lab
exposes these without claiming calibrated confidence or changing live gates.
Backend 188 tests/Ruff passed; complete browser run 138 passed, with 18 final affected
AJAX/UI cases passing after the last guard change, 39 frontend unit tests and a
production build passed. The 331.3-second live audit
had 121 HTTP checks, 25 observations, zero errors and 21 matching recorded replays;
zero publications. Final server restart plus a readiness-checked 22.5-second audit
passed 15 HTTP checks/three MATCH replays with zero errors. SQLite integrity and
baseline preservation passed; no commits/pushes or orders in this milestone.
Report and explicit unimplemented scope:
`docs/INTELLIGENCE_IMPLEMENTATION_2026-11-16.md`. Previous figures below are historical.

Latest follow-up: live WebSocket/AJAX source scoping, deduplication, stale-state
handling, chart request races and supporting-card refreshes. Current evidence and
remaining scope: `docs/LIVE_UPDATE_VERIFICATION_2026-11-16.md`. The earlier audit
and its figures below remain historical observations, not newly measured results.

Current dashboard follow-up: a viewport grid now reserves space for the USD
calendar and latest observation below the chart. The sidebar uses a compact,
content-sized surface rather than stretching its actions into empty space. Full
proof/top-down/bot details remain under `Review evidence`. A clock-derived,
DST-aware indicative session label appears beside PHT time and is independent
of broker availability and strategy-session windows. No signal gates, provider
connections, chart calculations or order boundaries changed.
Verified production build, 37 frontend unit tests and 30 final affected browser
cases across desktop/tablet/mobile. Live 1280x720 and 1920x1080 inspections showed
both support cards and sidebar controls inside the viewport, without page scroll.
Current evidence and test-run limits: `docs/DASHBOARD_SESSION_LAYOUT_2026-11-16.md`.
The earlier layout pass is retained in `docs/DASHBOARD_LAYOUT_VERIFICATION_2026-11-16.md`.

14:15 PHT follow-up: an active directional watch without displayable levels now
reads `SHORT/LONG SETUP PENDING`, names unconfirmed required stages, and explains
reported candle gaps instead of presenting a positive integrity assertion as the
failure reason. No entry/publication gates were loosened. Verified 20 frontend
unit tests, 21 affected desktop/tablet/mobile browser cases, six backend level
guard tests and production build. Live MT5 showed a pending short with close/risk
blockers; no overflow at 375/768/1024/1440px. Simulated confirmation showed the
existing indicative Entry/SL/TP1/TP2 automatically without a document reload.

## Verified starting state

MT5 MetaQuotes-Demo XAUUSD was LIVE around 07:27 PHT. Pipeline RUNNING, 339 completed jobs, zero current worker errors, 1,338 archived bars without decision evidence, 0 eligible proofs and automatic publications. Twenty-six continuity-checked paper labels; held-out directional result 1/6. Coverage gaps do not establish why the source was interrupted.

## Implemented changes

- Local-time session weekdays; linear MACD with identical EMA seeding/results. Same pinned 6,000-bar archive: 16.061 seconds before vs 10.335 seconds after; selected horizons and results identical before subsequent non-overlap policy change.
- Research rejects stale/future/duplicate timeframe windows. Prior-session context is explicitly labelled when the broker provides a current forming bar; timestamps remain unchanged.
- D1/H4, H1, M15, M5 and optional M1 top-down stages, timestamped setups/invalidation, additional publication gate; feature version v7. Indicative levels require confirmed top-down evidence.
- Comparative scanner of up to eight exact visible FX/metals aliases, relative currency movement and matched H1-return correlations. Context only; XAUUSD publication remains the validated product scope.
- Full news-risk window independent of display limit/order, and short post-event cooling windows.
- Async MT5 poller reads and actual broker completed-close payloads on WebSocket rollover.
- Risk gate rejects stale/negative tick age, crossed quotes and nonfinite contract values. Emergency stop and paused worker withhold automatic publication.
- Calibration excludes overlapping trials per strategy and reports spread-adjusted diagnostics plus three expanding folds before final hold-out. No promotion.
- Scanner, compact top-down panel, validation diagnostics UI added.
- Optional macro network fetching now runs separately and leaves cache snapshots responsive. Expired schedules are labelled delayed.
- Completed-bar events wake the existing research worker. Manual V5 review shares the automatic top-down snapshot.
- Live integration exposed a new walk-forward datetime serialization error; typed JSON persistence and next-cycle retry are fixed and regression-tested.

## Final verified checks

Backend: 161 passed, one dependency deprecation warning; Ruff and diff whitespace clean. Frontend: 18 unit tests and production build passed. Full Playwright suite: 90 passed, followed by 15 affected-case reruns after the final presentation edits. Real desktop/mobile browser navigation had no page/console/network errors or horizontal overflow.

Final artifact `output/audit-2026-11-16/live-final.json`: 26 read endpoints HTTP 200, seven timeframes with 300 valid/order-checked candles each, 12/12 concurrent health reads, protected routes 403, WebSocket quote/bar updates, 23 observations spanning more than 330 seconds, zero current worker failures. Two M5 reviews arrived 1.212 and 3.001 seconds after close. Last three comparable M1→M5 OHLC aggregations matched. SQLite integrity and foreign keys passed; six audit/archive tables retained every baseline row unchanged.

Full archive: 31,547 M5 bars. ICT reversal and M5 pullback were positive in validation and held-out spread-adjusted points, but costs are incomplete and no combined live-policy edge is established. There were 55 proof-checked runs and zero eligible/automatic published signals as of 08:20:49 PHT. Full findings and exact limitations: `docs/SYSTEM_AUDIT_2026-11-16.md`.

## Runtime and rollback

Server on 127.0.0.1:8765 serves the patched code and rebuilt frontend, connected to live MetaQuotes-Demo. Existing dirty worktree preserved. SQLite snapshot at `output/audit-2026-11-16/before.db` passed integrity check. Earlier failed/intermediate audit artifacts remain separately named. No commits, pushes, loosened publication gates or broker orders.

## Remaining independently actionable work

1. Verify broker-session schedules and distinguish expected closures from missing data; 1,338 historical decision gaps cannot be recreated with current inputs.
2. Add forward-only broker identity to legacy symbol-scoped runs before multi-broker comparisons.
3. Obtain complete costs and legitimate order-flow/context/official actual-release sources; validate structural scenarios without assuming fills.
4. Freeze a fresh independent forward/hold-out period and compare candidate strategies against the baseline before separate manual promotion.
5. Broader forex publication, full account/portfolio risk, external notifications and any optional ML model remain separate incomplete implementations. Current readiness is research, not validated paper profitability or demo/live execution.
