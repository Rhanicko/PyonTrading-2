# Bot functional audit and proposed upgrades — 19 November 2026

## Decision requested

Approve improvements only after reviewing this report. **No production code,
strategy, risk rule, account, provider configuration or database schema was
changed in this pass.** Only isolated diagnostic scripts and this report were
created. Existing unrelated working-tree changes were preserved. No orders,
broker-order simulation, commit, push or model promotion occurred.

High feasibility below means the software can reasonably be implemented using
existing extension points. It does not mean a high probability of profitable
trading or a promised accuracy improvement.

## Fresh verification

- Backend regression suite: **372 passed**, one dependency deprecation warning.
- Frontend unit suite: **71 passed**.
- Relevant browser regressions: **27 passed**, desktop/tablet/mobile Chromium.
  Covered bot/worker health, top-down live updates, withheld proof, controls,
  optional connection presentation and signal alerts/history.
- Additional Python fault matrix: **18 scenarios**. Thirteen returned complete
  11-report decisions; **five raised unhandled exceptions**. These are new
  diagnostic findings, not passing behavior merely because existing tests pass.
- **Nine calendar boundary scenarios passed**, including pre-event and cooling
  windows. The first missing-M5 diagnostic incorrectly coupled quote/history;
  after correcting that test fixture, missing M5 safely returned WITHHELD.
- Real local service check: **38.4 seconds / 20 GET requests**, four observations,
  all 11 decision IDs aligned, replay MATCH, market LIVE, zero recorded errors.
  Maximum HTTP round trip was 4125ms under concurrent test load, not a normal
  latency guarantee. Worker metrics sampled RUNNING, zero worker failures,
  zero pending jobs and no last error.

Existing tests passing does not cover every dependency failure, and this was
not an overnight soak or a live-terminal failure/account-switch experiment.

## Screenshot: expected gate, misleading explanation

At the **21:25 PHT** live sample, the loaded calendar showed Philly Fed
Manufacturing Index and Unemployment Claims at **21:30 PHT**, both Medium impact.
The current policy elevates Medium events from 60 minutes before until 15 minutes
after; High events use 120 minutes before and 30 minutes after. The nine boundary
tests confirmed these rules. Passing the event window does not guarantee a
signal: other checks and the next completed-candle review still matter.

The Philly Fed's official [release calendar](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/manufacturing-business-outlook-survey)
lists November 19, 2026; its [FAQ](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-faqs)
states the usual 08:30 Eastern release time. In November that corresponds to
21:30 PHT. This corroborates the scheduled event, not any release value or a
guaranteed market reaction. Retrieved during this audit on November 19 PHT.

The **presentation bug** is reproducible: `CALENDAR_RISK_CHECKED` is false while
`detail` says the success criterion, “has no known elevated window.” The same
static success-condition wording is reused for other failed proof checks.
`LiveResearchWatch.tsx` displays that text as the failure explanation.

Top-down **2/5** is consistent with the captured state: D1/H4 bias and H1 direction
confirmed; M15 setup and M5 trigger pending; risk rejected. Optional M1 timing
does not count toward the five required stages. Directional alignment passing
does not mean a completed entry trigger has passed.

## What each bot actually does

These are coordinated deterministic observers, not eleven independent trained
agents. Completed M5 reviews drive the decision cycle; quote updates are faster.

| Bot | Verified role/capability | Limitation or improvement opportunity |
| --- | --- | --- |
| Data quality | Stale/missing evidence and metadata gates; shared decision lineage | Invalid numeric metadata can fail downstream calculation before the risk veto |
| Chart | Independent completed M5/M15/H1/H4 windows plus D1/M1 top-down checks | Required missing windows safely withhold; make alignment versus setup/trigger clearer |
| Momentum | Completed EMA/RSI/MACD/ADX/ATR evidence, abstention on conflict | Correlated with structure; not independent statistical confidence |
| Macro/calendar | Scheduled risk and cooling windows; missing calendar withholds | Failure text is misleading; optional macro/cache failures are not isolated at coordinator boundary |
| Cross-market | Explicit broker symbols, timestamped return features, per-symbol failures isolated | Not configured live; current card mainly reports counts, and core vote rules do not consume return sign |
| Liquidity | Confirmed sweep/reclaim research; professional modules can contribute to risk conflicts | Not actual absorption or executed futures flow; expose exact veto contribution |
| Volume/auction | Tick-proxy VWAP/activity, close-bucket profile and session opening range | Proxy only; NaN point reaches profile binning and raises before risk evaluation |
| Order flow | Separates estimated delta/CVD from missing genuine flow; depth-read exception is isolated | BLOCKED/LIVE is confusing; no licensed executed futures flow was available or tested live |
| Risk | Rejects stale/conflicting/event-risk inputs; reports missing costs | “Blocked” may be a healthy veto, not worker failure; dependency metadata omits some professional-module inputs |
| Postmortem | Frozen evidence, delayed outcomes, review-only feedback | Six live automatic watches are insufficient independent evidence; no automatic learning/promotion |
| Ensemble | Three core price-rule votes plus top-down and professional-risk vetoes | Eleven bot reports are not eleven votes; expose role/contribution and keep correlated agreement separate from probability |

## Additional fault-test findings

### 1. Optional failures can abort the whole review — reproduced

Injected exceptions from `official_macro.snapshot()`, `public_macro.snapshot()`
and `cross_market.snapshot()` each escaped `ResearchCoordinator.snapshot()`.
The coordinator reads them directly without the failure isolation already used
for optional depth. Individual cross-market symbol failure is already isolated;
this finding concerns an exception escaping the whole optional snapshot.

A separate test used the **real PublicMacroAdapter** and a temporary malformed
cache payload. A missing `observations` field raised KeyError and aborted the
review. This is a realistic old/corrupt-cache boundary, not an observed current
provider outage. No live cache was modified.

### 2. Invalid point metadata reaches analytics before risk — reproduced

A fake MT5 connector behind the **real MT5Adapter** supplied NaN `point`; the
adapter returned a quote marked LIVE with that value. The real coordinator then
failed in `analysis/professional.py:volume_profile()` while rounding a price bin.
The risk engine's finite checks occur later. No invalid live broker quote was
observed; this is a demonstrated input-validation/fault-resilience gap.

### 3. Optional context is not a directional voter — intentional, verified

Changing a configured synthetic DXY 20-bar return from +10% to -10% left the
same eligible long ensemble decision. The context facts displayed the same
availability counts. This is consistent with the current “context-only” design,
not proof that cross-market data is broken. Merely configuring more sources
would not automatically improve the core vote algorithm.

### 4. Storage release still relies on garbage collection — reproduced

Ten real storage-read calls in ten isolated temporary databases prevented
immediate Windows file deletion, then released after garbage collection.
This confirms a connection-lifetime concern, not an unbounded leak or proven
live slowdown. Python's [SQLite transaction context](https://docs.python.org/3.12/library/sqlite3.html#how-to-use-the-connection-context-manager)
does not close the connection. Deterministic closure is practical without
changing schema or signal rules.

## Proposed implementation order

Effort is relative: **S** = a bounded component/boundary and tests; **M** = several
connected components or a versioned experiment. It is not a delivery-time promise.

| Priority | Proposal | Feasibility / effort | Acceptance test |
| --- | --- | --- | --- |
| 1 | Failure-specific blocker text and separate source/worker/veto status | High / S–M | A failed calendar check names elevated/unverified state, never the success condition. Risk veto does not imply a stopped bot. Use the same decision snapshot. |
| 2 | Isolate optional sources and validate/version cached payloads | High / M | Each injected optional failure returns explicit unavailable provenance; core review returns its reports, while required-source/risk failures still withhold. Healthy replay remains exact. |
| 3 | Finite/positive contract validation before any profile/sweep calculation | High / S–M | NaN/Inf/zero/invalid point and tick metadata produce typed unavailable/BLOCK states, not a generic exception or a fabricated substitute. |
| 4 | Explicit SQLite connection ownership/closure | High / M | Immediate isolated Windows cleanup succeeds without forced GC; transaction rollback/atomic publication/replay tests pass; sustained handle counts stabilize. |
| 5 | Per-bot contribution and timing ledger | High / M | Show three vote contributors, professional risk-module conflicts, vetoes and optional context separately; include evaluated/input age, stage duration and failed reason. Do not double-count evidence. |
| 6 | Cost stress and prospective full-policy shadow evaluation | High software feasibility / M; real cost data conditional | Unknown fees remain unknown; stress panels use labelled hypothetical costs. Freeze new future evidence before inspecting it; compare complete publication policy, not standalone M5 rows. No self-promotion. |
| 7 | Show actual cross-market feature values and freshness | High / S–M; usable broker symbols conditional | Different signed returns are visible with timestamps/proxy labels. No new directional influence by default. Test any later confluence/veto change only in a new shadow policy. |
| 8 | Session/regime breakdown and independent-evidence confidence calibration | High reporting feasibility / M; predictive calibration data-dependent | Count overlapping watches as one exposure cluster; show sample size, costs and uncertainty. Insufficient samples return NOT_ESTABLISHED, not a higher invented score. |
| 9 | Official release facts/revisions plus observed post-news reaction | Medium / M, source-specific | Verify each release adapter, timestamp, revision, value/unit and forecast provenance. Missing actual/consensus means pending; no guaranteed up/down prediction or promise of instantaneous free data. |

### Compatibility constraints

- Start with frontend failure formatting where possible. Changing frozen proof
  wording or deterministic decisions in the backend can break full-response
  replay. Any such change needs explicit policy versioning and legacy replay
  support, not rewriting old records.
- Optional degradation must remain visible and must not weaken required quote,
  completed-candle, calendar or risk gates.
- Existing dependency IDs and recorded inputs can support the contribution
  ledger; a new distributed message bus, eleven processes or an LLM per tick is
  not necessary for these improvements.
- Chronological validation is required. [TimeSeriesSplit documentation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html)
  explains why ordinary folds can train on future data. The project already has
  chronological splits; preserve that boundary and use new prospective evidence
  rather than repeatedly selecting against the same inspected holdout.

## Refreshed historical evidence — diagnostic, not deployment approval

Read-only same-broker snapshot: **32,453 completed M5 bars**, May 17 through
November 19, 2026 **21:30 PHT**; chronological 60/20/20 diagnostic took 86.21s.
No reserved prospective window existed. Current-policy funnel: **70 decisions,
8 candidates, 6 confirmed, 6 eligible, 6 published, zero publication anomalies**.

Of nine candidate rules, ICT liquidity reversal alone had positive recorded-
spread-adjusted totals in both validation (**5,333 points / 410 observations**)
and held-out (**4,595 / 436**). Its training result was **-16,227 points** and
held-out profit factor about **1.042**. Three source-dependent rows remained
insufficient. This does not validate the full live multi-timeframe TP/SL policy.

Hypothetical extra cost of 11 points per observation makes held-out total
**-201 points**; 14 makes validation **-407** and held-out **-1,509**. These are
point-based sensitivity calculations, not actual fees, executed fills, dollar
P&L or an account-performance forecast. Commission/slippage/financing are still
unknown. The holdout has been inspected before; no candidate was promoted.

## Boundaries and evidence artifacts

No production fixes were implemented. Required-data rejection, optional depth
isolation, missing optional M1 behavior, shared decision IDs and replay continue
to work in the checked scenarios. Five additional fault scenarios expose gaps
that should become permanent regression cases during an approved patch.

All fault databases were temporary and removed. No synthetic signals or invalid
metadata were written to the live database; no terminal/account failures were
forced. Native provider hangs, overnight stability, genuine licensed flow,
reliable instant news actuals and profitable live signals remain unverified.

Artifacts in ignored `output/`: `bot-functional-audit.py/.json`,
`bot-audit-backend.xml`, `bot-audit-live.json`,
`bot-audit-historical-results.json`. Earlier capability results were preserved
separately, not replaced as historical evidence.
