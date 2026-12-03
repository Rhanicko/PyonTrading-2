# PyonTrading 2 — full local audit, 18 November 2026

## Verdict

The application runs and its signal-publication path is reachable in controlled
tests, but **profitable live XAUUSD signals are not established**. The production
database still has zero automatically published signals at the recorded checks.
Do not use passing software tests as evidence of a trading edge.

The active source was **MetaQuotes-Demo / XAUUSD**, not HFM. This audit did not
sign into accounts, enable execution, weaken publication gates, promote a model,
modify account risk, change power settings, or place orders. Changes are local;
no commit, push or deployment was performed.

## Confirmed defects corrected

1. **Archive results crossed account boundaries.** A completed old-broker result
   remained visible after switching sources. The panel is now keyed to the exact
   broker and symbol; source changes clear it before rendering another source.
2. **In-flight archive requests outlived their view/source.** Added cancellation,
   one in-flight request per panel, wrong-source response rejection and recoverable
   errors. Cancelling the browser wait does not terminate an already-running
   read-only server calculation.
3. **Backend validation could return cross-source results.** Broker identity is
   checked around quote retrieval and again after calculation. Changed-source
   results are discarded, rather than relabelled or journaled. The smaller
   backtest route has matching protection; manual-review/source-check/backtest
   UI handlers also reject responses from an obsolete source generation.
4. **Momentum descriptions misread valid zero values.** RSI zero was described
   as neutral; zero MACD/equal EMAs were described as negative, and missing
   indicators could also look negative. Zero, neutral and unavailable now have
   distinct descriptions. This does not add a strategy vote or a probability.
5. **Unavailable spread evidence could be called clear.** Missing current spread
   or an unusable baseline now produce WATCH and explicit reasons. No signal
   safeguard was relaxed.
6. **Calendar browser regression was stale.** Its selector targeted a removed
   heading and its supposedly fresh news fixture used an old timestamp. Updated
   the selector/fixture, preserving real stale-source protection.
7. **Full-archive HTTP validation timed out under load.** The initial real
   request exceeded its 300-second client deadline during concurrent browser
   testing. Replaced the long-held request with one process-local background
   job and short, cancellable status polls. Duplicate starts join the same
   running job; failures, missing jobs and source changes are explicit.
   Final real run acknowledged in **1.58 seconds**, completed **32,164 bars / nine
   results in 143.03 seconds**, and preserved the full-archive calculation.
   This improves the workflow, not the underlying strategy's predictive skill.

Corrections 4–5 are versioned as `mtf-research-v9-observable-quality`. Explicit v8
replay compatibility preserves old frozen outputs, rather than rewriting them.
All 51 recorded v8 snapshots matched again after the patch. Current-policy
diagnostics start a separate v9 sample; old records are retained, not erased.

## Verification

- Backend: **283 passed**, including eligible-publication, deduplication, frozen
  levels, operations controls, source isolation, gap/timing rejection, offline
  replay, provider failures, news interpretation and launcher checks.
- Frontend: **53 unit tests passed**, production TypeScript/Vite build passed.
- Ruff and whitespace checks passed. One existing AnyIO deprecation warning
  remains; this audit did not change third-party dependency versions.
- Full browser matrix: **147 passed** on desktop/tablet/mobile Chromium.
  After the background-job change, nine affected matrix cases passed again.
  A separate CLI job-flow test verified one POST / three status polls while
  the clock continued updating.
- Additional Playwright CLI source-isolation checks: old completed result cleared,
  late old-source response rejected, unrelated source rejected, 503 retry recovered,
  leaving the view cancelled the wait; no page exceptions. The injected 503 is
  a controlled failure, not a production outage.
- Actual production UI checked at 1920×1080, 1440×900, 1366×768, 1280×720,
  1024×768, 768×1024 and 375×812. All six views had no horizontal page overflow;
  no page exceptions or HTTP error responses. Navigation cancelled eight requests
  with `ERR_ABORTED`, as expected. Desktop main-chart heights were respectively
  654, 474, 342 and 294 px. Existing zoom/manual-pan behaviour was preserved;
  auto-scaling was not re-enabled.
- All **22 read-only API checks** succeeded before and after the restart.
  SQLite `quick_check` returned `ok`.
- A frozen SQLite backup was used for historical analysis, not the live database.
  The source inputs and SHA-256 hash are saved in the audit artifacts.

The first post-patch live integration audit lasted 345.4 seconds, with 86 HTTP
checks, 18 aligned observations and no audit errors. Four initial samples had no
v9 frozen record yet; the next 14 full-policy replays matched. Slowest request
under concurrent load was 7.937 seconds. This is not tick-latency certification.
Final background-job monitoring lasted **331.9 seconds / 130 HTTP checks**:
26 aligned observations, **26 MATCH replays**, zero audit errors. The current
policy's evaluated count advanced from four to five during the sample, so these
were not exclusively repeated reads of one frozen review. Slowest request was
5.719 seconds. The final 22-endpoint capture again had no errors and retained
26 manual snapshots / zero automatic publications / zero automatic outcomes.

### Archive job API

`POST /api/backtests/validate` now acknowledges with `job_state: RUNNING` and an
opaque `job_id`. Poll `GET /api/backtests/validate/{job_id}` for `COMPLETE` or
`FAILED`. All responses retain broker/symbol lineage. The React client polls
without repeating the expensive POST, cancels waiting on view/source changes,
and allows retry/rejoining a running job. Jobs are not durable across service
restart: `ARCHIVE_JOB_NOT_FOUND_RETRY_VALIDATION` means start again. At most one
archive calculation is active per service. Closing a browser wait does not
terminate the read-only calculation; closing the local server ends its daemon
worker. Historical calculations can still take minutes on this hardware.
The existing `scripts/audit-realtime.py --validate-archive` helper was updated
to poll this contract too, with a total wait bound, rather than mistake a pending
acknowledgement for completed historical results.

Fixtures establish technical reachability, not actual market performance.
Native desktop notifications were not delivered for a real signal because there
was no new eligible live publication during these checks. No live-account or
order-execution testing was performed.

## Signal availability and bot cooperation

The baseline database held 26 manual research snapshots (23 older v4, three v5),
**not 26 automatic signals**. Automatic forward outcomes were zero. Recent
recorded-policy samples contained no qualified publication candidate.

At the post-restart check, 6/11 publication checks passed. Failing checks were:
completed M5/M15/H1 alignment, rule agreement without opposition, source-backed
levels, completed-close trigger and full top-down confirmation. Data quality,
fresh quotes, calendar risk, spread/ATR, central risk and operations passed.
With no confirmed direction/entry, absent entry/SL/TP is correct behaviour.

At the final settled UI check (19:35 PHT), this advanced to **7/11**: basic
multi-timeframe alignment had passed, but rule agreement, source-backed levels,
completed-close trigger and full top-down confirmation still failed. The visible
first blocker was rule agreement. This changing evidence was not treated as an
entry or as a guaranteed future signal.

An earlier M5 window included a gap from 17 November 20:55 UTC to 23:00 UTC.
It was not silently filled or declared a verified broker holiday. The gap later
aged outside the shorter decision window and quality became CLEAR; absence of
signals persisted because the other required confirmations were still missing.

These are coordinated deterministic research modules, not eleven independently
trained agents or autonomous traders. Each receives a shared frozen decision
trace and publishes its own evidence/limitations:

| Module | Observed behaviour / remaining limitation |
|---|---|
| Data quality | Live quote, spread, clock and completed-candle integrity checks; CLEAR at the later check |
| Chart | Completed multi-timeframe structure; disagreement remains visible |
| Momentum | Completed EMA/RSI/MACD/ADX/ATR, corrected zero/missing descriptions |
| Macro/event | Public calendar and official-source context; watching upcoming events |
| Cross-market | NOT_CONFIGURED; exact broker reference symbols are still missing |
| Liquidity | Source-backed reversal research; not an execution instruction |
| Volume/auction | Broker tick-activity proxy, not exchange executed volume |
| Order flow | BLOCKED for genuine futures/order-flow evidence; no fake footprint/delta |
| Risk | Collecting evidence; complete execution costs unavailable |
| Postmortem | Chronological labels/calibration, not self-training from real trading mistakes |
| Ensemble | Abstains when confirmations disagree; no unsupported win probability |

Optional cross-market/order-flow limitations are not independent reasons to
invent or suppress a directional vote. All 11 reports and the watch shared the
same decision identity during the live integration checks.

## Historical research results

Frozen source: MetaQuotes-Demo / XAUUSD, **32,156 completed M5 candles**,
17 May 2026 23:35 UTC through the close at 18 November 2026 10:45 UTC.
Broker point was 0.01, assumed constant for this archive. Input hash:
`1750d3be5ff6452238a1265580295d796896b8b2d6ce62bbda980a0f7f76a82c`.

Existing algorithms used a chronological 60/20/20 split; holding period was
selected from 3/6/9/12 bars using training only, with three expanding validation
folds before the final held-out segment. Trials within a strategy did not overlap.
Validation and held-out columns below are **recorded-spread-adjusted points, not
net profits or dollars**. They exclude commission, slippage, swap and actual fills.

| Standalone M5 strategy | Selected hold, bars | Validation points | Held-out points | Held-out trials | Positive earlier folds |
|---|---:|---:|---:|---:|---:|
| Price structure baseline | 6 | 4,815 | −11,803 | 263 | 3/3 |
| ICT liquidity reversal | 6 | 2,631 | 5,666 | 431 | 3/3 |
| Momentum continuation | 6 | 13,164 | −8,002 | 176 | 3/3 |
| M5 trend pullback | 9 | −13,574 | 9,647 | 286 | 1/3 |
| Liquidity sweep proxy | 3 | −5,943 | −1,778 | 183 | 0/3 |
| Opening range breakout | 9 | −28,384 | −6,106 | 206 | 2/3 |

VWAP tick proxy momentum, volume-profile proxy auction and genuine-futures
confirmation had no comparable trials in this calibration; unavailable evidence
is not a zero-return strategy. No model was promoted.

The liquidity-reversal candidate was positive in both validation and held-out
segments, with held-out spread-adjusted profit factor about **1.053**. That margin
is small and additional costs may eliminate it. Choosing it after seeing these
results would require a new untouched forward test, not reuse of this hold-out
as proof. Other strategies were unstable or negative.

This is **not** a complete historical backtest of the live multi-timeframe
publication policy. That policy also needs decision-time quotes, spread, calendar,
operations and higher-timeframe inputs. Historical TP1/TP2/SL fill performance,
intrabar ordering and account-equity returns were not established by fixed-horizon
M5 candidate trials. The 51 exact full-policy replays establish reproducibility
of recorded decisions, not profitable trades.

## Remaining constraints / next validation gate

1. Zero actual automatic publications and zero automatic forward outcomes:
   live hit rate, expectancy and target/stop performance remain unknown.
2. Complete cost inputs and independent forward outcomes are required before
   a profitability claim or any strategy promotion. Do not retune using the
   held-out results above and then call that same data independent evidence.
3. Configure exact broker context symbols if available; genuine futures flow
   requires a legitimate suitable feed. Free official macro observations are
   slower research context, not real-time futures order flow.
4. Finite local monitoring does not prove 24/7 uptime. Windows sleep, network
   loss, terminal logout and broker downtime remain operational constraints.
   The opt-in keep-awake setting was left unchanged.
   The final coverage report was `CURRENT_WITH_GAPS`: the newest completed M5
   and newest decision matched, but 1,842 older archived bars lacked a recorded
   review (first 22 October 12:35 UTC, legacy symbol-only coverage). No historical
   quotes/calendar were invented to fill that monitoring history.
5. No guarantee of real profits is possible. Automated-system claims need caution:
   [CFTC trading-system advisory](https://www.cftc.gov/LearnAndProtect/AdvisoriesAndArticles/fraudadv_tradingsystem.html).
   Historical backtests are hypothetical, not actual returns:
   [SEC performance-claims guidance](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins-47).

## Local evidence

- `output/system-audit-2026-11-18/baseline.json`, `final.json`, `final-summary.json`
- `archive-results.json`, `calibrations.json`, `legacy-replays-after-patch.json`
- `final-live-intelligence.json`, `final-job-live-intelligence.json`, `live-archive-validation.json`
- `final-with-jobs.json`, `final-end.json`
- `output/playwright/check-archive-scope.cjs`, `check-system-live.cjs`
- `output/playwright/check-archive-job.cjs`
- `output/playwright/system-live-{1440,1366,375}.png`

Runtime/database/screenshot artifacts are ignored by Git. This report is the
tracked handoff; exact live checks describe their timestamps, not a permanent
promise about future source availability or profitability.
