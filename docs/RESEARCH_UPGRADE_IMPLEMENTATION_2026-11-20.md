# Research upgrade implementation — 20 November 2026

## Scope

Signal-only research. No broker orders, weakened publication gates, fabricated
confidence, live account changes, automatic promotion or Git publication.
Existing dirty-worktree changes have been preserved.

Implemented and loaded locally:

- Full frozen-policy outcome audits at 15/60/240 minutes. Spread/reference-risk,
  publication delay and quote-observation age diagnostics; reserved outcome
  windows protected even when the originating signal predates the reservation.
- Shadow workbench: frozen-subset vote omissions, predefined trend filter,
  chronological regularized logistic candidate filtering with separate
  calibration/test, constant-probability baseline, and multi-scale range
  forecasting against a recent-range baseline. These are experiments, not new
  publication voters or validated predictive improvements.
- Append-only SQLite migration 13 for scoped shadow models and prospective
  forecasts. Models may observe new eligible decisions only after creation;
  backdated observations are rejected. Optional forecasting failures are
  isolated and exposed in pipeline metrics.
- Persisted attempt/failure registry and approximate moving-block bootstrap /
  Bonferroni diagnostic. Unrecorded legacy searches remain unknown. Compact
  sample reader supports 5,000 decisions to avoid a mathematically impossible
  150-label minimum on a 500-review window.
- DOL claims PDF parser, release timing and revisions; BEA issuer RSS notices;
  optional keyed FRED/ALFRED date-vintage reference. Existing bounded cache,
  backoff and first-observed vintage storage reused. Provider keys stay server
  side. BEA notice counts are not economic actual values.
- DOL facts connected to news confirmation with COUNT/K-unit comparison and
  exact release-time matching. Existing MBOS handling preserved.
- Validation UI exposes the workbench, actual thin-data states and operator
  setup. New experiments do not run automatically when opening the page.
- Readable VWAP basis labels fix a reproduced 375px Validation overflow. The
  browser regression now checks actual mobile viewport expansion, not just
  scroll width against an already-expanded `innerWidth`.

## Verification

Final backend suite: **496 passed**, with one existing Starlette/AnyIO
deprecation warning. Ruff and `pip check` passed. Coverage includes leakage,
scope, authorization, prospective-only storage/scoring, protected windows,
attempt/failure accounting and provider contracts. Test-first failures were
observed before implementation.

Final frontend: **96 tests passed** in 17 files; TypeScript/build passed. Nine
targeted browser regressions passed across Chromium, tablet and mobile projects
(refresh/replay, explicit failure/recovery and all-workspace fit). The fit test
now asserts 375px on mobile and 1920px on the other projects; it does not pretend
the latter are tablet fit checks. Separate actual-production-browser checks at
375/768/1024/1440px all had equal viewport/document widths, and zero console
warnings/errors. Workbench screenshots were inspected at 375 and 1440px:
`output/playwright/research-upgrade/workbench-375.png` and `workbench-1440.png`.
The owned test browser was closed; the application remains running.

Generated assets were copied assets-first/index-last, without deleting older
hashed assets. The actual browser loaded `index-VD8VF4UG.js`. Its 512.81 kB
minified main chunk still triggers the existing Vite >500 kB advisory; code
splitting remains an optimization opportunity. Whitespace checks passed.

Live provider read checks: DOL parsed the 19 November 08:30 Eastern release,
initial claims week ending 14 November and continuing claims week ending
7 November. BEA RSS parsed 49 notices, including official archive and scheme-less
official link variants. These checks do not establish ingestion latency.

The backend was restarted through the existing launcher after verifying the
owned port/process. Health returned ready. The current research envelope returned
11 reports with one decision identity. Treasury, CFTC, MBOS, DOL and BEA reference
caches were ready; FRED truthfully returned `NOT_CONFIGURED`. The read-only smoke
artifact `output/research-upgrade-smoke-2026-11-20.json` contains 10 GET requests,
two observations, zero errors and two replay matches over 30.3 seconds. This is
a short functional check, not an uptime or market-performance guarantee.

## Isolated historical diagnostic

The service ran against a SQLite backup copied from a read-only connection.
No test signals, models or experiment runs were inserted into the live database.
The successful diagnostic closed its database connections and removed its copy.
An earlier diagnostic left an isolated temporary database after a Windows handle
cleanup error; exact cleanup was tool-policy blocked and was not bypassed:
`C:\Users\Admin\AppData\Local\Temp\pyon-shadow-audit-o3l_ig5p\isolated.db`.
The original database was untouched by these diagnostics.

- 76 current-policy frozen decisions, 5,375 cached M1 and 32,625 M5 bars.
- Seven eligible setup rows; after horizon/gap/non-overlap handling, 3/2/1
  resolved observations at 15/60/240 minutes. Published-signal clusters: 2/1/0.
  These counts are not statistically persuasive performance evidence.
- Candidate filter: **INSUFFICIENT_DATA**, two one-hour labels versus 150 minimum.
  No model, calibrated live probability or promotion was produced.
- Range forecast: 1,339 observations, 268 held-out. Absolute-error mean 5.8929
  price units versus 7.2623 for the recent-range baseline; observed interval
  coverage 93.28%. This was inspected historical data from one broker, not a
  new independent prospective test, direction prediction or profitability test.
  The multiscale 1h/4h/10h log-range method is not labelled original daily HAR-RV.
- Five archived news events, **zero** usable official-actual/pre-release-consensus
  comparisons. No event-direction probability was manufactured.

## Operation and remaining limits

Open **Validation → Research intelligence lab → Shadow research workbench**.
Reads refresh while visible; running a persisted experiment is explicit,
operator-protected and serialized. Configure the existing server-side
`PYON_OPERATOR_TOKEN` and restart normally before using the write control; paste
that token only into the local operator field. It is not browser-persisted.
The running installation currently has no operator token, so its run control is
disabled and its live shadow registry remains empty. The copy diagnostic above
does not pretend to be a live registered run.

FRED requires a server key; Census requires a key and verified measure/unit
contract and is not connected. BEA structured API actuals/consensus, synchronized
USD/real-yield event prices and genuine futures flow are not supplied by RSS or
daily reference adapters. Profitable signals and calibrated live confidence
remain unproven. Do not treat the historical synthetic classifier test as
market-performance evidence. Unknown commissions/slippage/financing prevent
claims of executable net returns. Fixed classifier/range parameters are research
choices, not optimally selected live settings. No model is automatically promoted.
The full earlier research wish list is therefore not claimed fully integrated.

Key files: `analysis/shadow_research.py`, `analysis/policy_audit.py`,
`storage/shadow_research.py`, `services/shadow_research.py`,
`adapters/release_sources.py`, `api/intelligence.py`,
`frontend/src/components/ShadowResearchWorkbench.tsx` and focused tests.
