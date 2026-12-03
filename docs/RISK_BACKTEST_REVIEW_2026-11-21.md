# Repeated backtesting and risk review — 21 November 2026

## Result

The backtest has measurable data-handling fixes and a new risk-stress diagnostic. **These changes do not establish profitable live signals or higher predictive accuracy.** No live strategy vote, publication threshold, broker account, or model was changed. The application remains signal-only.

Three identical runs used 32,714 completed MetaQuotes-Demo XAUUSD M5 candles, from 17 May 2026 23:35 UTC through the 20 November 2026 13:10 UTC bar. Each produced 9,187 standalone price-only trials. All three result fingerprints matched; runtimes were 72.375, 98.906 and 70.516 seconds. Repeats verify determinism, not three independent experiments.

- Input SHA256: `0f988c323df627f467ad26a5ebe50ef320f50e7eb795f12cc9995d73dfe63bee`
- Result SHA256: `27f0b3e44d855a1685bd1e607a4873c45cc2d4b253886ea8cccdc036a56ffd79`
- Machine-readable artifact: `output/risk-backtest-audit-2026-11-21.json` (local output, not committed).

After the final corrupt-archive guards, a fourth full-archive pass completed in 61.859 seconds with the same input and result hashes and all 10 sampled frozen replays still matching. Its artifact is `output/risk-backtest-audit-2026-11-21-final.json`.

The point-size scenario is 0.01, taken from a verified frozen LIVE quote observed at 20 November 13:15:05.237287 UTC. Applying it across the archive assumes a constant point size; historical contract specifications, commission, financing, slippage and fills remain unverified. Recorded entry-bar spreads are used where available. This is not net P&L.

## Bugs reproduced and fixed

1. Missing point metadata turned gross movement into zero and made every directional outcome appear flat. Gross points now remain null while observable price direction remains measurable.
2. Non-positive/non-finite point values were accepted; negative spreads could act as profit credits. These inputs now leave cost-based results unavailable, not fabricated.
3. Invalid archived OHLC could reach logarithmic volatility calculations and crash. Mixed naive/aware timestamps also crashed during sorting, and infinite volume passed the first validity guard. These inputs now return a data-invalid result before strategy/risk/calibration evaluation; unknown timezones are never guessed.
4. The backtest did not expose comparable drawdown, adverse-excursion, loss-streak or delay/wider-spread stress. A fixed, review-only risk report now supplies them with per-strategy non-overlap and chronological outcome-boundary exclusions.
5. The paper-validation UI said to wait for 30 labels while already showing 79/80. Its wording now distinguishes directional labels from TP/SL success and profitability; reaching a count alone does not establish either.

Focused regression tests were observed failing before implementation and passing afterward. No new dependencies or database schema changes were required.

## Standalone strategy findings

The risk report uses fixed six-M5-bar observations with 60/20/20 chronological partitions. The table shows **mean price movement in points after the stated spread scenario**, not account returns or TP/SL execution results. Values are descriptive and rounded; the JSON retains precision and all scenarios.

| Strategy | Validation observations | Validation, recorded spread | Held-out observations | Held-out, recorded spread | Held-out, double spread + 10 points |
|---|---:|---:|---:|---:|---:|
| Price structure baseline | 268 | +20.65 | 272 | -54.38 | -79.17 |
| ICT liquidity reversal | 414 | +10.22 | 439 | -6.16 | -31.03 |
| Momentum continuation | 201 | +62.92 | 179 | -55.05 | -79.89 |
| M5 trend pullback | 361 | +2.51 | 382 | +59.41 | +34.60 |
| Liquidity-sweep proxy | 161 | -88.34 | 176 | +67.64 | +43.20 |
| Opening-range breakout | 389 | -22.30 | 371 | -34.78 | -58.99 |

Important interpretations:

- The pullback row's positive held-out result is not stable evidence: its training mean was -40.66 points, and validation falls from +2.51 to -20.24 under double spread plus 10 points. A one-bar delay plus double spread produces -24.58 in validation.
- The sweep proxy is positive in the held-out segment but negative in training and validation. Selecting it after seeing those outcomes would be retrospective selection, not independent confirmation.
- None of these six active rows was positive in both validation and held-out under the double-spread-plus-10-points scenario. This is a robustness warning, not a tuned live rejection threshold.
- In that held-out stress scenario, baseline drawdown reached 29,420 points across the selected sequential observations, with nine consecutive adverse observations. Pullback drawdown was 10,833 points with seven. These are point-path diagnostics, not account-equity drawdown.
- Maximum held-out adverse movement was 33.16 price units for the baseline and 33.59 for pullback. Descriptive tail statistics are not a recommendation for stop placement.
- VWAP/tick-proxy momentum, volume-profile auction and futures-flow confirmation produced no trials in this archive. Empty rows are unavailable evidence, not zero-return successes. Genuine entitled futures flow remains explicitly unavailable.
- Non-overlap is enforced within a strategy, not across strategies. Different strategies share this market history; their observations must not be added together as independent proof.

## Full bot-policy checks, separate from strategy rows

All 10 most recent sampled frozen full-policy snapshots replayed with `MATCH`, with no changed decision fields. This confirms deterministic replay for that sample, not trading effectiveness or continuous uptime.

Read-only evaluation used 30,083 same-broker completed M1 candles and kept policy versions separate:

| Policy | Frozen reviews | Eligible setups | 15-minute labelled clusters | 60-minute labelled clusters | 240-minute labelled clusters |
|---|---:|---:|---:|---:|---:|
| v10 resilient inputs | 114 | 7 | 3 | 2 | 1 |
| v9 observable quality | 77 | 6 | 3 | 2 | 1 |
| v8 replay inputs | 55 | 0 | 0 | 0 | 0 |

The current v10 one-hour sample contains one `SL_TOUCHED` and one `TP2_TOUCHED`; five overlapping eligible setups were excluded. Its 15-minute sample contains one horizon-ended, one SL and one TP2 observation. The four-hour sample has only one cluster, labelled SL. These horizon samples overlap each other and are not additional independent trials. There are zero prospectively reserved labels in these samples, no stored probability forecasts and no established calibrated confidence.

Positive fixed-horizon close movement must not be called TP/SL profit: price can touch SL first and later recover before the horizon ends. The existing audit deliberately reports price barriers separately from fixed-horizon movement. Promotion remains `NOT_APPROVED`.

## App integration and verification

The running application completed one normal 6,000-candle backtest through the Validation button: run `0b0102f9ea154bc597d105c4df68dfde`, 1,705 price-only trials. It persisted `m5-fixed-risk-stress-v1`. With point metadata unavailable during closed-market clock calibration, gross/cost figures stayed null while the risk panel retained price excursions (baseline held-out adverse movement: 32.12 price units).

Verification:

- Final backend full suite: 544 passed in 185.12 seconds; one existing Starlette/AnyIO deprecation warning.
- Frontend unit suite: 102 passed; production TypeScript/Vite build passed.
- Final targeted Chromium desktop/tablet/mobile suite: 9 passed in 45.8 seconds, covering the risk panel, withheld-to-confirmed levels and closed-feed chart recovery. The actual panel fitted 375/768/1024/1440px without horizontal page overflow; the mobile table scrolls locally. Strategy/period changes updated the observations. Screenshots: `output/playwright/risk-panel-{375,768,1024,1440}.png`.
- CLI subprocess regression verifies repeated hashes and an unchanged source database in a temporary fixture.
- Repeated archive CLI uses SQLite read-only mode and writes only its requested JSON artifact. The normal UI action appends a real backtest summary, not a synthetic signal.

## How to repeat safely

From the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/risk-backtest-audit.py --broker MetaQuotes-Demo --symbol XAUUSD --limit 50000 --repeats 3 --output output/risk-backtest-audit.json
```

In the UI: **Validation → Run backtest → Risk stress analysis**. Select a strategy and period. Missing cost data displays **Unavailable**, never a manufactured zero. The full-archive calibration remains a separate control.

Do not repeatedly select thresholds against this already-inspected held-out segment. The next meaningful accuracy evidence must come from timestamp-correct prospective predictions and new outcomes, with complete relevant costs and enough separate exposures. Additional backtest passes alone cannot supply that.

Chronological separation follows the ordering principle in [scikit-learn's TimeSeriesSplit documentation](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html). The no-retrospective-promotion rule is motivated by the selection/overfitting risks discussed in [The Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf). These sources support the testing method, not the effectiveness of these XAUUSD strategies.

## Still unresolved / not claimed

Market reopening and long unattended reliability were not tested while the market was closed. Final HTTP readiness was true, but the actual quote remained `SOURCE_ERROR / BROKER_CLOCK_CALIBRATION_PENDING` with null bid/ask; this patch does not claim market-data readiness or bypass that gate. Net profitability, live accuracy, probability calibration and stronger future confidence are not established. Complete historical quote/calendar/context reconstruction and genuine futures flow remain unavailable in parts of the archive. Earlier authorization, job-lifecycle and concurrency audit findings are not resolved by this scoped risk-diagnostics patch. No live orders, fake automatic signals, policy promotion, account changes, commits or GitHub push were performed.
