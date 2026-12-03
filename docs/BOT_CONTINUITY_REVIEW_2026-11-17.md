# Bot continuity and recovery review — 2026-11-17 PHT

## Outcome and boundaries

This patch strengthens the existing **signal-only** research pipeline. The 11
cards are coordinated deterministic analysts, not 11 independently trained AI
agents. They run through one serialized completed-bar review worker independently
of the browser. Their reports and watch share a captured decision/input trace.
Historical calibration and optional macro refresh have separate bounded workers.

Starting the app starts the research pipeline. Its existing explicit pause setting
is respected; opening a tab does not silently override a pause. New completed M5
bars wake the worker, with periodic polling as a fallback. Quotes refresh on the
existing two-second path; a fresh quote is not a new completed-candle signal.

This is not a claim of uninterrupted 24/7 operation, profitable signals, increased
win rate, neural-model training or broker execution. Windows must remain awake,
the app and MT5 must remain open, and the required providers must be available.
Optional AC-only keep-awake remains off until the operator enables it.

## Reproduced faults and fixes

1. **Stranded failed reviews.** A failed job could never be enqueued again for
   the same M5 anchor. It now permits at most three total claims, only with the
   identical broker/policy payload and only before any research run was persisted.
   Completed, invalidated, differently scoped and partially committed jobs are
   not recomputed. Later candles continue normally; no historical signal is
   reconstructed with current quotes.
2. **Duplicate startup pollers.** Calling `start()` twice created two tasks.
   Startup is now idempotent while the original task is alive.
3. **Six-hour history lockout.** One failed timeframe shared a six-hour retry
   timestamp with all other history downloads. History attempts are now scoped
   by broker, symbol and timeframe. Failed reads retry after the configured
   research retry cap (default five minutes); successful reads retain the bounded
   six-hour history interval. Exceptions cannot stop later timeframe downloads.
4. **Recent collection failure cascade.** One timeframe exception aborted the
   whole collection cycle before a bot report could be recorded. Other reads now
   continue. The coordinator still blocks affected confirmations and publication;
   it does not manufacture the missing timeframe. Per-timeframe history/collection
   failures are exposed in pipeline metrics and the network screen.
5. **Optional context failure cascade.** A broken configured cross-market symbol
   could abort all context and research. Each symbol now returns its own explicit
   SOURCE_ERROR while other symbols continue. A live quote without the required
   completed H1 history is HISTORY_INSUFFICIENT, not a live return feature.
6. **Optional depth failure cascade.** A thrown depth-reader error aborted the
   coordinator. It now produces an explicit unavailable/source-error depth report
   with no invented levels, while all 11 reports and captured replay remain
   available. Executed-flow requirements remain unchanged.
7. **Calibration occupied the live queue.** The first live verification exposed
   one cycle timeout while historical calibration ran inside the review cycle.
   Calibration now has one separate worker and one in-flight future, with visible
   status/error and independent retry. Failed persistence does not advance the
   six-hour success timer; source-specific timers and new model payloads retain
   broker identity. An unavailable calibration executor cannot crash live review.
   No model self-promotes, and no live gate consumes a newly invented confidence.
8. **Misleading bot health.** The screen could show LIVE beside BLOCKED when only
   tick-proxy estimates existed. It now separates worker heartbeat, evaluation age,
   proxy-only capability, setup required, risk veto and stale/paused snapshots.
   Startup is not called running before its first completed cycle. Exact context
   configuration and monitoring controls have direct navigation actions.
9. **Overlapping health requests.** Worker-health refreshes now use a single
   abortable in-flight request on Research network and Automation, with explicit
   unavailable state on failure and cleanup on navigation. Labels and details
   use larger fonts; duplicate facts/reason codes are removed from presentation.

No signal thresholds, required confirmations, risk vetoes, historical audit rows,
price calculations or source substitutions were loosened to produce signals.

## What each analyst can and cannot do

| Analyst | Input / responsibility | Legitimate waiting or blockage |
| --- | --- | --- |
| Data quality | Broker quote, spread, timestamps and candle continuity | Stale quote, anomalous spread or unresolved gaps |
| Chart | Completed M5/M15/H1/H4 structure | Missing history or mixed structure |
| Momentum | Completed-bar EMA, RSI, MACD, ADX and ATR | Disagreement or missing indicators |
| Macro/event | Public USD calendar and separately labelled official schedules | Stale or unknown event risk |
| Cross-market | Explicit exact broker-symbol configuration | Setup needed until symbols are configured; context is optional |
| Liquidity reversal | Completed-candle sweep/reclaim evidence | No confirmed sweep; no invented absorption |
| Volume/auction | Broker tick-proxy VWAP, participation and profile | Not executed market volume or genuine volume-at-price |
| Order flow | Labelled delta/CVD estimate and optional broker book capability | Genuine futures executed flow remains unavailable without a provider |
| Independent risk | Source, contract, event and cost review | A valid veto must remain effective |
| Postmortem | Frozen observations and later fixed-horizon labels | Waits for actual later contiguous bars; no fabricated fills |
| Ensemble | Versioned rule votes, disagreement and abstention | No publication until the existing proof passes |

“Evaluated” means a report was computed, not that it approves a trade. Optional
context and executed-flow limitations do not gain a directional vote just because
their card is visible. Rule implementations sharing price inputs are not proven
statistically independent.

## Verification record

- Initial backend pass: 231 tests. The later live run exposed the calibration
  timeout, so that result is not represented as final calibration verification.
- Frontend final unit run: **41 passed**; TypeScript/production build passed.
- Full Playwright run: **147 passed** across desktop, tablet and mobile. A final
  affected run after calibration-status presentation changes is recorded below.
- Live first-phase audit: **349.1 seconds, 85 HTTP checks, 17 observations,
  17 MATCH replays, zero audit errors**. One startup cycle timeout was separately
  observed in worker metrics and recovered; it motivated calibration isolation.
- After isolation, the first observed live cycle completed in **14.328 seconds**
  while calibration remained RUNNING independently, with no worker failures,
  pending jobs or history/collection read errors at that observation. This is a
  measured observation on this PC, not a general latency benchmark.
- Actual rebuilt app: 11 cards; no horizontal overflow at 375/768/1024/1440 pixels;
  evaluation-state text measured 12px. Sources and controls are navigable.
- Final backend full suite: **232 passed** in 172.95 seconds, including slow
  calibration, bounded retry, source isolation and replay regressions. One existing
  Starlette/AnyIO dependency deprecation warning remains.
- Final affected browser rerun: **9 passed** after the calibration-status changes,
  across desktop/tablet/mobile. Playwright also emitted environment color warnings
  and a slow-test-file notice; those are not failed assertions.
- The concurrent final live run subsequently recorded one transient worker failure
  with recovery and no failed durable job. Its exact cause was not retained after
  recovery, so calibration isolation is not represented as eliminating every
  possible stress delay. The audit completed **331.8 seconds, 120 HTTP checks,
  24 observations and 24 MATCH replays with zero audit errors**. Completed-M5
  anchors 08:45 and 08:50 PHT were reviewed at 08:50:05.477 and 08:55:01.220 PHT:
  approximately 5.5 and 1.2 seconds after their actual candle closes.
- Standalone restart after the heavy tests: **71.8 seconds, 35 HTTP checks,
  seven observations, seven MATCH replays, zero audit errors**. The live worker
  had zero failures/pending jobs/read errors, no current error, and calibration
  completed independently. One observed normal cycle was 2.281 seconds. The
  concurrent-stress failure remains explicitly distinct from this clean check.
- SQLite quick check `ok`, zero foreign-key violations. Every baseline row across
  eight signal/research/archive tables retained unchanged. Signal history still
  contains 26 manual snapshots and zero automatic publications. No thresholds
  were weakened to manufacture a positive outcome. Ruff and diff checks passed.
- The actual power endpoint retains the approved off-by-default preference;
  overnight idle-sleep protection requires the operator's explicit opt-in.

Artifacts (ignored by Git): `output/bot-resilience-2026-11-17/` holds the pre-rollout
SQLite backup, first/final live audit JSON and service logs. Browser evidence is
`output/playwright/bot-network-live-2026-11-17.png`. Do not publish local backups.

## Still requires real evidence or configuration

- Exact broker symbols for DXY/yield/oil/volatility must be chosen and validated in
  Sources & rules. No guessed symbols or free reference series were silently
  relabelled as executable broker prices.
- The current broker returns no book snapshot. Genuine executed futures flow and
  footprint data cannot be unlocked by deleting a software gate. A legitimate
  provider integration is still required; the tick proxy stays explicitly labelled.
- Broker-session schedule verification, complete costs, continuous forward
  observations and independently held-out validation remain incomplete.
- One recovered failure under concurrent load still needs stage-level profiling
  if it recurs. The standalone startup was clean; this is not a proof that all
  possible hardware/provider load conditions have been eliminated.
- This patch does not establish positive live expectancy or guarantee an entry,
  TP or SL on demand. Pending setups and proper NO_TRADE outcomes remain possible.
- A PC asleep, powered off, disconnected or running a closed app cannot monitor
  locally. Keep-awake does not override manual/lid sleep, and manual pause remains
  respected. A permanently blocked native provider call may still require restart;
  concurrent duplicate broker cycles are not launched to hide backpressure.

All changes are local and loaded into the running app. No commit, push, external
deployment or broker order was performed.
