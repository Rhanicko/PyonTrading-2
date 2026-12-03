# Analysis reliability upgrade and test report

Checked locally on 22 November 2026, PHT. This report concerns the current local
worktree, not a GitHub release or deployment.

## Outcome

Found and repaired real failure paths in experiment scheduling, authorization,
polling, official-news timestamp handling and concurrent cold-start History
responses. Added a free Federal Reserve broad-dollar reader and a date-matched
USD/real-yield reference review. Existing strategy votes, risk gates, signal
publication requirements and policy v11 are unchanged.

This improves operational reliability and source checking. It does **not**
establish higher predictive accuracy, calibrated confidence or profitable signals.
The market feed remains unavailable while broker clock calibration is pending.

## Problems reproduced and repaired

| Finding | Repair | Regression evidence |
| --- | --- | --- |
| A failed experiment-creation write or rejected executor submission left a ghost `RUNNING` archive job that had never been scheduled. | Persist creation before publishing the in-memory job; mark rejected scheduling failed, retire the unusable executor and allow a real retry. Failure journaling cannot hide the original exception. | Injected database outage and an actually shut-down executor both failed before the patch. Restored retries complete after the patch. |
| Four state-changing routes lacked the existing owner-token protection. | Protect settings changes, persisted manual reviews, backtest runs and validation creation with the same fail-closed owner dependency. Wire the in-memory token through their UI/API callers. | Eight missing/wrong-token cases deny before services execute; authorized route regressions and frontend header contract pass. |
| Archive polling could continue forever or accept a response from a different job/source. | Bound polling to 15 minutes, retain cancellation and verify job/broker/symbol identity. A timeout does not imply that server work was cancelled. | Changed-identity and never-finishing job cases reproduced, then passed. |
| Invalid or timezone-naive official-news timestamps could raise instead of withholding confirmation. | Reject invalid, naive and future timing before considering official evidence eligible. | Invalid and naive timestamps reproduced exceptions; all three timing cases now fail closed. |
| The first concurrent History requests could return HTTP 500 even though warm-schema tests passed. | Eagerly rebuild three forward-reference response schemas under the import lock, before request threads can use them. | Actual browser HTTP 500 traced to an inherited parent-envelope Pydantic validator. A fresh-interpreter concurrency regression reproduced its four extra-field errors before the fix. Concurrent real History reads now return 200. |
| A failed manual review was not visible on the fitted Market desk because that layout hides the global error strip. | Keep review-save errors separate from broker refresh errors and show them beside the action. Clear on retry/source change. | Component test plus browser-intercepted 403 at 375/1440px. No actual review write. |
| The official Fed HTML page rejected the shared XML/JSON/CSV Accept header with HTTP 406. | Request `text/html` explicitly and version the Fed parser/cache contract. Retain provider 429/503 cooldown even when recovering an obsolete parser cache. | Real failed request, successful corrected request, old-406 cache recovery and old-429 cooldown tests. |

Owner tokens are never broker passwords. The UI keeps them in React memory only;
the browser check verified no local/session storage persistence and an empty
field after reload. This is not a claim that every application security boundary
has been audited. No token was configured or exposed by these checks.

## Connected source validation

The new source is the [Federal Reserve H.10 nominal broad-dollar daily index](https://www.federalreserve.gov/releases/h10/summary/jrxwtfb_nb.htm).
Its series is `JRXWTFB_N`, January 2006=100. It is broad trade-weighted USD,
**not ICE DXY**, a broker quote or an intraday feed. The [Fed release documentation](https://www.federalreserve.gov/releases/h10/current/)
describes the weekly publication of daily observations. Treasury data remains the
existing [official daily real-yield XML reference](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed).

- Runs through the existing isolated optional macro worker, not from browser
  refreshes or replay evaluation.
- Uses bounded transport, six-hour refresh/cache timing, eight-second HTTP
  timeout, one-megabyte body limit, persistent backoff and first-observed vintages.
- Retains the last 60 valid USD observations; missing `ND` values are never zero.
  Wrong series, invalid/future/duplicate dates and nonfinite/nonpositive USD
  values are rejected. Changes in upstream contracts fail visibly.
- Matched-period analysis requires both exact source/series/unit contracts,
  ready recently retrieved caches and two common dates. It never forward-fills a
  source to match another. Common observations older than ten days or separated
  by more than seven days do not produce an assessment.
- Reports USD percentage change and 10-year real-yield basis-point change as
  `BOTH_RISING`, `BOTH_FALLING` or `DIVERGENT_OR_FLAT`. These are descriptions of
  published changes, not gold direction predictions.
- `signal_authority=false`, `live_probability=null`. No new vote, confidence
  multiplier, entry/target, risk-gate bypass or model promotion is added.
- Frozen research inputs retain their original source envelope. Old decisions
  are never recomputed using today's downloaded macro observations.

Actual isolated live-source check: both downloads succeeded. Fed retained 60
observations through 13 November; Treasury retained 446 five-/ten-year reference
observations through 20 November. The two latest shared dates were 12/13 November:
USD +0.087316%, real yield +5 bps, **nine days old** at this check. The UI explicitly
warns that the shared date is older than Treasury's latest date. These values
cannot confirm an intraday gold entry. The check used a temporary database;
the normal running app independently exposed the same reference-only assessment.

Find the current cached review in **Validation → Research intelligence lab →
USD / real-yield backdrop**. Its timestamps are separate from the lab's frozen
decision. Primary documents describe the data; they do not validate this strategy.

## Verification performed

| Check | Observed result |
| --- | --- |
| Backend full suite | **589 passed**, zero failures/errors/skips. One existing Starlette/AnyIO deprecation warning. |
| Frontend full unit suite | **109 passed** across 18 files. |
| TypeScript / production build | Passed; largest main JS chunk 316.50 kB, 97.11 kB gzip. |
| Python lint / dependency check / Git whitespace | Passed. Existing Git LF/CRLF notices are not test failures. |
| Live-instance read-only HTTP sweep | 28 successful GET checks, including four concurrent History reads; no errors. |
| Analyst coordination | All 11 analyst reports carry the same decision ID; policy `mtf-research-v11-activity-baseline`. |
| Frozen replay audit | **246/246 MATCH**: 55 v8, 77 v9, 114 v10. Snapshot parity, not fill/profit verification. |
| Database read-only checks | `PRAGMA quick_check=ok`, zero foreign-key violations; ten automatic XAUUSD journal records retained. |
| Real browser | Six pages at 375/768/1024/1440px, 24 page-width checks with no horizontal document overflow; final sweep had no page/console/server errors. |
| Expanded new reference panel | Actual cached source data at 375/1440px; two issuer links; no fixture data or overflow. |
| Loaded History flow | All ten real records rendered, expanded outcome evidence fit at four widths. Filters matched the API: ten all, five targets, seven stops, zero uncertain. TP1-then-SL intentionally appears in both target and stop filters. |
| Owner-token UI | Intercept-only missing-token denial and correct header; no persistent browser storage, no real settings write. |
| Manual review error | Intercept-only 403 shown inline at 375/1440px, not mislabelled as a feed error; no real review write. |
| WebSocket | Ten sampled heartbeat/quote packets, strictly increasing sequences; unavailable-source state propagated honestly. |

Failure-path tests used fixtures/temporary databases. No fake signal was inserted
into the live journal. The normal optional worker may update its own source cache;
read-only audits themselves do not change settings, histories, models or orders.

During verification an early page sweep exposed the real History 500 above;
the final sweep followed its fix. One local backend restart overlapped frontend
build cleanup and failed on the temporarily absent assets directory; relaunching
after the build recovered it. This was a test-orchestration collision, not evidence
of an unresolved runtime recovery feature. Test the served build only after the
build has completed.

## What remains unproven or unresolved

1. **Market availability:** MT5 terminal connected, but quote/candle eligibility is
   `SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING`. Bid/ask and live reference
   levels remain null. Weekend ticks cannot calibrate a frozen feed. Reopening,
   advancing-tick calibration and actual live publication still need observation.
   Recorded chart history is display-only, never substituted for a live quote.
2. **Strategy evidence:** ten old journal signals overlap; legacy diagnostics have
   only two usable one-hour candidate labels. No new v11 frozen prospective
   decisions were available during this check. This patch adds no demonstrated
   positive edge and does not manufacture a signal by relaxing requirements.
3. **Source coverage:** weekly USD/daily real yields are lagged; structured actuals,
   sufficiently early consensus and synchronized intraday cross-market context
   remain incomplete. Genuine entitled futures trade/depth is unavailable by user
   choice. Tick activity is not executed futures volume.
4. **Costs/outcomes:** actual entry fills, commission, swap and slippage are not
   established. A TP/SL price observation is not net trading P&L.
5. **Long experiments:** synchronous shadow-validation requests still have a
   browser timeout and are not converted into durable background jobs here.
   Archive job polling now stops safely after 15 minutes; users must refresh job
   results if work continues server-side. Retry only after checking existing jobs.
6. **Reliability/latency:** this is a short local sample, not a 24/72-hour soak,
   sleep/resume test or latency SLA. Under concurrent testing the slowest sampled
   watch/validation/history requests were approximately 3.50/3.03/2.25 seconds.
   Longer contention and native-terminal failure testing remain necessary.

No order execution, account selection, MT5 configuration, power-plan change,
database reset, strategy promotion, commit, push or deployment was performed.

## Evidence and reproduction

From the repository root, PowerShell:

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q -o junit_family=legacy --junitxml=../output/analysis-upgrade-verified-backend-2026-11-22.xml --tb=short
Set-Location ..\frontend
npm.cmd test
npm.cmd run build
Set-Location ..
.\.venv\Scripts\python.exe -m ruff check backend/app backend/tests
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe output/analysis-runtime-audit-2026-11-22.py
.\.venv\Scripts\python.exe output/analysis-replay-audit-2026-11-22.py
```

The runtime script needs the local app on port 8765; the replay script reads the
existing database. Run expensive checks sequentially on this PC. Do not overlap
an application restart with frontend build cleanup. Live-source verification
downloads public data and can return different periods later.

Local artifacts (not necessarily tracked by Git):

- `output/analysis-upgrade-verified-backend-2026-11-22.xml`
- `output/analysis-runtime-audit-2026-11-22.json`
- `output/analysis-replay-audit-2026-11-22.json`
- `output/public-context-verification-2026-11-22.json`
- `output/playwright/analysis-*.png` and the accompanying browser helper scripts.

See `FREE_OFFICIAL_SOURCES.md` for source contracts and `SOURCE_TROUBLESHOOTING.md`
for checks that do not depend on a coding-assistant subscription.
