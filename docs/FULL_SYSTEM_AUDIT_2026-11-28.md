# PyonTrading 2 audit — 28 November 2026 PHT

## Scope and executive assessment

PyonTrading is a local, read-only market-research and signal workstation. It does not execute, manage or simulate broker orders; balance, position, fill and real-account trading tests are therefore not applicable. This audit does not establish signal profitability, calibrated confidence or production readiness. The current system is partially functional and requires further pre-production validation, especially independently collected forward evidence and complete execution-cost information.

The repository inventory contains 73 Python source files under `backend/app`, 47 TypeScript/TSX files under `frontend/src`, 73 backend test files and 31 frontend test files at the time of inventory. These are inventory counts, not a claim that every file was manually reviewed. The checked-out worktree already contained extensive user changes; none were reverted or deleted. The architecture map is in `docs/codebase/`.

## Historical diagnostic

`output/audit-20261128/risk-backtest.json` contains the reproducible source-labelled result. It used 30,000 archived completed MetaQuotes-Demo XAUUSD M5 candles, from 2026-06-08 07:10 UTC through the 2026-11-27 14:40 UTC candle open. Two identical replays produced the same digest; ten stored full-policy decisions matched their recorded replay. Repetition checks determinism, not independent market evidence. The point value 0.01 was taken from a later frozen quote and is an explicitly constant historical scenario, not proof of historical contract specifications.

This is a standalone fixed-horizon M5 price replay, not the entire live multi-timeframe, source and publication process. The win rate below is **gross direction wins divided by all completed hypothetical trials**. The points column subtracts recorded spread only; it is not currency P&L or net profit. The final column is the recorded-spread scenario's mean points per non-overlapping held-out observation. The archive has been inspected previously, so this is not a newly untouched holdout.

| Strategy | Trials | Gross wins | Gross losses | Gross win rate | Spread-adjusted points | Held-out observations | Held-out mean points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Price structure baseline | 1,180 | 576 | 604 | 48.81% | 17,218 | 249 | -59.91 |
| ICT liquidity reversal | 2,035 | 1,000 | 1,033 | 49.14% | -14,402 | 399 | -16.64 |
| Momentum continuation | 841 | 417 | 424 | 49.58% | -133 | 160 | -117.71 |
| M5 trend pullback | 1,753 | 879 | 874 | 50.14% | 8,385 | 355 | 106.51 |
| Liquidity sweep proxy | 785 | 380 | 405 | 48.41% | -20,297 | 158 | 33.51 |
| VWAP/tick proxy momentum | 1,938 | 952 | 985 | 49.12% | 9,736 | 378 | -9.29 |
| Opening-range breakout | 1,762 | 885 | 874 | 50.23% | 40,486 | 341 | 26.67 |
| Volume-profile proxy auction | 0 | — | — | — | unavailable | 0 | unavailable |
| Licensed futures-flow confirmation | 0 | — | — | — | unavailable | 0 | unavailable |

There were 10,294 total hypothetical trials before per-strategy overlap exclusion. Recorded-spread held-out drawdowns, in points rather than account equity, were respectively 22,285; 25,494; 22,798; 9,278; 7,949; 13,765; and 15,682 for the seven active rows. Commission, slippage, swap, tick-level order, fills, account size and dollar net P&L are unavailable. Profit factor, Sharpe, Sortino and actual TP/SL hit rates were not established by this replay. Sessions and market regimes were not exhaustively stratified. Different strategies may overlap in exposure. Do not select or promote a strategy solely from these figures.

### Separate full-archive chronological calibration

A separate read-only run used all 34,034 valid archived M5 bars from 2026-05-17 23:35 UTC through 2026-11-27 14:40 UTC, the same 0.01 constant-point scenario, the existing chronological 60/20/20 split and three expanding pre-holdout checks. Holding horizon was selected from training data only. No current-policy forward reservation was present in the inspected backup. The archive has been inspected before, so its last partition is not a newly untouched future sample. The structured summary is `output/audit-20261128/walk-forward-summary.json`.

| Strategy | Training-selected M5 bars | Validation trials | Validation mean points | Held-out trials | Held-out mean points | Held-out spread-only profit factor | Held-out drawdown points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Price structure baseline | 6 | 274 | -9.86 | 284 | -81.53 | 0.78 | 28,996 |
| ICT liquidity reversal | 6 | 434 | 6.41 | 451 | -20.04 | 0.93 | 25,494 |
| Momentum continuation | 6 | 207 | 18.66 | 179 | -110.78 | 0.74 | 22,994 |
| M5 trend pullback | 9 | 283 | -110.00 | 311 | 98.21 | 1.29 | 9,783 |
| Liquidity sweep proxy | 3 | 167 | 5.06 | 193 | -48.22 | 0.80 | 13,653 |
| VWAP/tick proxy momentum | 12 | 278 | -143.01 | 249 | 66.76 | 1.14 | 10,675 |
| Opening-range breakout | 9 | 221 | -191.97 | 226 | 51.04 | 1.16 | 11,007 |
| Volume-profile proxy auction | unavailable | 0 | unavailable | 0 | unavailable | unavailable | unavailable |
| Licensed futures-flow confirmation | unavailable | 0 | unavailable | 0 | unavailable | unavailable | unavailable |

All seven active strategies remained `REVIEW_REQUIRED`; the two inactive rows were `INSUFFICIENT_DATA`. None had positive spread-only expectancy in both validation and held-out partitions. Profit factors and drawdowns above are hypothetical spread-only point calculations, not account returns or fully cost-adjusted performance. The first and second diagnostics use different windows, overlap treatment and holding rules; their numbers should not be merged.

## Confirmed findings and changes

Six findings were confirmed in this audit: zero critical, zero high, four medium and two low by the local impact assessment below. These are the issues actually reproduced or verified, not an exhaustive count of all possible defects. Dependency advisory applicability was not individually established.

1. **Medium — live-stream cross-origin exposure.** The WebSocket accepted browser origins from unrelated websites. `backend/app/main.py` now rejects a non-loopback or mismatched browser origin while retaining same-origin and origin-less native clients. `backend/tests/test_websocket_security.py` verifies foreign, null, same-origin and native cases. After the restart, a foreign origin received HTTP 403 and a same-origin client received a heartbeat.
2. **Medium — slow validation audit.** The proof audit decoded entire stored review payloads. On one 500-record read, Python decoded about 105.4 MB in 15.862 seconds; extracting the same proof subdocuments through SQLite returned about 0.7 MB in 1.965 seconds under the same concurrent test load. The 500 extracted proof objects compared equal. `backend/app/storage/database.py` now reads the proof subdocument; `backend/tests/test_research_operations.py` exercises large unrelated data and verifies the resulting check. These times are diagnostic samples, not an SLO or guarantee.
3. **Low — desktop evidence control clipped.** The 1280/1366/1920 layout test found the research-review control outside the visible panel. The review is now outside the scrollable summary and timeframe detail remains available inside it. The targeted desktop layout and disclosure tests passed after the patch (`frontend/src/components/LiveResearchWatch.tsx`, `frontend/src/styles/market-desk.css`, `frontend/tests/e2e/research-bots.spec.ts`).
4. **Medium — stale documentation.** The backtesting method incorrectly implied legacy paper labels could yield held-out validation after a threshold. `docs/BACKTEST_METHOD.md` and `README.md` now state that unscoped overlapping legacy records cannot establish broker-scoped accuracy or a holdout.
5. **Medium — outdated dependency advisory exposure.** The original resolved Starlette and pytest versions matched published advisories; the affected code paths and exploitability were not individually demonstrated. Updated pinned versions were tested in isolation, installed and re-audited; details are below.
6. **Low — load-sensitive test timeout.** A persistence test used a three-second calibration wait that expired during concurrent browser testing. The test passed in isolation; its wait bound was increased without removing assertions. The clean 774-test final run passed.

Previous work in the same continuation also staged completed-window evidence until the broker identity check and atomic review commit, made `/api/analysis` read-only, separated paper-candidate and directional-observation counts, and made service readiness independent of blocking MT5 calls. Failed-write and broker-switch regression tests passed. Legacy symbol-only evidence was not rewritten or deleted.

## Source and live-state checks

On 28 November the local service reported ready, MT5 connected to MetaQuotes-Demo and XAUUSD, but the quote remained `SOURCE_ERROR` with `BROKER_CLOCK_CALIBRATION_PENDING`; advancing broker ticks were unavailable during the check. The chart used the explicitly labelled local archive, not live candles. After restart, the research API identified policy `mtf-research-v12-source-status`, 11 bots, `DATA UNAVAILABLE` and publication `WITHHELD`; a post-restart replay also matched. Do not force the clock or treat this as a live signal. A 42.7-second GET-only recorded-intelligence smoke check completed three observations, each aligning 11 bots to one decision and matching replay, with zero script-reported errors; its data status was `SOURCE_ERROR` throughout (`output/audit-20261128/intelligence-smoke.json`). This does not prove the analysts are profitable or continuously healthy after the sample.

The current same-broker history page reported 10 automatic research signals in two overlapping clusters: five recorded SL touches, two TP1-then-SL observations, and three TP2 touches. These are source-candle observations, not confirmed executions, fills, independent cases, a win rate or net returns. The page reports `INSUFFICIENT_INDEPENDENT_EVIDENCE`; 26 additional entries were on-demand research screens, not automatic signals.

The source doctor showed cached official records for many sources, delayed CFTC/DOL data, and unconfigured FRED and BEA NIPA GDP keys. These are source-specific cached states, not verification of real-time releases. Genuine licensed futures order flow remains unavailable.

## Security and cleanup

The full npm dependency audit reported zero known vulnerabilities. A backend dependency audit reported seven distinct Starlette advisory IDs and one pytest advisory ID against the original resolved requirements; duplicate advisory entries were present in its raw output. Exploitability was not established for every advisory. The pytest temporary-directory advisory is described for Unix systems; the current workstation is Windows. The upgraded FastAPI 0.140.0, Starlette 1.3.1 and pytest 9.0.3 combination passed 773 tests in a separate environment before being installed. After installation, `pip check` and `pip-audit` of the active environment reported no broken requirements or known vulnerabilities at the time of the scan. See the upstream [Starlette form-limit advisory](https://github.com/Kludex/starlette/security/advisories/GHSA-82w8-qh3p-5jfq), [Starlette request-URL advisory](https://github.com/Kludex/starlette/security/advisories/GHSA-jp82-jpqv-5vv3) and [pytest 9.0.3 release](https://github.com/pytest-dev/pytest/releases/tag/9.0.3).

No source files, dependency entries, historical records, user data or migrations were removed as cleanup. The dependency upgrade replaced three older installed package versions. The local checkout already contained extensive modified and untracked files; an apparent lack of references is not sufficient evidence to remove them. A new isolated dependency test environment and audit artifacts were created under `output/audit-20261128/`.

### Files changed or created in this audit

- Backend: `backend/app/main.py`, `backend/app/storage/database.py`, `backend/requirements.txt`, `backend/tests/test_websocket_security.py` (new), `backend/tests/test_research_operations.py`, and `backend/tests/test_research_pipeline.py`.
- Frontend: `frontend/src/components/LiveResearchWatch.tsx`, `frontend/src/styles/market-desk.css`, and `frontend/tests/e2e/research-bots.spec.ts`.
- Documentation: `README.md`, `docs/BACKTEST_METHOD.md`, `docs/project-state.md`, this report, and the seven new `docs/codebase/` maps plus their scan output.
- Generated: the frontend build, diagnostic reports and isolated dependency candidate under `output/audit-20261128/`, and an integrity-checked SQLite backup under `data/backups/`.

This list is scoped to this audit and does not classify or discard the many pre-existing worktree changes. No files were removed.

## Verification and remaining work

| Check | Result | Scope / limitation |
| --- | --- | --- |
| Backend, final installed stack | 774 passed, 2 dependency deprecation warnings | pytest; includes source, storage, security, risk and failure fixtures |
| Frontend units | 146 passed | Vitest |
| Frontend build | Passed | TypeScript and Vite |
| Final browser suite | 198 passed | Desktop, tablet and mobile Chromium fixture flows |
| Prior browser run | 197 passed, 1 failed | The failed desktop layout case was fixed and passed in the clean rerun |
| Prior upgraded-stack run | 773 passed, 1 timeout | Three-second worker scheduling bound under concurrent load; isolated test passed and test wait was corrected without removing assertions |
| Repeated historical diagnostic | Two matching runs, 30,000 completed M5 bars | Standalone price research; not net P&L or complete live policy |
| Recorded-policy replay | 10 matched | Frozen recorded decisions, not independent proof of accuracy |
| Live source smoke | 11 bots aligned, 3 replay matches | Closed/pending clock; no advancing live quote verified during the audit |
| Security scans | npm and active Python environment: no known vulnerabilities reported | Point-in-time dependency checks, not a penetration test |

Known limitations include incomplete long-horizon broker archive coverage and clock verification, unscoped legacy evidence, missing source-backed execution costs and genuine futures flow, no genuinely untouched full-policy out-of-sample test, no calibrated forward profit probability or duration estimate, and no exhaustive regime/session study. A complete penetration test and all upstream provider outage conditions were not performed. The installed dependency versions have been scanned, but future advisories require periodic rechecking.
