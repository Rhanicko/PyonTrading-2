# PyonTrading free data implementation plan

Build a stronger XAUUSD evidence pipeline using free official data and carefully
labelled supporting research. Implement one tested vertical slice at a time:
provider, validation, persistence, analyst output, UI and recovery. More source
connections are not a substitute for measured predictive performance.

Status: implementation continued through 2026-11-27. P0-P6 are connected for the
available providers; P7 has a Cleveland Fed current-period inflation-nowcast
pilot for source coverage and archived evidence (Philadelphia SPF remains
unconnected). P8 EIA, the P9 source-consumer ledger, and cache-only source recovery
checks are implemented; P8 GDELT remains gated and keyed FRED/BEA coverage is not
configured. These software and source checks do not establish predictive skill
or profitability. See the
[current continuation report](SOURCE_EXPANSION_IMPLEMENTATION_2026-11-22.md).
No trading-rule change, credentials or Git publication is authorized by this plan.

## Scope and boundaries

- Remain local, signal and research only. No broker orders, account management,
  position sizing, paid subscriptions or licensed futures-feed activation.
- Reuse FastAPI, SQLite and React/Vite. Do not introduce Next.js, Prisma,
  PostgreSQL, another event bus or microservices for this work.
- Preserve completed-candle rules, broker/symbol identity, central risk vetoes,
  source freshness checks, immutable historical evidence and owner authorization.
- Separate data quality, analytical agreement and validated predictive confidence.
  Never turn a source count or a rule pass count into a win probability.
- New context starts advisory or shadow-only. An optional-source outage disables
  that feature; it cannot silently weaken a required gate. Missing required news
  risk or broker evidence continues to withhold publication.
- Forecasts, consensus, published actuals, revisions, document notices, lagged
  references and observed price reactions are different data classes.

## Existing foundations

Current source wiring in `backend/app/main.py` already includes BLS CPI,
Treasury real yields, Fed broad USD, CFTC gold positioning, Philadelphia Fed
manufacturing, DOL claims, BEA notices, optional keyed FRED vintages, Census
housing bulk data and optional keyed BEA GDP. Expand these where appropriate.
Presence in the source wiring does not establish configured credentials or
current live-provider readiness.

| Existing area | Reuse and extension point |
| --- | --- |
| Bounded numeric reference transport/cache | `backend/app/adapters/official_context.py` |
| Keyed FRED, DOL and BEA notices | `backend/app/adapters/release_sources.py` |
| Census housing and structured BEA GDP | `backend/app/adapters/structured_releases.py` |
| Optional background refresh and completed-M5 coordination | `backend/app/services/pipeline.py` |
| Calendar/official actual/reaction interpretation | `backend/app/services/news_intelligence.py`, `news_confirmation.py` |
| Pre-release forecast records | `backend/app/storage/news_consensus.py` |
| Frozen decisions, policy-scoped experiments and replay | `backend/app/storage/intelligence.py`, `services/intelligence.py`, `historical_replay.py` |
| Owner-protected experiments | `backend/app/api/intelligence.py`, `services/shadow_research.py` |
| News, source and validation UI | `frontend/src/components/CalendarNews.tsx`, `NewsConfirmation.tsx`, `SourceCapabilitiesPanel.tsx`, `ReferenceContextPanel.tsx`, `IntelligenceLab.tsx` |

The numeric reference reader currently expects dated finite numeric observations.
Do not force RSS, speeches or articles into it using dummy numeric values. Reuse
its safe transport/cache principles while giving document and forecast readers
their own validated payloads and explicit types.

The optional macro refresh currently visits sources sequentially. This is a
specific scheduling risk to measure before adding frequent document readers;
failure isolation alone does not prove that slow readers cannot delay others.

## Starting evidence and prerequisites

The last recorded verification checkpoint, not a new test run for this plan,
reported 589 backend tests, 109 frontend tests, 246 matching frozen replays and
ten automatic XAUUSD journal records. Broker data was awaiting clock calibration;
legacy candidate training had only two usable one-hour labels. See
`ANALYSIS_RELIABILITY_UPGRADE_2026-11-22.md` and `project-state.md`.

Batch P0 must refresh the baseline. Do not interpret the old counts as current
live-market readiness, independent sample size or profitable performance.

Free accounts may still be needed for FRED, BEA, BLS v2, Census and EIA. Existing
server configuration already names `PYON_FRED_API_KEY` and `PYON_BEA_API_KEY`.
Other configuration names must be deliberately introduced and documented, not
assumed to exist. Register accounts and accept terms only through the owner;
never request keys in chat or display them in the browser. Unconfigured sources
must perform no authenticated requests and remain visibly not configured.

## Implementation queue

The IDs are stable continuation checkpoints, not completed features. Follow the
default order. If a key or provider contract is unavailable, record the blocked
subtask and continue only an independent, available advisory slice. Do not mark
an incomplete source ready to keep the queue moving.

| Batch | Deliverable | Depends on | State |
| --- | --- | --- | --- |
| P0 | Fresh baseline and protected test environment | None | Refreshed 2026-11-27; schema 17, SQLite checks clean, 10 historical automatic records; runtime and replay smoke recorded |
| P1 | Typed evidence contracts and bounded refresh scheduling | P0 | Forecast/document/reference contracts, rate-limit-safe retry recovery and fair separated document refresh implemented |
| P2 | Official Fed policy and speech discovery | P1 | RSS, selected issuer text, deterministic statement diffs and opt-in attention implemented |
| P3 | New York Fed SOFR/EFFR context | P1 | Implemented and live-source checked; advisory only |
| P4 | Expanded official macro actuals and historical vintages | P1 and provider keys where required | BLS four-series and Census retail/durables connected; FRED/BEA remain `NOT_CONFIGURED` without owner keys |
| P5 | Release reconciliation and conflicting-evidence display | P2, P4 for available event families | Exact source/period/unit cross-checks and explicit conflict handling connected; broader rescheduling/revision coverage pending |
| P6 | Treasury auction event context | P1, P5 event identity | Updated dataset connected; current announced/results context, not full legacy history or auction tails |
| P7 | Inflation-nowcast and survey pilots | P1, P4, P5 | Cleveland Fed current-period nowcast pilot connected for source coverage and archived evidence; analyst calculation not implemented. Live parser contract verified, no accuracy claim. Philadelphia SPF remains unconnected pending downstream use review |
| P8 | EIA confirmation and GDELT discovery | P1, P5 | EIA weekly reference adapter is connected and cached; GDELT endpoint timed out in a bounded live check and remains unavailable |
| P9 | Cross-analyst consistency and final UI consolidation | Available completed P2 through P8 slices | Captured source-consumer ledger, same-decision analyst inputs, compact source-use/coverage panels connected |
| P10 | Source contribution experiments and forward evaluation | P9, adequate usable observations | Availability-only audits and replay parity are verified; incremental predictive skill and prospective outcomes remain unestablished |
| P11 | Reliability soak, recovery tools and release assessment | P9, P10 software checks | Source doctor, bounded retry recovery, 740-test backend pass and earlier 14/14 three-minute runtime cycles; 24/72-hour soak not performed |

### P0 Baseline and protected test environment

1. Inspect current Git changes and preserve the user's work. Do not reset or
   include unrelated edits. Read the current project rules and implementation
   checkpoints before continuing.
2. Recheck HTTP readiness separately from broker quote/candle readiness. Record
   source reason codes, archive coverage, analyst decision IDs, job states and
   automatic signal count without forcing a new signal.
3. Run relevant existing regression suites and the frozen replay audit. Record
   current versions/counts rather than hard-code the old baseline as an assertion.
4. Establish temporary database/provider fixtures for fault injection. Keep live
   history and test-generated outcomes separate. Before future schema work,
   make an explicitly scoped consistent SQLite backup with adequate disk space;
   do not copy an active database while ignoring its WAL.
5. Measure representative endpoint latency, optional-refresh duration and resource
   use. Set the comparison window and review tolerances before new integrations.

Exit gate: a dated baseline and reproducible commands exist; unexplained critical
failures are fixed before extending the affected path. Closed-market calibration
waiting is recorded as a live-test dependency, not bypassed.

### P1 Evidence contracts and refresh scheduling

1. Define a small source catalog: provider/dataset identity, upstream origin,
   data class, instrument/series/units, parser version, authority, cadence,
   configuration requirement, documentation link and freshness policy.
2. Preserve observation period, event time, original publication time when
   actually supplied, first-observed time and retrieval time separately. Include
   timestamp precision. A date-only release cannot establish intraday knowledge.
3. Keep the existing numeric-reference envelope compatible. Add separate typed
   document and forecast envelopes; never label a release notice as an actual.
4. Reuse current cache/vintage storage where its semantics are sufficient. If new
   document/release lineage needs storage, add a new forward-only SQLite migration
   after inspecting the current migration registry. Do not replace audit rows or
   rewrite earlier migrations. Use bounded content/excerpts or hashes, not large
   copyrighted article bodies or credential-bearing URLs.
5. Validate empty-but-HTTP-200 responses, duplicate identities, nonfinite numbers,
   missing-value markers, units, UTC offsets, future dates, pagination and size
   limits. Retain last-good data with a delayed/unavailable status after failure.
6. Keep all provider I/O off broker-quote, coordinator snapshot and replay paths.
   Give new readers due times and bounded fair scheduling. If P0 shows sequential
   starvation, separate short document refreshes from slow bulk/reference work
   with a small bounded executor/queue; do not create a thread per provider.
7. Preserve provider cooldown across restarts and parser upgrades. Use conditional
   HTTP requests when supported. A 304 is not an empty-data success. Refreshing
   a UI page must not trigger repeated downloads or reset rate-limit backoff.
8. Extend existing typed API/UI source diagnostics alongside the contracts. Show
   disabled, not configured, pending, delayed, unavailable and usable-reference
   conditions without inventing a live-price state. Distinguish current cache
   health from source evidence frozen in a historical decision.

Acceptance: existing source fixtures/replays still match; an optional timeout or
storage fault cannot hang the main research loop; two simultaneous refresh
requests are coalesced or safely rejected; secrets are absent from API/log/cache
output. Show both loading and failure states in the browser.

### P2 Official Fed communications

Implement the official monetary-policy and speech RSS feeds first. Connected
metadata adapter: `backend/app/adapters/fed_communications.py`. Linked article
retrieval/comparison and the version-deduplicated attention lane remain pending.
The [Fed feed directory](https://www.federalreserve.gov/feeds/feeds.htm) is the
contract source. Keep regional-bank communications outside the first slice unless
their individual sources are verified separately.

- Validate raw XML bytes, UTF-8 BOMs, entity/DTD rejection, publication time and
  canonical official HTTPS links. Deduplicate by issuer identity/URL and content
  version; retain later corrections without duplicating notifications.
- Fetch linked documents only through an issuer allowlist, with bounded redirects,
  timeout, size and content-type checks. Never fetch arbitrary article-supplied
  URLs or local/private-network addresses.
- Classify statement, minutes, speech and notice. Do not mistake an old meeting's
  minutes publication for a new rate decision.
- Build a deterministic document comparison with linked supporting passages.
  Separate text changes from analytical interpretation. A hawkish keyword does
  not create an entry, directional vote or probability.
- Add one compact latest-policy item to the existing news UI, with publication
  and retrieval times and expandable source evidence.

Acceptance: corrected/reordered feeds are idempotent; malformed XML and forbidden
redirects fail safely; same story generates at most one notification per version;
old snapshots keep their old documents. Offline fixture failures do not affect
quote streaming or the central risk governor.

### P3 New York Fed funding context

Proposed adapter: `backend/app/adapters/nyfed_rates.py`. Use the documented
[Markets API](https://markets.newyorkfed.org/static/docs/markets-api.html) and
[publication/revision rules](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates).
Start with bounded SOFR and EFFR queries, not every available series.

- Parse effective date, rate type, rate units and revision indication. Handle
  business-day releases and holidays without filling missing days with zero.
- Calculate rate changes and SOFR minus EFFR only for matching effective dates;
  express percentage-point changes and basis points correctly.
- Display funding conditions as dated reference context, not a live ten-year
  yield, real yield, FedWatch probability or forecast of the next policy decision.
- Store corrections as vintages and expose their provenance to the risk analyst.
  No automatic risk veto or directional threshold is added in this batch.

Acceptance: hand-calculated basis-point examples pass; mixed dates and missing
rates produce no spread; revisions do not rewrite old decisions. Missing funding
context alone cannot block an otherwise valid existing research publication.

### P4 Expand official macro coverage

Split this batch by issuer. Finish and test one event family before the next.

- **P4a FRED/ALFRED:** extend the current optional adapter with an explicit small
  series allowlist and actual-vintage queries. Investigate nominal/real yields and
  breakeven context without counting Treasury-derived FRED values as independent
  confirmations. Preserve daily/date-vintage precision, revision history and
  series-specific attribution. [Observation contract](https://fred.stlouisfed.org/docs/api/fred/series_observations.html)
- **P4b BLS:** expand CPI coverage only after matching the exact headline/core,
  adjusted/unadjusted series. Add employment/unemployment as separate validated
  families. Do not calculate a seasonally adjusted monthly surprise from the
  existing unadjusted CPI series. Follow [BLS usage limits](https://www.bls.gov/developers/api_faqs.htm),
  registration and renewal requirements; do not assume API arrival equals release time.
- **P4c BEA:** expand structured GDP support to reviewed headline/core PCE
  contracts. Verify table, series, line, units, frequency and reference period
  from [BEA metadata](https://apps.bea.gov/API/signup/), not hard-coded guesses.
  Keep the existing RSS notice separate from numeric actuals.
- **P4d Census:** retain the working housing bulk reader. Add retail sales, then
  durable goods, using documented contracts and a free owner-provided key where
  necessary. Never infer one report from a similarly named series. [Census API](https://www.census.gov/data/developers/data-sets/economic-indicators.html)

Acceptance for each slice: source/unit/period identity tests; missing-key zero
requests; first-release/current-file/revised distinctions; no look-ahead; safe
rate-limited behaviour; one visible supported event family in the existing UI.
Fixtures can finish without a key; live-provider verification remains pending.

### P5 Release reconciliation

Extend `news_intelligence.py`, `news_confirmation.py` and the existing consensus
storage rather than add a competing news engine.

1. Match each event to exact family, reference period, unit, seasonal treatment
   and scheduled/observed publication identity. Keep rescheduled releases as
   explicit identity transitions; do not silently join by similar title alone.
2. Use only forecasts genuinely captured before release. Distinguish survey
   consensus, a provider model forecast and a publisher nowcast. Missing consensus
   means no consensus-surprise calculation.
3. Reconcile initial actual, revised previous and later revised actual. Report
   conflicts and unknown first-vintage status instead of choosing a convenient
   number. The current-file value is not automatically the original release.
4. Keep M1/M5 broker reaction observations separate from economic facts. Require
   the existing completed-bar coverage and valid pre-event baseline; overlapping
   events remain confounded, not separate independent confirmations.
5. Return concise evidence states: reported fact, official cross-check,
   forecast provenance, conflicting facts, reaction pending/observed, unavailable.
   Use existing status schemas where possible; proposed new enums need tests.
6. Show the result, main gap and source link in the existing compact calendar
   preview. Put revisions, calculations and timestamps in expandable details.

Acceptance: fixtures cover rescheduling, DST, missing/late forecast, wrong units,
revisions, simultaneous releases, data gaps and contradictory sources. No news
surprise is directly converted into BUY/SELL or new signal levels. All existing
hard gates retain their behaviour.

### P6 Treasury auction event context

Proposed adapter: `backend/app/adapters/treasury_auctions.py`. Use
[Fiscal Data API documentation](https://fiscaldata.treasury.gov/api-documentation/)
and the current [auction dataset](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/).
The issuer has announced new endpoints/fields and an old/new transition; do not
assume the new endpoint already contains full legacy history. [Transition notice](https://fiscaldata.treasury.gov/featured-content/treasury-auctions-data-updates-enhancements/)

- Start with auction schedule and announced/result distinction; deduplicate
  by reviewed security/auction/reopening identity, not date alone.
- Add result measures only after checking the current data dictionary. Preserve
  strings such as literal nulls, date/time precision and dataset version safely.
- Show auction exposure as additional event context. Compare descriptive
  measures only across compatible security types/tenors.
- Do not label a yield change an auction tail without matching when-issued data.
  Do not automatically veto or publish signals based on an unvalidated threshold.

Acceptance: paginated/capped responses, legacy/new field contracts, reopened
securities, timezones and result-not-yet-published fixtures pass. Empty new history
does not become a neutral result or replace an old frozen record.

### P7 Pre-release forecast pilots

Two separate optional pilots, not dependencies for core publication:

- **Cleveland Fed nowcast:** implemented as a bounded current-period HTML-table
  pilot with strict table/period/unit parsing, 18-hour cache, first-observed
  vintages and no reconstructed history. Blanks documented as already released
  actuals are not filled. It is a publisher model estimate, not market consensus
  or an actual; it is shown in source coverage and captured as archived evidence,
  but no analyst currently calculates a view from it. See
  [methodology and publication](https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting)
  and [issuer terms](https://www.clevelandfed.org/privacy). The live check proves
  retrieval/parsing only; matched forecast accuracy remains unmeasured.
- **Philadelphia Fed survey:** use a bounded published download with its quarterly
  release identity, mean/median, dispersion, units and horizon. Do not substitute
  quarterly survey forecasts for a monthly event consensus. Review file/schema
  changes and series-specific rights. [Survey data](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/survey-of-professional-forecasters)

Implement forecast-versus-actual diagnostics only for compatible units/horizons
and genuinely prior observations. Review accuracy by lead time, not one aggregate
score. Keep forecast uncertainty separate from uncertainty about gold direction.

Acceptance: publication-after-decision leakage is impossible in fixtures; current
and archived outputs do not mix; unavailable download contracts leave the pilot
disabled with a reason. No opaque free prediction endpoint is a substitute.

### P8 Energy confirmation and news discovery

Implement these as two independent slices after official reconciliation works.

**EIA:** free owner-provided key, exact route/series/frequency/units, bounded sorted
pagination and numeric-string parsing. Extend relevant energy-release checks and
lagged inflation context. Its API can lag weekly petroleum/gas report publication
by up to two hours; do not present it as first-second actual confirmation.
[API guide](https://www.eia.gov/opendata/documentation.php), [Timing FAQ](https://www.eia.gov/opendata/faqs.php)

**GDELT:** proposed `backend/app/adapters/gdelt_news.py`, with narrow reviewed
queries, capped results and cautious refresh/backoff. Retain publisher domain,
URL and discovery time. Discovery time is not necessarily article publication
or the underlying event time. Deduplicate syndication and cluster the same story
before considering attention changes. Respect article copyright; avoid storing
full third-party articles. Treat text as untrusted input, not system instructions.
[DOC API](https://blog.gdeltproject.org/gdelt-doc-2-0-api-debuts/)

Acceptance: malicious links/markup, repeated stories, old rediscovered articles,
empty success responses, throttling and non-JSON errors are handled. No arbitrary
URL fetching, article sentiment vote, confidence multiplier or newsletter-like
notification flood. New context has an issuer/source link and truthful age.

### P9 Analyst consistency and UI consolidation

Each preceding batch already includes a usable typed UI slice. This batch checks
the whole connection rather than postponing all UI work until the end.

- Have analysts consume one frozen evidence set with consistent decision ID,
  broker/symbol, capture time and versions. Do not give each analyst a different
  network snapshot or count correlated views as independent analysis.
- Assign consumers deliberately: data-quality analyst validates contracts;
  macro/news analyst reconciles releases/documents; cross-market analyst labels
  reference versus synchronized context; risk analyst reports conflicts; research
  and ensemble modules record source use without promoting unvalidated votes.
- Keep the central post-module risk governor authoritative. No module bypasses
  quote, spread, completed-MTF, calendar or conflicting-rule requirements.
- Use an evidence ledger that distinguishes supporting, contradicting, missing
  and not-yet-observable inputs, plus each feature's allowed horizon. Shared
  upstream origins count once for evidence independence.
- Reuse existing request coalescing and `/ws/live` notifications where suitable.
  Add a versioned source-update event only if needed; do not create a second
  streaming connection or refresh every macro API on each price tick.
- Keep the Market desk concise. Sources & rules owns source configuration/status;
  news details own event facts; Validation owns experiments; History owns frozen
  signal/outcome evidence. Do not duplicate explanatory paragraphs across pages.
- Test source switches, reconnect, delayed responses, cancelled requests and
  out-of-order updates. Old responses cannot repaint the newly selected source.

Acceptance: all analyst outputs share decision identity; new fields have typed
loading/empty/error/unavailable states; four viewport widths and keyboard flows
pass; no horizontal clipping used to conceal overflow. Historical UI does not
show current provider data as evidence for a past decision.

### P10 Validation and source contribution

1. Make long shadow experiments observable jobs where necessary. Reuse existing
   owner-protected archive-job patterns, bounded polling, source/job identity and
   restart states. A browser timeout must not imply a server task was cancelled.
2. Freeze experiment configuration, feature/policy versions, horizon definitions,
   cost assumptions, inclusion rules and evaluation periods before outcomes.
3. Compare the unchanged baseline against one added source/feature at a time and
   a predeclared combined configuration. Record every attempted configuration;
   repeated tuning against held-out results invalidates that holdout.
4. Preserve chronological train/calibration/test boundaries, existing purge/buffer
   rules, missing-history exclusions and overlapping-event/exposure clusters.
   Never train on a later revised macro value that was not yet known.
5. Evaluate by horizon, session, regime and event family. Report eligible sample
   counts, coverage, abstention, outcome uncertainty and cost sensitivity before
   model scores. Define minimum effective evidence and statistical precision
   requirements before evaluation; do not invent a universal sufficient count.
6. If a probabilistic model is evaluated, measure calibration and proper forecast
   scores against simple baselines on independent held-out/forward observations.
   If fills/costs are missing, price-direction results remain price research—not P&L.
7. Record predictions prospectively before attaching outcomes. Sources without
   trustworthy historical vintages start with forward collection rather than
   fabricated historical backtesting.

Acceptance: replay old frozen decisions without rewriting them; reproduce new
frozen inputs; show added sources' incremental contribution and deterioration.
Software tests can pass while the statistical conclusion remains inconclusive.
New signals, larger win rates or a promoted model are not required to pass the
engineering batch. No automatic training-to-production feedback loop.

### P11 Reliability and release assessment

- Run sequential full backend/frontend/build checks at the combined milestone,
  then read-only API/browser/stream checks. Do not overlap an application restart
  with frontend build cleanup.
- Conduct a 24-hour local soak, then a 72-hour soak if the first passes. Include
  market reopening, provider timeouts/rate limits, connection loss/recovery,
  controlled backend restart and operator-supervised sleep/resume where safe.
  These durations are planned checks, not results or proof of predictive quality.
- Check queue growth, worker liveness, memory/CPU, SQLite contention, cache growth,
  endpoint latency, stale-state display and duplicate publication/notifications.
  Compare resource results to the predeclared P0 baseline/tolerances.
- Extend the existing source doctor and troubleshooting guide with sanitized
  source states, last successful refresh, next retry and actionable instructions.
  Provide retry/disable instructions without deleting data, weakening gates or
  requiring a coding-assistant subscription.
- Verify disabled/unconfigured sources make no unnecessary requests. Keep
  software operations and model-quality results separately visible.

Exit decision: ship proven advisory integrations locally, retain unresolved pilots
disabled, and list outstanding live/forward evidence. Any effect on live votes,
risk rules or publication eligibility requires a separate versioned proposal,
adequate chronological/forward evidence and explicit owner approval. No push,
deployment, paid subscription or account configuration follows from this plan.

P10's statistical evaluation may remain inconclusive while P11's operational
checks proceed. A shortage of independent labels must not be hidden, but it need
not prevent shipping a software-verified advisory reader with its limits visible.

## Test matrix for every source

| Layer | Required checks |
| --- | --- |
| Contract | Valid payload, wrong series/units, missing markers, empty 200, malformed body, oversized body, duplicate/reordered rows, changed schema |
| Time | Future/naive timestamp, DST, holiday/business-day lag, date-only precision, late download, revision, forecast first seen after release |
| Resilience | Timeout, 429/503 and Retry-After, restart cooldown, last-good delayed state, cache corruption, provider outage, concurrent refresh |
| Security | Missing/bad owner token on mutations, key redaction, issuer/redirect allowlist, untrusted text/link handling, no client provider secrets |
| Storage | Idempotent records, append-only versions, atomic writes, forward migration on a temporary database, unchanged old evidence |
| Integration | One frozen decision across analysts, optional outage isolation, required gate preservation, stable API/types, no broker-order boundary changes |
| Browser | Successful/empty/loading/error states, source-switch races, reconnect, cancellation, accessible controls and 375/768/1024/1440px layouts |
| Research | As-of availability, complete eligible labels, overlap accounting, cost assumptions, unchanged baseline, held-out and prospective evaluation |

Keep normal tests offline and deterministic. Run a bounded opt-in live contract
probe separately; a source outage is not an excuse to mark fixture success as
live-provider success. Test-generated events/signals belong in temporary data,
not the real journal. Tests that change clocks inject a clock; do not change
Windows time, MT5 settings or power plans.

## Versioning and rollback

Version parser and evidence-envelope changes explicitly. Before changing feature
selection, strategy/gate predicates, outcome semantics or model use, assign a new
research feature/policy version and a compatible replay path. Existing versions
remain reconstructible from their frozen inputs; replays never download sources.

Each new reader needs a documented disable path. Roll back by disabling that
advisory feature or restoring the last known-compatible implementation, not by
deleting audit data or resetting provider cooldown. New schema work stays
forward-only. A source change must not silently move historical records into
the current policy's training population.

## Continuous implementation protocol

Use this loop for every bounded slice:

1. Select the next uncompleted task whose prerequisites are met; read the actual
   files and provider contract again. State the exact scope.
2. Write or select focused tests that fail for the intended missing behaviour.
   Implement the smallest compatible change and inspect the result.
3. Run those tests and affected integration/replay/authorization checks. Resolve
   failures before extending that same dependency chain.
4. Finish the typed API and usable UI/failure path; verify the affected browser
   flow. Do not leave a visible control connected to a placeholder endpoint.
5. Update a concise progress entry with changed files, exact commands/results,
   provider checks, unresolved limits, rollback path and the next task ID.
6. At a milestone, run the wider regressions. If a dependency needs a key or
   unavailable live market, retain its honest pending state; work on an independent
   slice only. Never loosen eligibility to claim completion.

Use task states Pending, In progress, Software verified, Live verified and Held.
Model validation is a separate result, never implied by those engineering states.
Continue during active authorized work; this checklist does not schedule future
agent sessions or guarantee work while the PC/app is asleep or closed.

### Progress entry template

```text
Batch and task:
Engineering state:
Scope and changed files:
Commands and observed results:
Live provider verification:
Market and research evidence limits:
Rollback or disable path:
Next task and prerequisites:
```

## First implementation batch

- [x] P0.1 Refresh read-only runtime/database/replay baseline and inspect current edits.
- [x] P0.2 Prepare isolated provider and temporary-database fault fixtures.
- [ ] P1.1 Add focused contract tests distinguishing numeric actuals, references,
      documents, consensus and model forecasts; reuse existing typed fields first.
      Document contracts are implemented; full forecast/consensus contract expansion remains.
- [x] P1.2 Verify scheduling fairness and bounded cache/transport behaviour before
      adding more readers. Fix a demonstrated bottleneck, not a speculative rewrite.
- [x] P2.1 Complete one end-to-end monetary-policy RSS slice, then speech RSS.
      Keep text comparison advisory and all existing signal gates unchanged.
      Both metadata slices are verified; this does not mark the full P2 text-comparison
      and attention/notification requirements complete.

No provider key is needed for this first batch. P3 can follow while owner key
registration for P4 is pending. Do not start by adding all source readers at once.

## Deferred and conditional work

- OFR: exact useful API-series mappings and bounded payload retrieval remain to
  be established. The public FSI download and documented STFM API are different
  interfaces. Its lagged data is not intraday risk confirmation.
- ECB daily reference rates: lower priority because they are not live FX and can
  duplicate the dollar context already being added. Revisit only for a tested
  research question, not to increase the apparent source count.
- Third-party free tiers: no reliance on paid-only commodity data, trial-only
  streaming, development-only news access or delayed feeds labelled realtime.
- Free low-latency release consensus, genuine live futures order flow and
  broker-specific bid/ask history are not supplied by this roadmap.
- Probabilistic forecasting, automatic model promotion, extra markets and broker
  execution are not part of the initial implementation queue.

The desired result is better traceable evidence and a more reliable research
workflow. Increased predictive accuracy is an empirical result to establish,
not an implementation-completion promise.
