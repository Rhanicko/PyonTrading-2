# System capability and signal-effectiveness test — 19 November 2026

## Bottom line

The system can generate, qualify, persist and deliver long and short research
signals when evidence satisfies its existing rules. It can also withhold unsafe
setups and report TP/SL threshold observations without inventing fills. This is
verified capability, **not verified profitability**.

This pass added a reusable Python integration audit, not new trading logic.
Production thresholds, model settings, providers, accounts and frozen evidence
were not changed. No orders, broker-order simulation, commit or push occurred.

## 1. Synthetic end-to-end audit

`backend/tests/test_signal_capabilities.py`: **33 scenarios passed**.
Only the source adapter, calendar and clock are synthetic. The real coordinator,
all 11 observer calculations, proof checks, pipeline job, SQLite persistence,
replay and typed FastAPI history endpoint execute normally. Proof results were
not mocked or forced to ELIGIBLE.

The fixtures use the broker name `SYNTHETIC_CAPABILITY_TEST_ONLY`, temporary
databases and an in-process API client. They never connect to MT5 or localhost's
live database. The archive test uses the engine's MT5 storage-source contract
inside that isolated database; a different source is explicitly rejected.

### Publication scenarios

| Input scenario | Expected and observed publication |
| --- | --- |
| Aligned bullish evidence | One WATCH_LONG with entry, SL, TP1 and TP2 |
| Aligned bearish evidence | One WATCH_SHORT with entry, SL, TP1 and TP2 |
| Missing optional M1 timing, higher timeframes aligned | One eligible long signal; missing optional timing does not block otherwise qualified evidence |
| Opposing H1, opposing D1, or missing D1 | Withheld |
| Stale tick | Withheld |
| Excessive spread or reported/actual spread mismatch | Withheld |
| Missing calendar or imminent high-impact USD event | Withheld |
| Gap in completed M5 evidence | Withheld |
| Emergency stop or paused research | Withheld |

All 14 publication profiles produced 11 reports with the same decision ID and a
full replay MATCH. Eleven profiles withheld; three published.

### History/outcome scenarios

Nine paths tested in **both directions**, each beginning with a newly generated
eligible signal: no threshold touch, TP1, TP2, SL before later targets,
TP1 then SL, same-bar SL/target ambiguity, TP1 followed by same-bar ambiguity,
missing data, and an unsupported archive source.

All 18 passed. Each verified one history row despite a repeated publication
attempt, identical saved/returned levels, initially awaiting evidence, expired
review state independent of the one-hour outcome, correct coverage, and no
history leakage after changing to a different synthetic broker. Outcomes are
price-threshold observations, **not fills, executable trades, wins or P&L**.

A separate seeded test covered **250 mirrored price paths / 500 directional
classifications**, plus 250 future/forming-data contamination checks. Long and
short outcomes remained symmetric; future/forming bars could not alter results.
These generated paths are not a market-performance sample.

### Cleanup and harness issues encountered

- **21 synthetic signal rows** were created across the final 32 temporary
  databases. Every database was removed; the 33rd scenario uses memory only.
- The first harness run used the wrong calendar field names and an archive
  source outside the engine's MT5 contract. Correcting the fixtures resolved
  these failures; the wrong-source case is now a deliberate rejection test.
- Windows initially blocked temporary-file deletion because SQLite connections
  survived their transaction blocks until garbage collection. The test fixture
  explicitly collects unreachable connections before cleanup. Fourteen leftover
  databases from that initial run were verified as synthetic-only, then deleted
  non-recursively. Fixtures can regenerate them; no real signal was deleted.
- Reports, XML results and test definitions remain as evidence, not active signals.

## 2. Full regression verification

- Full backend: **372 passed** on the final XML-format-compatible rerun,
  with one Starlette/AnyIO dependency deprecation warning. The earlier complete
  run also passed but emitted 33 JUnit property-format warnings; the final run
  uses the correct `xunit1` export format and removes those reporting warnings.
- Frontend: **71 unit tests passed**, TypeScript/Vite production build passed.
- Ruff and Git whitespace checks passed.
- Complete existing browser suite: **147/147 passed in 8.9 minutes**.

Browser projects are desktop Chromium (1440px), tablet Chrome (768px), and mobile
Chrome (390px). Existing tests cover asynchronous source changes, stale/disconnected
states, top-down updates, worker controls, operator-token failures, optional
providers, research history/alerts, validation, HFM connection presentation,
account-funds UI, calendar failure, chart controls and responsive behavior.
HFM/provider behavior in those browser cases is controlled fixture coverage,
not proof of a real HFM account connection or licensed-data availability.

## 3. Real local service and database

At approximately **08:44 PHT**, four read-only concurrent HTTP rounds showed:

- Ready and market-data-live true; source timestamps advanced from
  `00:44:34Z` to `00:44:42Z`; tick ages **0.16–0.65s**.
- Worker RUNNING, no last error; all 11 reports shared a nonempty decision ID.
- Two simultaneous real WebSocket clients each received increasing sequences,
  quotes and bar updates. SQLite quick_check was ok; all six saved automatic
  signals had replay evidence.
- Quote round trips **18–347ms**, pipeline **356–577ms**, history **362–575ms**,
  research **479–776ms**, in this short sample under test load. Not a latency SLA.

A separate **62.8-second** live intelligence check made 30 GET requests across
six observations: 11 aligned reports and replay MATCH each time, LIVE market,
zero recorded errors. Maximum measured HTTP round trip was 1719ms.

The historical probe's frozen database snapshot contained **57** current-policy
decision records: **8 candidates, 6 top-down confirmed, 6 eligible, 6 published,
0 publication anomalies**. Thus this sample does not support a universal
publication dead end. Most rejections had multiple blockers; missing levels,
completed-close trigger, top-down confirmation and rule agreement dominated.
Snapshot scope is the latest up-to-1000 same-broker current-policy decisions,
not every legacy record or a future guarantee.

Current review was still withheld during the probe. No newly eligible live
signal was witnessed in this bounded observation window. Synthetic markers in
live history: **zero**.

Final database check: **32 real history rows / six automatic signals** remained;
the automatic signal-ID/payload SHA-256 digest matched the pre-backtest snapshot.
No synthetic test marker was present. Temporary capability/resource-test
directories were checked separately for cleanup.

## 4. Historical effectiveness check

Read-only snapshot: **32,299 completed M5 bars**, MetaQuotes-Demo / XAUUSD,
`2026-05-17T23:35Z` through `2026-11-19T00:40Z`. Full chronological 60/20/20
diagnostic took 108 seconds. Holding horizon selected on training data only;
three expanding validation folds precede the final held-out segment.
No prospective reservation existed for this source/policy snapshot; none was
created or consumed by this test.

The following are **spread-adjusted points**, not dollars or account P&L.
Commission, slippage, financing and executable tick-side fills are unverified.
These candidate-rule close-horizon trials are not a replay of the complete live
multi-timeframe publication policy or its ATR TP/SL outcomes. The held-out
history has been inspected before; repeating it is diagnostic, not fresh
independent out-of-sample evidence.

| Candidate rule | Selected M5 hold bars | Validation observations | Validation points | Held-out observations | Held-out points |
| --- | ---: | ---: | ---: | ---: | ---: |
| Price structure baseline | 6 | 267 | +4,061 | 263 | -15,392 |
| ICT liquidity reversal | 6 | 408 | +2,379 | 432 | +2,334 |
| Momentum continuation | 6 | 200 | +12,075 | 175 | -13,549 |
| M5 trend pullback | 9 | 280 | -15,719 | 288 | +8,603 |
| Liquidity sweep proxy | 3 | 161 | -6,680 | 186 | -2,622 |
| Opening range breakout | 9 | 220 | -28,956 | 213 | -6,561 |

VWAP tick-proxy momentum, volume-profile proxy auction, and futures order-flow
confirmation had insufficient eligible observations/source evidence; no result
was fabricated for them. All candidates remain REVIEW_REQUIRED or
INSUFFICIENT_DATA; no model was promoted.

### The positive candidate's edge is fragile

ICT liquidity reversal was positive in both later chronological segments, but
its training result was **-14,751 points**. Validation profit factor was about
**1.018**, held-out about **1.021**, and held-out spread-adjusted expectancy was
only **5.40 points per observation**. This is not strong profitability evidence.

Hypothetical additional-cost stress (not an estimate of actual broker fees):

| Extra points per observation | Validation remaining points | Held-out remaining points |
| --- | ---: | ---: |
| 0 | +2,379 | +2,334 |
| 5 | +339 | +174 |
| 6 | -69 | -258 |
| 10 | -1,701 | -1,986 |
| 20 | -5,781 | -6,306 |

At the observed point size of 0.01, six points means a 0.06 price-unit extra
cost per observation, **not a dollar P&L assumption**. No funding/size assumption
was applied. Choosing this candidate now because its held-out result looks best
would itself create selection bias; no automatic selection was made.

## 5. Findings and next improvements, in priority order

1. **Measure complete costs before claiming an edge.** The only candidate positive
   in both later segments loses that sign under six extra hypothetical points.
   Add source-backed commission/slippage/financing inputs and pessimistic cost
   stress before any promotion. Keep unknown costs visibly unknown.
2. **Use a new prospective validation window.** Freeze a new policy/version and
   future observation period before looking at its results. Compare full-policy
   publications with matched baselines across sessions/regimes. Existing six
   overlapping live watches cannot establish a calibrated success probability.
3. **Close SQLite connections deterministically.** A focused diagnostic calling
   the real `read_operations_status()` reproduced blocked immediate Windows
   file deletion in **10/10** temporary databases; all released after collection.
   SQLite's transaction context commits/rolls back but does not close. This is a
   reproducible resource-lifetime concern, not proof of an unbounded leak or a
   measured live latency regression. Explicit closure and a sustained-load
   handle-count test are recommended; production storage was not changed here.
4. **Do not treat agreement as independent confidence.** The recorded snapshot's
   joint directional votes agreed 3/3, 4/4 and 7/7 times for the three rule pairs.
   Those tiny, correlated samples are not independent confirmations or a win
   probability. Track independent evidence families and prospective calibration.
5. **Keep unavailable sources honest.** Licensed futures flow and missing
   cross-market inputs were not made healthy by test data. Evaluate their
   incremental value with real licensed/configured evidence, not substitute OHLC
   proxies labelled as actual flow. The eleven bots are coordinated deterministic
   research observers, not eleven independently trained agents.

This was not an overnight soak, proof of recovery from an actual native MT5 hang,
real account-switch test, or order-execution validation. Power, network and
provider outages remain external dependencies.

## Evidence and reproduction

From `backend`:

```powershell
../.venv/Scripts/python.exe -m pytest -q tests/test_signal_capabilities.py -o junit_family=xunit1 --junitxml=../output/capability-scenarios.xml
../.venv/Scripts/python.exe -m pytest -q -o junit_family=xunit1 --junitxml=../output/capability-full-backend.xml
../.venv/Scripts/python.exe -m ruff check app tests
```

From `frontend`: `npm.cmd test -- --maxWorkers=1`, `npm.cmd run build`,
`npx.cmd playwright test --workers=1 --reporter=line`.

Detailed diagnostic artifacts (ignored `output/`):
`capability-scenarios.xml`, `capability-full-backend.xml`,
`capability-historical-results.json`, `capability-live-intelligence.json`,
`historical-capability-probe.py`, `capability-storage-lifetime.py`.
