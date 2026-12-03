# Intelligent signal analyst blueprint review — 22 November 2026 PHT

## Scope and outcome

All four pages of `Intelligent_Signal_Analyst_Bot_Blueprint.pdf` were read and
visually inspected. The PDF is a proposed architecture, not evidence that the
proposed models improve XAUUSD returns. Its sample BTC probability, allocation
and latency values are illustrative and were not copied into this application.

This patch implements three compatible foundations: a repaired tick-activity
baseline, buffered chronological candidate validation, and shadow-only feature
drift diagnostics. It does **not** implement the entire eight-week blueprint.
The application remains XAUUSD signal/research only, with no orders, position
sizing, automatic model promotion or invented win probabilities.

## Implemented changes

### 1. Repair the starved VWAP participation baseline

The previous historical rule received only 80 M5 price bars; live professional
research received 144. The same-UTC-time-of-day activity calculation requires at
least two earlier matching slots, so neither window could supply its baseline.

The new path supplies a separate bounded history of up to 864 completed M5 bars.
The MT5 request is 865 including the possible forming bar, in one recorded read.
Forming/future bars cannot enter the calculation. Duplicate timestamps, invalid
activity and missing timezone information make the separate baseline unavailable.
Less history remains explicitly insufficient; other price research is not forced
to wait for all 864 bars.

The original 80-bar historical / 144-bar professional price window, VWAP and
indicator calculations remain separate and unchanged. Tick activity is still a
broker proxy, not executed futures volume. The matching slot is UTC, not a
learned session/DST seasonality model.

- New live policy: `mtf-research-v11-activity-baseline`.
- New standalone rule: `vwap-tick-proxy-momentum-v2`.
- Frozen v8, v9 and v10 decisions retain their original input/window semantics.
- The three core ensemble rules, publication thresholds, and reference-level
  formulas were not relaxed to generate signals.

Policy-scoped experiment/model screens do not silently reuse v10 data as v11
training evidence. New-policy evidence must accumulate separately; historical
published signals and frozen decisions are retained.

### 2. Buffered, purged chronological candidate validation

The existing shadow candidate filter now requires label outcomes to end more
than 60 minutes before the next calibration/test partition starts. Outcomes
crossing that boundary are excluded. Labels must have ordered, timezone-aware
decision/outcome timestamps. Protected-period fitting exclusions are retained.

This is chronological 60/20/20 train/calibrate/test with an explicit pre-split
buffer, **not purged K-fold cross-validation**, and not proof that observations
are independent. The candidate model version is
`regularized-logistic-platt-v3-purged-gap`. Training transformations and PSI bins
are fitted on training only; held-out outcomes do not fit the model/calibrator.

The target is still positive one-hour closing movement after recorded spread,
not TP-first success or net profitability. The separate volatility experiment
was not changed by this split patch. Thin data continues to return
`INSUFFICIENT_DATA`, not a fitted probability.

### 3. Training-reference PSI diagnostics

The candidate report compares its training-reference feature distribution with
the chronological test distribution, using training-only quantile cutpoints.
Constant features receive a bounded training-derived envelope. Results include
per-feature PSI, maximum PSI, sample counts, and invalid/thin-data states.
Thirty observations per side is only a minimum reporting guard, not statistical
adequacy or proof of stability.

The blueprint's 0.25 cutoff is labelled an **unvalidated advisory heuristic**.
`SHIFT_DETECTED` requests investigation; it does not set a fictional P(win)=0,
change live votes, veto live publication, or promote a model. This is a
retrospective train/test diagnostic, not a continuously running prospective
live-drift detector. `live_probability` remains null.

Validation → Shadow research workbench → **Validation safeguards and feature
drift** shows these details in a collapsed section. Legacy reports without the
new optional fields still render.

## Complete blueprint disposition

| Blueprint recommendation | Disposition and boundary |
| --- | --- |
| Dollar/volume/information-driven bars | Deferred. Authentic trade prices and traded sizes are not connected. Broker tick counts must not be relabelled as traded dollars/volume. |
| Triple-barrier and meta-labeling | Existing source-backed entry/SL/TP touch assessment and separate expiry remain. No new cost-complete barrier-success meta-model was trained; the shadow candidate target remains one-hour close movement. |
| HMM/Bayesian regime routing | Existing deterministic regime context and review-only challenger remain. HMM fitting/learned weights deferred until enough chronological/prospective evidence exists. |
| L2/L3, OFI, VPIN, icebergs, genuine CVD | Unavailable. No entitled executed-trade/depth feed. Existing broker proxies stay labelled; no synthetic flow supplied. |
| NLP/FinBERT/LLM sentiment, alternative data | Existing source-labelled calendar/official-release confirmation remains. New NLP models deferred: licensing, point-in-time corpus, resources and incremental usefulness must be demonstrated. |
| Kafka/Redis event bus and QuestDB/Timescale | Not introduced. Existing background pipeline/frozen inputs are retained; replacing a local SQLite architecture without measured need would add operational dependencies. This is not a zero-tick-loss guarantee. |
| Event time vs ingestion time | Existing raw/normalized and observation/known-at timestamps retained; this patch does not establish raw tick completeness or full bitemporal trade storage. |
| Kalman/Z-score/GARCH | Deferred pending authenticated inputs, a specified target and comparative validation. No accuracy assumed from model complexity. |
| Weighted ensemble, XGBoost/LightGBM meta-model | Core deterministic ensemble unchanged. Existing disjoint shadow logistic calibration retained with stronger split separation. No automatic live promotion or conversion of agreement into a probability. |
| Half-Kelly sizing/allocation/execution-shaped fields | Excluded from this signal-only product. No broker order or position-management feature. |
| ATR exits | Existing deterministic indicative ATR stop/targets retained. They are research levels, not validated fills or a learned optimal exit policy. |
| PSI/Isolation Forest circuit breakers | Training-reference PSI diagnostic implemented, without a live veto. Isolation Forest and prospective drift circuit breaker deferred pending forward validation. Existing stale/spread/calendar/risk gates remain. |
| Purging and embargo | Implemented candidate label-end purging plus fixed one-hour pre-split buffer. Not a complete K-fold/embargo research framework. |
| Fees, spread and slippage in labels | Recorded-spread scenarios and existing stress diagnostics retained. Commission, actual fills, slippage and swaps remain unavailable; no cost-complete labels fabricated. |
| SHAP/incremental information gain | Existing recorded-vote ablation is descriptive and dependent. SHAP/incremental held-out information-gain study not implemented or established. |
| Brier/calibration and paper/forward evidence | Existing shadow Brier/baseline/reliability and prospective recording retained. No new valid prospective labels were manufactured from old outcomes. |
| 72-hour zero-missing-tick and <150ms targets | Not verified. This patch's unit/backtest checks do not establish either criterion. |

## Verification evidence

Regression tests cover separate history, unchanged price VWAP, future/forming
exclusion, duplicate/naive timestamp rejection, new input capture/replay and old
policy replay. Shadow tests cover label overlap/buffers, protected cutoffs,
training-only PSI bins, constant features, thin/non-finite input, and no live
probability authority. A frontend test checks the explanatory diagnostics.

Read-only repeatability audit:

```powershell
.\.venv\Scripts\python.exe scripts/risk-backtest-audit.py --broker MetaQuotes-Demo --symbol XAUUSD --limit 6000 --repeats 2 --output output/blueprint-risk-audit-2026-11-22.json
```

The actual 6,000-bar sample covers 6 October–20 November 2026 (UTC). Both passes
produced identical result hashes and 2,059 price-only trials overall. VWAP v2
produced 367 directions / 354 completed 30-minute trials. Its aggregate movement
after recorded spread was **-2,870 points**, with missing commission/slippage;
this is not a net P&L. Fixing its previously unavailable calculation therefore
does **not** demonstrate a profitable edge. Runs took 39.359s and 32.047s on this
machine; repeating the same data adds no independent market evidence.

Evidence artifacts:

- `output/blueprint-risk-audit-2026-11-22.json`: immutable input/result hashes,
  per-strategy trials, costs and stress diagnostics, latest 10 frozen replays.
- `output/blueprint-evidence-2026-11-22.py` and matching JSON: read-only full
  frozen-policy audit, actual activity comparison and explicitly legacy-policy
  shadow diagnostic. This procedure is not imported by the app or saved into the
  live experiment/model/signal tables.
- `output/pdf/blueprint-review/page-1.png` through `page-4.png`: source-document
  visual inspection, not an edited blueprint.

All 246 frozen decisions replayed MATCH: 55 v8, 77 v9 and 114 v10. On the latest
actual archived M5 bar, the separate-history activity ratio was
1.3241082410824108; the old 144-bar-only calculation remained unavailable, with
identical price VWAP. The legacy v10 diagnostic still had only two usable
one-hour candidate labels and no fitted model/probability; it is explicitly not
v11 or prospective evidence. SQLite `quick_check` returned `ok`.

Frontend: 103 unit tests passed, typecheck/production build passed. The new
collapsed/expanded safeguard details rendered at 375/768/1024/1440px without
horizontal page overflow; screenshot inspection and browser page/console error
checks passed. This used a browser-only intercepted GET carrying the actual
read-only legacy diagnostic, not a saved experiment or test signal. Screenshots:
`output/playwright/blueprint-{width}.png`. No provider/account/order requests
were added. The browser fixture was removed and the session closed afterward.

Final backend suite: **555 passed**, zero failures, in 379.77s. The JUnit export
reported 72 warnings: one existing Starlette/AnyIO deprecation plus 71
`record_property` / default xunit2 compatibility warnings, not failing product
checks. Future JUnit runs can use `-o junit_family=legacy` for these existing
test properties. Result artifact: `output/blueprint-backend-tests-2026-11-22.xml`.
Ruff, pip dependency check and Git whitespace checks passed.

One local backend restart was performed only after verifying the listener and
parent command/executable belonged to this repository. Actual browser/GET checks
confirm policy `mtf-research-v11-activity-baseline`, 11 analyst reports, HTTP 200
and `ready=true`; the served main asset is `index-ClH27MHo.js`. MT5/account/power
settings were not changed. The real quote remains `SOURCE_ERROR` with
`BROKER_CLOCK_CALIBRATION_PENDING`, null bid/ask and no reference levels. This
patch therefore has **not** verified real-time market operation or feed recovery.
SQLite remains valid, and the automatic XAUUSD journal retains 10 records; no
test signals were inserted. No commits, pushes or deployment were performed.

## Remaining requirements and practical next step

Collect authentic v11 frozen observations and outcomes before interpreting its
accuracy, and evaluate different sessions/regimes with complete cost assumptions.
Keep old results identifiable by policy/version. Do not fit a large model or
lower source/risk gates merely because the new policy initially has few labels.

Real feed recovery at market reopening, long unattended reliability, net
profitability, calibrated live success probability and the deferred blueprint
components remain unestablished. Existing separately documented authorization,
job-persistence and concurrent-load audit gaps are outside this scoped patch.

## Method references

- [scikit-learn TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html): ordered splits and an explicit gap; not a claim of purged K-fold or trading performance.
- [mlfinpy financial data structures](https://github.com/baobach/mlfinpy/blob/main/docs/FinancialDataStructure.rst): authentic trade price/size prerequisites for volume/dollar bars.
- [Minitab PSI interpretation](https://support.minitab.com/en-us/model-ops/monitor-deployed-models/details-about-the-population-stability-index-psi/): distribution-shift monitoring needs investigation; it is not a win probability.
