# Extended signal backtesting — 21 November 2026

## Bottom line

The system did publish historical signals, but the extended tests still do not establish a dependable profitable edge. This study found a concrete VWAP/activity history-window blockage. No application logic, trading rules, model weights, settings, source data or published history was changed.

New work completed:

- Four fixed holding periods: 15, 30, 45 and 60 minutes, across nine catalog rows (six produced trials).
- Chronological training/validation/held-out comparisons, with recorded spread and double spread plus 10 points.
- Session, direction and month breakdowns; a separate session-candidate delay/uncertainty check.
- All 246 frozen bot decisions replayed: **246 MATCH**, zero mismatches/unavailable replays.
- All 10 automatically published signals checked against completed M1 candles at 15-minute, one-hour and four-hour horizons.
- 62 relevant regression tests passed in two runs (51 + 11); one existing Starlette/AnyIO deprecation warning. SQLite `quick_check` returned `ok`. This was not a new full-system/browser-suite run.

## Dataset and test boundary

Source: exact `MetaQuotes-Demo / XAUUSD`, 32,714 completed M5 candles and 30,083 completed M1 candles. M5 ends at the 20 November 13:10 UTC bar; there is no newer archived M5 period to add. Older daily candles cannot substitute for missing older M5 data.

| Partition | Candles | UTC interval |
|---|---:|---|
| Training | 19,628 | 17 May 23:35 – 28 August 14:30 |
| Validation | 6,543 | 28 August 14:30 – 2 October 11:15 |
| Held-out segment | 6,543 | 2 October 11:15 – 20 November 13:15 |

The input fingerprint matches the earlier study: `0f988c323df627f467ad26a5ebe50ef320f50e7eb795f12cc9995d73dfe63bee`. This archive was already inspected; its last segment is **not a fresh untouched holdout**. More scenarios on the same history do not create more independent evidence.

Point size 0.01 comes from a verified frozen LIVE quote and is assumed constant for the cost scenarios. Historical contract changes, commission, slippage, financing, actual bid/ask fills and tick ordering remain unverified. Results below are broker **points of price movement**, not dollars, account returns or executable trade P&L. All price inputs are completed source candles; trials crossing M5 gaps or chronological split boundaries are excluded from metrics.

## 1. Results of the 10 actually published signals

These are the original frozen levels, **not new signals or current trading instructions**. Times are PHT (UTC+8), dates in November 2026. Every record is `WATCH_SHORT`.

| Published PHT | Entry | SL | TP1 | TP2 | One-hour observed outcome |
|---|---:|---:|---:|---:|---|
| 18 Nov 19:50:02 | 3,761.71 | 3,765.48 | 3,757.94 | 3,754.17 | SL first |
| 18 Nov 19:55:01 | 3,761.35 | 3,765.10 | 3,757.60 | 3,753.86 | SL first |
| 18 Nov 20:45:06 | 3,751.18 | 3,755.60 | 3,746.76 | 3,742.35 | TP1, then SL |
| 18 Nov 20:50:02 | 3,747.99 | 3,752.61 | 3,743.37 | 3,738.75 | TP1, then SL |
| 18 Nov 20:55:03 | 3,745.90 | 3,750.39 | 3,741.41 | 3,736.93 | SL first |
| 18 Nov 21:00:02 | 3,746.13 | 3,750.61 | 3,741.65 | 3,737.17 | SL first |
| 19 Nov 22:55:03 | 3,704.87 | 3,710.75 | 3,698.99 | 3,693.11 | SL first |
| 19 Nov 23:15:03 | 3,702.78 | 3,708.80 | 3,696.76 | 3,690.75 | TP2 before SL |
| 19 Nov 23:20:04 | 3,698.27 | 3,704.27 | 3,692.27 | 3,686.28 | TP2 before SL |
| 19 Nov 23:25:05 | 3,696.21 | 3,702.11 | 3,690.31 | 3,684.40 | TP2 before SL |

| Observed price outcome | 15-minute horizon | One-hour horizon | Four-hour horizon |
|---|---:|---:|---:|
| TP2 before SL | 3 | 3 | 3 |
| SL before TP1 | 5 | 5 | 5 |
| TP1, then SL | 1 | 2 | 2 |
| TP1 only within horizon | 1 | 0 | 0 |

All ten review windows are expired. **Review expiry is not a failed price outcome**: a five-minute review can expire even though a later observation reaches TP2. TP1-then-SL is not automatically a winning or losing executed trade; no position management or fills are inferred.

Coverage was 14/14, 59/59 and 239/239 eligible M1 bars for each signal at the respective horizons. The partially elapsed publication minute is excluded. Therefore these are first-observed barriers in fully post-publication completed bars, not proof of the first tick-level barrier across the entire window; the excluded prefix can conceal an earlier touch. Candle touches are not fills.

### Overlap matters

These ten signals are not ten independent trading experiments. Three TP2 records are consecutive short watches during the same move.

- The existing rolling/connected one-hour episode interpretation groups them into two broader episodes.
- A stricter fixed-horizon audit retaining the earliest published observation and skipping overlapping one-hour windows retains three representatives: two SL-first, one TP1-then-SL; seven records are excluded.
- At 15 minutes the same greedy procedure retains five observations; at four hours it retains two.

These are different descriptive grouping conventions, not competing win-rate estimates. The fixed-horizon procedure does not add a new observation immediately after an SL touch, and neither grouping establishes independence or actual order results.

The first six published records use v9 and the last four use v10. Do not combine their outcomes as validation of a single unchanged policy. No new automatic signals were published by this test.

## 2. Broader standalone strategy results

The historical strategy evaluator identified 9,438 directions before future-coverage and overlap exclusions. It uses the existing bounded 80-bar price context and six-bar direction cooldown; this study changes only the observation horizon, not the original direction-generation rule.

| Holding period | Accepted scenario trials, before split-boundary exclusions | Split-boundary exclusions | Strategies positive in both validation and held-out, recorded spread | Same test, double spread + 10 points |
|---|---:|---:|---:|---:|
| 15 minutes | 9,253 | 1 | 0 of 6 | 0 of 6 |
| 30 minutes | 8,934 | 5 | 1 of 6 | 0 of 6 |
| 45 minutes | 6,838 | 6 | 0 of 6 | 0 of 6 |
| 60 minutes | 6,137 | 5 | 0 of 6 | 0 of 6 |

There are 31,162 accepted scenario trials before 17 boundary exclusions, not 31,162 distinct independent signals. The models and horizons reuse market exposure. The 30-minute count is lower than the earlier 9,187 raw trials because this study removes within-strategy overlaps before comparisons.

Only the 30-minute pullback row is positive in both validation and held-out with one recorded spread. Its validation mean falls from +2.51 to -20.24 points under the wider-cost scenario. Across all 24 nonempty strategy/horizon cases, none stays positive in both segments under that scenario.

### Holding periods selected using training data only

For each strategy, the existing training-total-spread-adjusted-points criterion selects a horizon from 15/30/45/60 minutes, requiring at least ten training trials. Selection can retain the least-negative training candidate; selection is not approval. All six choices remain research-only.

| Strategy | Selected minutes | Validation mean points | Held-out mean points | Held-out mean, double spread + 10 |
|---|---:|---:|---:|---:|
| Price structure baseline | 30 | +20.65 | -54.38 | -79.17 |
| ICT liquidity reversal | 30 | +10.22 | -6.16 | -31.03 |
| Momentum continuation | 30 | +62.92 | -55.05 | -79.89 |
| M5 trend pullback | 45 | -73.81 | +60.88 | +35.89 |
| Liquidity-sweep proxy | 15 | -41.84 | -21.69 | -46.20 |
| Opening-range breakout | 45 | -138.42 | +10.76 | -13.44 |

No training-selected all-session row is positive in both later segments. A higher held-out result alone is not grounds to choose or promote it after seeing the answer.

## 3. Session and direction findings

Session grouping uses the backend's IANA-timezone-aware classifier at the decision close. These are analytical session conventions, not guaranteed broker exchange hours. All session/direction/month groups are in the JSON artifact, including negative and low-count groups.

Examples of instability:

- The baseline's held-out mean is -116.29 points in October versus +53.82 in November. A short recent window can hide the earlier deterioration.
- The training-selected 45-minute pullback is +195.75 points for held-out SHORT observations but -158.27 for LONG observations. This does not authorize a short-only filter selected after seeing the results.
- The 30-minute momentum row averages +148.95 during held-out London/New York overlap, but -327.77 in New York-only observations. Its best training-total session was New York-only, so choosing overlap afterward would be retrospective selection.

### A promising-looking subset failed deeper checks

For the 30-minute price-structure baseline, the best training-total session with at least 30 observations is London/New York overlap. This subset has positive recorded-spread means in training, validation and held-out. It warranted a separate **exploratory** delay and uncertainty test:

| Scenario | Validation observations / mean points | Held-out observations / mean points |
|---|---:|---:|
| Recorded spread | 42 / +26.95 | 57 / +63.14 |
| Double spread + 10 points | 42 / +7.38 | 57 / +40.98 |
| One M5 bar later, double spread | 42 / -121.69 | 57 / -41.93 |

The existing reproducible moving-block bootstrap (500 resamples) gives nominal 95% mean intervals:

- Recorded spread: validation -452.95 to +477.50 points; held-out -285.14 to +324.37.
- Double spread + 10: validation -472.55 to +458.00; held-out -306.79 to +302.19.

All these intervals include negative means. They are not adjusted for this study's multiple comparisons, do not establish independence and are not future win-probability intervals. This hypothesis was investigated after the archive had already been inspected. The delayed-entry result and wide uncertainty make promotion unjustified.

## 4. Confirmed VWAP/activity blockage and other gaps

The missing VWAP trials are not simply proof that the market offered no setups:

- `backtesting.py:evaluate_historical_signals` passes at most 80 bars to its volume/VWAP rule.
- `professional.py:_relative_activity` refuses fewer than 289 bars and additionally requires two prior bars at the same UTC time-of-day. On a continuous M5 series, two earlier days plus the current bar require 577 bars; 289 alone is not sufficient.
- The live research coordinator passes its 144-bar primary window into `professional_research`, so that path is also too short.
- Every one of the 246 frozen decisions has `volume_momentum.relative_activity_ratio = null`, basis `INSUFFICIENT_TIME_OF_DAY_BASELINE`, state `OBSERVING`.
- Direct checks on the actual archive returned unavailable baselines at 80, 144 and 324 bars. With 864 bars, the time-of-day ratio was measurable (1.324108...), confirming that the archive contains relevant data. That sample still remained OBSERVING under its other conditions; more history alone does not guarantee a signal.

Recommended next repair: supply a separately bounded, completed historical activity baseline while preserving the current price-context semantics and known-at cutoff; version the changed policy, add replay/parity tests and prospectively validate it. Do not lower the baseline requirement or retroactively rewrite these old records. **This reporting pass did not implement that strategy change.**

The volume-profile comparison and licensed-futures confirmation rows are also not active direction evaluators in the standalone replay. Genuine licensed futures flow remains unavailable by design; it must not be fabricated. The standalone price replay is therefore not proof that every research bot contributes to published signals.

The current v10 frozen-policy audit still has 114 reviews, seven eligible setups, and only two labelled one-hour exposure representatives (one SL, one TP2). This is a different set from the four actually published v10 signals: decision-time eligibility is not identical to publication. There are zero prospectively reserved labels in these samples and no established calibrated probability.

## Artifacts and reproducibility

Local generated artifacts (not a new product feature or Git publication):

- `output/extended-signal-study-2026-11-21.json`: all fixed horizons, training-selected rows, session/direction/month groups, historical levels/outcomes, full-policy audits and all 246 parity results. Main study runtime: 164.297 seconds.
- `output/overlap-uncertainty-study-2026-11-21.json`: the additional session-candidate delay and nominal block-uncertainty results.
- Matching local `.py` analysis procedures reproduce those artifacts using SQLite read-only connections and existing analysis functions. The uncertainty procedure checks that its input fingerprint still matches before comparing results.

No live orders, synthetic published signals, history cleanup, policy promotion, production configuration changes or backend restart were performed. Final HTTP readiness was true, but the actual quote was still `SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING`. Market reopening, real-time source recovery and net profitability were not verified by these historical tests.
