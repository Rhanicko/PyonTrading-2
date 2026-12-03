# Research evidence and operations — 20 November 2026

## Requested sequence and boundary

Implement broader chronological research, news vintages/actuals, optional sources,
prospective monitoring and protected/leaner operation. Signal-only: no orders,
weakened publication gates, confidence promises, paid data purchases or Git push.
User explicitly chose to keep licensed futures flow unavailable without a feed.

## Implemented and loaded locally

1. Historical coordinator replay: fixed hourly grid over actual archived
   M5/M15/H1/H4/D1/M1 inputs. Bar windows end at the decision time. Candles alone
   do not establish historical bid/ask, calendar, controls or complete-policy
   eligibility. Report price-only candidates separately from original frozen
   full-policy replay/parity and 15/60/240-minute outcome audits. Chronological
   partitions purge crossing outcomes; sessions/regimes and missing inputs are
   counted. Operator-protected bounded API; result persists as an experiment, not
   a signal. M1 bootstrap request raised to 30,000 completed bars, retaining scope,
   cooldown and actual provider-return limitations.
2. Migration 14: append-only pre-release consensus vintages, captured at calendar
   retrieval completion even without a completed market review. Post-release
   forecasts cannot replace earlier predictions. News UI/calculations distinguish
   an actually observed pre-release vintage from a current display. Historical
   news studies consume the same ledger; absent actuals remain absent.
3. Structured official references: Census RESCONST public bulk ZIP, verified
   APERMITS/ASTARTS, US TOTAL, seasonally adjusted annual rates, thousands of units;
   named-member in-memory parsing, size/schema limits, no API key. BEA NIPA T10101,
   A191RL real GDP annualized quarterly changes via optional server-only key.
   Current revisable values are not an original release wire. Limited news
   cross-checks require exact family, expected prior period and post-release
   first-observation knowledge; missing/delayed periods are not guessed. FRED
   remains optional/keyed. No licensed futures source is claimed.
4. Exact configured DXY/US10Y symbols can archive completed M1 context in the
   isolated optional worker. News requires matching gold/context baseline and
   through times. US10Y broker prices are explicitly not verified real yields.
5. Prospective forecasts now retain actual recording time and reject storage
   after the first outcome window begins. Legacy rows lacking recording/target
   metadata cannot count as verified forward evidence. Fixed rolling Brier,
   calibration-error and frozen-baseline comparisons flag deterioration. A
   five-minute background monitor records scoped evidence without training or
   promoting anything. Model promotion remains NOT_APPROVED.
6. Found/corrected a cost-accounting issue: ask-based long reference plus another
   spread subtraction could double-charge the scenario. A versioned bid-reference
   close-movement scenario subtracts one recorded spread; missing bid/point/spread
   withholds the metric. Bar-price/execution basis, exit spread, commission,
   slippage and financing remain unknown. This is not executable net returns.
7. Explicit local owner-token provisioning, private file outside Git, Windows
   owner-only ACL, no printed token, no rotation/overwrite, environment override
   preserved. Malformed non-ASCII operator headers now return 403 instead of 500.
8. Lazy chart/Validation/archive/scanner/review modules with contained load errors
   and recovery, preserving navigation. Initial main chunk measured 308.62 kB
   instead of 512.81 kB. This is a bundle-size result, not a measured speed claim.
9. The actual 250-review replay exceeded the original synchronous HTTP timeout.
   Replaced that control with a single-worker background job, scoped job ID,
   progress polling and append-only completion/failure records. Repeated matching
   requests reuse the active job; different parameters are rejected. Leaving a
   page cancels browser polling, not the server job. Failed and interrupted jobs
   remain distinguishable after restart. Snapshot refresh resumes visibility;
   polling is bounded to 15 minutes and never resubmits the expensive POST.

## Verified results

- Backend: 522 tests passed; one existing Starlette/AnyIO deprecation warning.
  The final matching-job/different-parameters regression also passed separately.
- Frontend: 101 unit tests; TypeScript/Vite build passed. Fifteen targeted browser
  cases passed during the earlier split-module pass. After job conversion, six
  updated polling/module-failure cases passed across desktop/tablet/mobile.
- Ruff, dependency check and tracked-file whitespace check passed.
- Actual owner token provisioned outside Git with verified owner-only ACL.
  Microsoft Store Python path redirection initially caused native icacls failure
  before any secret was written. Resolved the physical path, removed only that
  newly created empty failed-provision file, and provisioned successfully. A
  second invocation preserved the existing token. No secret was printed.
- Tested assets copied locally, assets before index; verified new main chunk
  index-CnrCAcpW.js loads. Owned backend restarted; HTTP ready and market LIVE.
- Actual archive job returned HTTP 202 in 3.39 seconds under regression load,
  progressed through archive/parity/coordinator stages and completed with four
  technical reviews and 84 matching frozen replays. This was a control-path
  verification, separate from the broader 250-review experiment below.
- Actual protected shadow POST completed HTTP 200 in 49.66 seconds. The current
  shadow-validation action remains synchronous with a 60-second browser timeout;
  larger histories may require background-job conversion too. Archive replay
  alone now uses tracked jobs. Do not describe every research action as async.

## Actual historical evidence, not a profitability claim

The broader experiment used 32,697 M5 and 30,001 M1 archived bars, plus retained
M15/H1/H4/D1 history. It evaluated 250 hourly-grid reviews, produced 42 price-only
candidates, and reconstructed zero complete-policy eligible signals because
historical bid/ask/calendar inputs were absent. This zero is not the live signal
history count. All 84 available frozen full-policy replays matched; none differed.

Purged chronological price-only partitions: training 149 reviews / 22 resolved
candidates / +15.59 gross broker price units; validation 49 / 5 / +46.51; inspected
held-out 50 / 10 / -3.91. Two boundary-crossing reviews were excluded. These are
gross directional close movements, not TP success, executable orders, net returns
or an untouched newly registered holdout. The negative held-out result must not be
hidden or used to choose a better-looking rule.

Frozen complete-policy outcome coverage remained tiny: 15 minutes had three
clusters (one horizon-ended, one SL touch, one TP2 touch); 60 minutes had two
(one SL, one TP2); 240 minutes had one (SL). Touches are not fills. Review expiry
does not itself determine TP/SL outcomes. Commission, execution, exit spread and
financing are incomplete; net profit and live confidence remain unavailable.

Live shadow run 80cb418b-c184-4e73-9e02-640d55c91009 sampled 101 frozen decisions.
Candidate filter: two usable 1h labels versus minimum 150, so no model trained.
Range-only research: 1,342 observations, 269 held-out, MAE 5.891 versus recent-range
baseline 7.239; observed interval coverage 93.3%. Retrospective one-broker evidence,
not directional skill or a trading probability. Five distinct news releases had
zero comparable official-actual/pre-release-consensus surprises. No model was
promoted and no broker orders or fabricated signals were created.

## Operational evidence and remaining limits

- Read-only soak: 617.5 seconds, 175 successful requests / 35 complete cycles,
  zero recorded errors, all 11 bot IDs aligned and all checked replays MATCH.
  Market status remained LIVE in these sampled cycles. Under replay/test load,
  p95 request latency was 6,266 ms and max 10,953 ms. A browser lab read also timed
  out under that load; retained evidence was marked historical. Background job
  handling fixes the long replay request, not all CPU/memory contention.
- Post-load check of the final backend: 66.8 seconds, 25 requests / five cycles,
  zero errors, 11 aligned bots, replay MATCH, LIVE; p95 2,656 ms / max 3,546 ms.
  Artifacts: output/research-phase2-soak-2026-11-20.json and
  output/research-phase2-postload-2026-11-20.json. These do not prove 24/7 uptime.
- Actual Validation and chart-loaded Market desk checks at
  375/768/1024/1440px: no horizontal overflow; Validation had no alert elements.
  The lab timeout cleared on refresh, and the live shadow results rendered.
  Chart and inline news analysis both rendered; screenshots are retained in
  output/research-phase2-validation-1440.png and research-phase2-desk-1440.png.
  Clean post-restart browser console: zero messages. The old
  browser recorded expected connection refusals during the deliberate restart;
  those are not presented as a clean uninterrupted session.
- Census bulk reference READY in live source contracts. BEA GDP and FRED remain
  NOT_CONFIGURED without server keys. Current files/notices are not guaranteed
  original-release, complete consensus or low-latency wires.
- Exact broker DXY/US10Y symbols are not configured locally; synchronized context
  remains unavailable. Nominal proxies cannot stand in for real yields.
- CME/GC remains NOT_CONNECTED/unavailable as explicitly requested. Broker tick
  activity and lagged CFTC positions do not become genuine futures executions.
- Prospective candidate-model forecasts remain absent until adequate historical
  evidence exists; time and genuine observations cannot be manufactured. A
  manual approval remains required even after future monitoring has enough data.
- Existing closed/offline monitoring gaps remain visible, not retroactively filled
  as live predictions. No account/power/rule settings or Git publication changed.
- Earlier temporary-copy cleanup residue is documented in the preceding research
  report; no retry through a different deletion mechanism was attempted.

## Primary contracts checked

- Census public bulk and field dictionary: https://www.census.gov/econ_datasets/
  and https://www.census.gov/econ_getzippedfile/?programCode=RESCONST
- BEA API: https://apps.bea.gov/API/docs/index.htm and official series example
  https://us-bea.github.io/econ-visual-guide/access-economic-data-via-the-bea-api.html
- FRED vintages: https://fred.stlouisfed.org/docs/api/fred/realtime_period.html
- Licensed trade schema reference only, no subscription/connection added:
  https://databento.com/docs/schemas/trades
