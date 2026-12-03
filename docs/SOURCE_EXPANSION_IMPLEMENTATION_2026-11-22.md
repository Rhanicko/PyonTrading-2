# Source expansion continuation — 27 November 2026

This is an implementation checkpoint, not a claim that all P0–P11 batches are
complete, or that these sources improve XAUUSD profitability. Signal publication
rules, v11 policy, orders prohibition and old frozen decisions are unchanged.

## Implemented in this continuation

- P0: refreshed HTTP/database baseline and consistent private SQLite backups
  before migrations 16 and 17. No live test signals were inserted.
- P1: strict pre-release calendar-forecast contracts. Malformed/naive/late times,
  invalid numeric strings and authority escalation are rejected. Fixed malformed
  vintage timestamp exceptions and timezone-string ordering. Forecasts are not
  verified market-wide consensus. Retrieval/first-observation clocks are distinct.
- P2: selected issuer-only Fed HTML extraction (two statements and latest speech),
  bounded cache/backoff, append-only body versions, paragraph-level comparisons
  and durable deduplicated attention. Initial bootstrap is silent. Browser alerts
  are optional and work while Market desk is open, not as a background OS service.
  No hawkish/dovish keyword vote or gold-direction prediction was added.
- P3: exact NY Fed SOFR/EFFR JSON readers, revisions, matched-date spread and
  changes in basis points. Current funding context is separate from recorded
  decisions. Required reference-rate attribution/disclaimers are displayed.
- P4: one BLS v1 request for four reviewed adjusted series: headline/core CPI
  index levels, total nonfarm employment level in thousands, and unemployment
  rate. These are not interchangeable monthly surprises. Census MARTS and M3ADV
  readers select US seasonally adjusted headline/ex-auto or ex-transport values,
  preserve levels versus percent changes, and exclude statistical-error rows.
  Shared bounded ZIP parsing now also serves the existing housing reader.
- P5: exact prior-month current-file cross-checks for retail/core retail,
  durables/core durables and unemployment rate. Wrong series/period/units,
  nonfinite values, duplicate facts or invalid/pre-release knowledge produce no
  usable actual. Public versus official conflicts remain visible; neither number
  silently replaces the other. Existing news HTTP route reads the new caches.
  Fixed the UI's misleading universal Philadelphia Fed/MBOS labels and cadence.
- P6: Fiscal Data updated auction dataset, bounded two-page/400-record transport,
  CUSIP + issue-date identity, announced/result distinction, nullable results,
  append-only versions (migration 17), cooldown/restart and date-only context.
  Provider `record_date` can be future-dated and is NOT used as publication time.
  There is no when-issued tail, demand-quality ranking, new veto or signal vote.
- P9 partial: same coordinator-captured evidence, current source coverage on
  Validation and expandable Fed/auction evidence in News intelligence. Current
  cache is explicitly not evidence for an old decision. Existing 5-second news
  polling is reused; no per-source frontend polling or extra WebSocket was added.
- P7 partial: added the official Cleveland Fed current-period inflation-nowcast
  tables as optional, 18-hour cached, first-observed source-coverage evidence.
  No analyst currently calculates a view from these values.
  It is explicitly not market consensus, an actual, a gold-direction forecast or
  a signal vote. The live contract check returned 12 current observations and
  READY; this validates transport and parsing, not forecast skill. Historical
  vintages are not reconstructed. Philadelphia SPF remains unconnected.

## Verification checkpoints

| Check | Actually observed |
| --- | --- |
| P1–P3 full backend | 648 passed, then later focused timestamp/bounds regressions passed |
| P1–P5 full backend | 685 passed, one existing Starlette/AnyIO deprecation warning |
| P1–P6 focused backend | 61 passed; later boolean-amount test makes auction module 13 passing tests |
| Latest frontend | 126 passed; TypeScript/Vite production build passed |
| Frozen replay after P1–P3 | All 246 MATCH (55 v8 / 77 v9 / 114 v10), read-only |
| Live BLS/Census contracts | BLS 85 observations; retail 92; durables 88, all READY |
| Live Fed content | Two READY 15-notice feeds; two policy bodies, one speech body; one statement comparison |
| Live funding | 19 November matched date; SOFR 3.91%, EFFR 3.88%, spread 3 bps |
| Live auctions | 52 records: 8 announcements and 44 available result records |
| Live source identity | All 11 analysts shared one decision ID |
| SQLite | Schema 17, quick_check ok, zero foreign-key violations, ten automatic signals |
| Browser article comparison | Expanded content fit 375/768/1024/1440px without horizontal overflow |

At this 22 November checkpoint, the full P1–P6 backend run and combined
source-panel browser checks were still in progress. The later verification below
supersedes that status. The concurrent audit observed news HTTP latency up to
9.905 seconds; this remains a useful load limitation, not a low-latency claim.

Private evidence is in ignored `output/`: `source-expansion-p1-p3-replay-2026-11-22.json`,
`source-expansion-p1-p5-backend-2026-11-22.xml`,
`source-expansion-p6-runtime-2026-11-22.json` and `playwright/source-expansion-*`.

## Latest continuation and verification — 27 November 2026

- Fixed the reference-cache retry-policy upgrade to accept the actual SQLite
  `datetime` timestamp type. Old ordinary EIA failures can now adopt the
  five-minute retry; explicit 429/503 cooldowns remain protected.
- Fixed the news analysis route to use one `as_of` timestamp for the post-release
  candle gate, consensus selection, document context and derived analysis.
- Added/rechecked cache-only source status and recovery helpers. They do not call
  MT5, calculate a research decision, or expose raw values/keys. The running
  source doctor reported 17/19 ready; only FRED and BEA GDP were
  `NOT_CONFIGURED`.
- EIA's bounded keyless WCESTUS1 adapter is live in the app: 49 cached source
  observations, latest published week 13 November, with computed week change
  explicitly labelled `DERIVED_REFERENCE`.
- P9 source-consumer ledger and Validation source-use panel distinguish data
  availability from predictive skill. Shared upstream sources are grouped and
  optional context has no signal authority.
- A bounded live check of GDELT Document API timed out after about 11 seconds;
  no GDELT feed is shown as connected. The Cleveland Fed P7 pilot was then
  connected for source coverage and archived evidence only; Philadelphia
  SPF remains unconnected pending downstream-use review.

| Check | Observed on 27 November |
| --- | --- |
| Full backend after nowcast review fixes | 740 passed in 352.81 seconds, 1 existing Starlette/AnyIO deprecation warning |
| Focused source/news regressions | 75 passed, same dependency warning |
| Frontend unit and production build | 129 passed; TypeScript and Vite build passed |
| Frontend browser matrix | First 198-case run: 189 passed; 9 failed on 3 stale assertions repeated across viewport projects. Updated test assertions to match accessible event buttons and current user-facing copy; all 9 affected cases passed on rerun. No complete post-edit 198-case rerun was made. |
| Backend schema/data | Schema migration 17; SQLite `quick_check=ok`; 0 FK violations; 10 historical automatic records (latest 19 Nov) |
| Source health | 17/19 ready; FRED and BEA GDP `NOT_CONFIGURED`; EIA `READY`; no credentials displayed |
| Cleveland Fed nowcast contract | Live parser returned `READY`, 12 current observations via temporary DB; retrieval/parsing only, no accuracy claim |
| Nowcast review fixes | 36 focused tests passed: rollover state, five-minute transient retry, protected rate-limit cooldown and truthful source consumer |
| Ruff | `ruff check app tests` passed |
| Local market state | API ready; quote reported `LIVE` at verification time |
| Read-only runtime integration | 14/14 cycles over 180 seconds; 11 analysts aligned, replay `MATCH`, market `LIVE`, 0 errors |
| Short runtime smoke | 6/6 cycles over 62 seconds; 0 errors; maximum measured request 2.875 seconds |
| Actual new signals | None created for testing; 10 prior automatic research records remain |
| Replay and policy | Existing frozen replay set remains 246/246 `MATCH`; no policy promotion or gate relaxation |

Private verification artifacts are under ignored `output/`, including
`source-expansion-final-backend-2026-11-27-rerun.xml`,
`source-expansion-runtime-smoke-2026-11-27.json`, and
`source-expansion-runtime-soak-2026-11-27.json`. Frontend browser testing was
recorded in `output/playwright/source-expansion-e2e-2026-11-27` and the focused
rerun in `output/playwright/source-expansion-e2e-focused-2026-11-27`.

## Remaining queue and boundaries

- The earlier closed-weekend broker calibration error was followed by a later
  runtime check reporting LIVE; neither result guarantees continued availability
  or proves behavior after a future market reopening.
- FRED and BEA remain NOT_CONFIGURED without owner-provided server-side keys.
  Additional vintage/PCE contracts are not silently marked implemented.
- P5 rescheduling identities, full revision reconciliation and independently
  verified pre-release survey-consensus coverage are still incomplete.
- P6 deliberately uses the updated dataset from October 2026; full legacy auction
  history and precise original publication timestamps are not reconstructed.
- Cleveland nowcast is connected only as advisory current-period context; it has
  no reconstructed history or measured forecast skill. Review its
  [reuse terms](https://www.clevelandfed.org/privacy) before any redistribution;
  these do not establish a general commercial redistribution grant. Philadelphia
  SPF remains unconnected: the quarterly mean/median series are not monthly event
  consensus, and the exact downstream use contract remains unresolved.
- GDELT discovery remains unavailable from this machine after a bounded
  connection timeout. The EIA adapter is available but supplies lagged weekly
  reference context, not an immediate news actual.
- P10 source availability and replay checks pass, but there are too few
  independent forward labels to estimate incremental source skill or calibrated
  probabilities. P11's 24/72-hour soak and release assessment remain open.
- More APIs do not establish independence, calibrated confidence or profits.
  No model promotion, rule relaxation, broker/account/MT5/power changes, credentials,
  Git commit/push or deployment occurred. Existing unrelated edits are preserved.

## Reviewed primary contracts

- [Fed RSS](https://www.federalreserve.gov/feeds/feeds.htm)
- [NY Fed Markets API](https://markets.newyorkfed.org/static/docs/markets-api.html),
  [reference-rate timing](https://www.newyorkfed.org/markets/reference-rates/additional-information-about-reference-rates),
  [reference-rate terms](https://www.newyorkfed.org/privacy/termsofuse)
- [BLS limits](https://www.bls.gov/developers/api_faqs.htm),
  [CPI series identifiers](https://www.bls.gov/cpi/factsheets/cpi-series-ids.htm)
- [Census official bulk downloads](https://www.census.gov/econ_datasets/)
- [Treasury updated auction dataset](https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/treasury-securities-auctions-data-updated/),
  [legacy/new transition](https://fiscaldata.treasury.gov/featured-content/treasury-auctions-data-updates-enhancements/)
