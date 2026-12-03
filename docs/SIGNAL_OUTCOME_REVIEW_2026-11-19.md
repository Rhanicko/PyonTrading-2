# Signal history and outcome review — 2026-11-19 PHT

## Result

Reviewed all **32 saved history records** available during this task: **six
automatic WATCH_SHORT publications** and **26 on-demand reviews** (22 NO_TRADE,
four WATCH_SHORT). An on-demand review or NO_TRADE is not a failed automatic
signal. Historical watch expiry is not an executed trade outcome.

The six publications' existing 12-M5-close labels were **two favorable / four
adverse**. That comparison previously supplied no TP/SL path evidence. The UI
also marked every old watch expired after its five-minute review, regardless of
what prices did later. Those two different concepts were easily confused.

## Actual source-backed observations

Source: immutable MT5 archive, **MetaQuotes-Demo / exact XAUUSD**, completed M1
bars. Each signal has 59/59 eligible one-minute bars in its fixed one-hour
observation. The first partial publication minute is excluded (53–58 whole
seconds remaining, depending on the publication time). Consequently, “first”
below means **first observed in eligible bars**, not guaranteed first tick since
publication. Times are PHT bar-close bounds, not exact touch or fill times.

| Published Nov 18 PHT | Entry reference | Stop reference | TP1 / TP2 references | Observed path |
| --- | ---: | ---: | ---: | --- |
| 19:50:02 | 3761.71 | 3765.48 | 3757.94 / 3754.17 | SL by 20:01; TP1/TP2 later by 20:38/20:39 |
| 19:55:01 | 3761.35 | 3765.10 | 3757.60 / 3753.86 | SL by 20:01; TP1/TP2 later by 20:38/20:39 |
| 20:45:06 | 3751.18 | 3755.60 | 3746.76 / 3742.35 | TP1 by 20:51, then SL by 21:04; no TP2 observed |
| 20:50:02 | 3747.99 | 3752.61 | 3743.37 / 3738.75 | TP1 by 20:57, then SL by 21:02; no TP2 observed |
| 20:55:03 | 3745.90 | 3750.39 | 3741.41 / 3736.93 | SL by 21:02; no targets observed |
| 21:00:02 | 3746.13 | 3750.61 | 3741.65 / 3737.17 | SL by 21:02; no targets or entry range observed in eligible bars |

Aggregate: **four SL-first observations, two TP1-then-SL observations**. All six
are one connected overlapping same-direction one-hour evidence cluster. They
are not six independent demonstrations of effectiveness. A later target does
not reverse an earlier stop observation. No executed entry, win rate or P&L is
established by this table.

## Implemented patch

- Added a versioned `price-level-observation-v1` service shared by the typed
  History API and the postmortem observer's UI feedback. Original frozen signal
  payloads, fingerprints, rules and decisions remain untouched.
- Separate **review expiry** from a **fixed one-hour research observation**.
  This horizon matches the existing follow-up comparison, not a recommended
  holding duration or extension of entry validity.
- Record observed entry-range, TP1, TP2 and stop thresholds with bar-close time
  bounds. Distinguish TP1, TP2, stop-first, TP1-then-stop, same-bar uncertainty,
  no barrier by horizon end, pending evidence, gaps and unavailable inputs.
- Prefer complete M1 coverage; fall back to M5 if M1 is incomplete. Only fully
  post-publication completed bars closing no later than the observation time
  qualify. Exclude partial publication candles, forming/future bars, malformed
  OHLC and missing source identity. Never fill missing price history.
- Same-bar TP/SL ordering is uncertain. Missing bars prevent a definitive
  aggregate outcome even when individual observed thresholds can be displayed.
- Add favorable/adverse full-window price excursions in units of the frozen
  entry-to-stop distance. These are descriptive price distances, **not returns**
  or movement before a hypothetical trade exit.
- Add outcome filters, evidence details, source-scoped older-history pagination,
  retry without clearing the current page, and a previous-broker response guard.
  Latest History uses the existing five-second refresh; older pages are labelled
  snapshots. New observations depend on completed M1/M5 availability, not tick-
  by-tick executions. Notifications retain the existing new-signal behavior.
- Postmortem details show the same six-signal/four-stop/two-TP1-then-stop summary
  and overlap warning. This is live audit feedback, not autonomous model training
  or a new directional vote. Frozen research replay remains unchanged.
- Corrected legacy flex rules that squeezed outcome details into narrow columns,
  prevented prices breaking across lines, and used larger two-column cards with
  readable level grids. Main chart layout was not redesigned for this task.

## What the evidence supports improving next

1. Evaluate entry timing and regime/reversal sensitivity chronologically. The
   latest four short watches encountered strong adverse movement in the next
   hour, while the earlier two reached targets only after stops were observed.
   Merely counting later target touches would conceal that behavior.
2. Evaluate first-target and second-target behavior separately. Two watches
   reached TP1 but not TP2 before a stop observation; a generic favorable-close
   label cannot describe that path.
3. Group overlapping watches before estimating uncertainty or comparing models.
   Six publications from one connected episode are far too little independent
   evidence for parameter fitting, calibrated probability or promotion.
4. Preserve untouched future evaluation data and complete costs. No stop
   widening, gate loosening, retrospective level changes or policy promotion was
   applied to make these six results look better. This patch improves the
   measurement/feedback layer; improved signal profitability is **not proven**.

## Verification

- Full backend: **319 passed**, one existing Starlette/AnyIO deprecation warning.
- Full frontend: **64 passed**; TypeScript and production build passed.
- Affected existing Playwright suite: **12 passed**, across desktop Chromium,
  tablet Chrome and mobile Chrome. This is scoped browser regression coverage,
  not a rerun of every browser test in the repository.
- Actual running service returned all 32 saved records and the six expected
  source-specific outcomes. Live UI filters and postmortem summary agreed.
- Final production UI inspected at **375, 768, 1024 and 1440px**: no horizontal
  overflow, outcome panels use grid, prices do not wrap. Local screenshots under
  `output/playwright/signal-history-*.png`.
- Browser-only controlled TP2, ambiguity, missing data, pagination failure/retry,
  older/latest navigation and previous-broker response checks passed. Fixtures
  were never written to the database or broker; real history restored afterward.
- Fresh production browser session had no console errors before the intentional
  pagination-error fixture. An earlier favicon request failed transiently while
  assets were being rebuilt; not reproduced after the final build/reload.
- Two local archive calculations took **85ms / 38ms**; a later HTTP history read
  took **524ms**. A read during simultaneous builds/browser tests took **5.1s**;
  these are observations on this PC, not an uptime/latency guarantee.
- Ruff and diff whitespace checks passed. SQLite `quick_check` OK; all 32 saved
  IDs and fingerprints remained distinct. No schema migration or historical
  evidence rewrite; no order execution. Local service restarted once, MT5 and
  account settings untouched. No commit, push or deployment.

## Sources and limits

MetaQuotes distinguishes real ticks from OHLC/generated-tick testing. Candle
ranges cannot reconstruct actual tick order, spread-side fills or trading costs:
[Real and Generated Ticks](https://www.metatrader5.com/en/terminal/help/algotrading/tick_generation),
[Testing Features](https://www.metatrader5.com/en/terminal/help/algotrading/testing_features).
This implementation deliberately uses observed candle thresholds rather than
inventing a trade path. Bid/ask execution-side accuracy, complete costs and
profitable future signals remain unverified. Signal-only; no broker orders.
