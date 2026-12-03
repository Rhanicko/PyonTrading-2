# Research intelligence implementation — 2026-11-16

Objective: connect the recorded live policy, bot evidence, broker-scoped replay,
availability diagnostics, horizon outcomes and source provenance. Research only;
no broker orders, automatic promotion or promises of profitability.

## Implemented foundation

- Raw decision-time quote, six candle windows (including explicit forming flags),
  calendar, macro schedules, context, depth and local controls captured with a
  versioned fingerprint. Full coordinator replay uses these inputs only.
- One trace shared by bot reports and live watch. New broker-scoped compressed
  records preserve the first observation per policy/bar; legacy records untouched.
- Availability-only single-blocker analysis and paired vote agreement. Neither is
  a performance claim or an instruction to remove a live gate.
- Offline 15/60/240-minute completed-close return labels, non-overlap, gap/future
  exclusion, spread stress and session/regime cohorts. No assumed broker fills.
- Operator-protected future-period reservation and experiment registry;
  registered periods excluded from automatic and archive horizon selection.
- Owner-supplied probability-audit endpoint: chronology checks, Brier, log loss,
  reliability bins and Wilson intervals. This does not establish live probability.
- Moving-block mean intervals require at least 30 labels and remain diagnostics,
  not a calibrated win probability or an account-equity Sharpe ratio.
- Durable scoped review events, cursor catch-up API and post-worker WebSocket
  notification. The client checks bot/watch trace identity and queues a completed
  review behind an already-running AJAX request rather than losing the wake-up.
- BLS v1 published CPI observations on the optional macro worker, eight-second
  timeout, two-MB response limit, six-hour persistent cache/cooldown and HTTP
  Retry-After handling. `-` missing markers are listed rather than filled; source
  errors retain explicit status. Values/revisions preserve first-observed time,
  not an invented original release timestamp. No consensus or directional vote.
- Forward-only SQLite migrations 10–12; compressed input snapshots and scoped
  decisions/events. Original legacy evidence remains unchanged.

## Verified evidence

- Full backend: **188 passed**, one existing Starlette/AnyIO dependency
  deprecation warning. Ruff: passed.
- Full browser run: **138 passed**, Chromium desktop/tablet/mobile. After the
  final queued-event guard/anomaly alert, **18 affected cases passed** across all
  three projects. The complete suite predates that last guard; the new queue case
  was included in the final affected run. Frontend unit tests: **39 passed**;
  TypeScript/Vite production build passed. Diff whitespace check passed.
- Live read-only audit: **331.3 seconds**, **121 HTTP checks**, **25 observations**,
  **zero audit errors**, **21 matching recorded replays** after four initial
  observations had no new-format record. Eleven bots and the live watch shared
  one trace. Market status was LIVE. Automatic publications in the audited new
  sample: **zero**. This is functional evidence, not profitability evidence.
- BLS live integration: **21 published observations** retained, one missing
  period explicitly listed, READY cache state. An initial parsing failure on the
  source's `-` marker was reproduced, regression-tested and fixed. No substitute
  data was used. The first failed snapshot remains reproducible as it was.
- Live UI: replay button returned MATCH; desktop and mobile lab screenshots
  saved under `output/intelligence-2026-11-16/`. Both were visually inspected;
  final live 390px layout had no horizontal overflow. Browser console error-level
  check after reload returned zero errors; verbose password-field DOM advice was
  present and is not a claim of zero console messages.
- SQLite quick check: `ok`; zero foreign-key violations; zero baseline rows
  changed/missing across signal history, frozen decisions, research runs, both
  outcome-label tables and market candles. Pre-update backup passed integrity.

Artifacts: `output/intelligence-2026-11-16/live-audit.json`, `before-update.db`,
`lab-desktop.png`, `lab-mobile.png`. Runtime artifacts are ignored by Git.

Final backend/frontend loaded at `127.0.0.1:8765`. After a health-readiness barrier,
the final **22.5-second** smoke run had **15 HTTP checks**, **three observations**,
**three MATCH replays**, **zero errors** and zero publication consistency anomalies.
At that sample there were four scoped evaluated records and zero published alerts.
`live-final-ready.json` is the final short-run artifact. An earlier final probe
started before the server bound its port, recorded one connection refusal and
is retained separately as `live-final.json`; it is not presented as a clean run.
No broker terminal was stopped, order sent, model promoted, Git commit created,
push performed or deployment made.

## API and usage

| Route below `/api/research/intelligence` | Method | Boundary |
| --- | --- | --- |
| empty suffix | GET | Current-broker/current-policy sampled diagnostics |
| `/replay/{record_id}` | GET | One scoped original snapshot; no network fallback |
| `/events?after_id=0&limit=100` | GET | Durable ordered scoped catch-up |
| `/horizons` | POST | Operator token; at most 100 scoped decisions/50k bars; persisted experiment |
| `/forward-window` | POST | Operator token; future aware start/end, append-only reservation |
| `/probability-audit` | POST | Operator token; at most 5000 owner-supplied timestamped binary forecasts |

POST requests require `X-Pyon-Operator-Token`, matching `PYON_OPERATOR_TOKEN` at
startup. Reservation dates are a user choice; no production window was silently
registered. Per-policy selection stops before the earliest reserved start. This
lab withholds reserved outcomes until their end; other live charts/journals remain
visible. Reservation alone cannot guarantee that a human has not inspected data.

Probability audit observations contain `probability`, binary `outcome`, aware
`trained_until`, `predicted_at`, `resolved_at`; chronology is enforced. The report
is owner-supplied experimental evidence, not certified live independent forecasts.
Live probability stays unavailable and no promotion endpoint was added.

The displayed bot reports are deterministic coordinated modules, not eleven
independent learning agents. Dependency metadata identifies shared report inputs;
paired agreement does not establish statistical independence or incremental edge.

## Scope / what is not complete

This release implements the connected evidence foundation, not every proposed
research expansion. Full historical live-policy replay is available only where
original decision-time inputs exist; old candles cannot reconstruct old quotes,
calendars, controls or source interruptions. Horizons are evaluation labels, not
new validated scalp/intraday/multi-hour playbooks. Current publication gates were
not loosened and no claim of profitable signals or higher accuracy is made.

## External prerequisites / deliberately unclaimed

- Licensed CME GC trades/depth and history, broker bid/ask history and complete
  commission/slippage/financing evidence are not available through code changes.
- ALFRED/FRED requires a configured integration/key; COT is lagged positioning,
  not live order flow. No synthetic substitute or guessed broker symbol.
- Official public macro APIs are not low-latency release feeds. Consensus needs a
  legitimate provider and a snapshot archived before each release.
- Independent future outcomes take time. Neither existing tests nor a successful
  replay demonstrate positive expectancy or calibrated trading confidence.
- New horizon playbooks, learned regime routing, challenger promotion and a
  statistically justified overfitting/uncertainty study require separate measured
  experiments. Current research gates remain unchanged.

## Follow-up: free official sources selected by the user

Implemented Treasury daily real yields (5/10-year) and CFTC disaggregated
futures-only gold positioning alongside the existing BLS reader. Full endpoint,
units, timing, access, cache and licensing boundaries are in
[Free official sources](FREE_OFFICIAL_SOURCES.md). The new sources appear under
Validation → Source contracts and limitations, not as more main-chart clutter.
They are captured with the same decision input fingerprint/replay as the bots.
They do **not** supply new live votes or inflate confidence.

Problems reproduced and resolved:

- A missing/failing official-schedule adapter could starve public context refresh.
  Optional sources now refresh independently; failure remains logged/status-labelled.
- A recently downloaded but old report could look current if freshness meant only
  transport time. Separate publication-period-age checks flag it delayed.
- XML declarations encoded as UTF-16 could bypass a byte-only entity check.
  The official UTF-8 contract is enforced before parsing/declaration checks.
- Retrieval and relative `Retry-After` originally used request-start time. New
  controlled-clock regressions require response-completion timing. Existing frozen
  evidence is not rewritten; retrieval is never treated as original release time.

Live provider observations (2026-11-16):

| Provider | Cache result | Latest period returned | Stored observations |
| --- | --- | --- | --- |
| BLS CPI | READY; one missing historical period retained | 2026-M10 | 21 |
| Treasury real yields | READY | 2026-11-13 | 436 (two series) |
| CFTC gold positioning | DELAYED; 13-day-old report, despite successful fetch | 2026-11-03 | 208 (four series, 52 weeks) |

These are this run's source observations, not promises about later availability.
Government schedules/calendar and exact broker cross-market symbols are separate.
Unconfigured DXY/US10Y/WTI/volatility and missing licensed flow remain explicitly
unavailable. COT does not unblock order-flow research or replace broker XAUUSD.

Final verification after the timing fixes:

- Backend `python -m pytest -q --tb=short`: **210 passed**, one pre-existing
  Starlette/AnyIO deprecation warning. Ruff: all checks passed.
- Frontend `npm.cmd test`: **39 passed** across nine files;
  `npm.cmd run build`: TypeScript/Vite passed.
- Full `npx.cmd playwright test --workers=1`: **141 passed**, desktop Chromium,
  tablet Chrome and mobile Chrome (11.6 minutes). Separate affected lab run:
  six passed, including failure recovery and delayed/value display.
- Actual running app inspected at 375/768/1024/1440px; no horizontal overflow;
  live source values/periods visible. Browser console: zero errors/warnings
  (two informational messages). Screenshots:
  `output/playwright/official-context/cot-{width}.png`.
- `audit-intelligence.py --seconds 330`: **333 seconds, 95 HTTP checks,
  19 observations, 19 MATCH replays, zero errors**. All 11 bot reports and the
  watch shared the current decision trace; no automatic signals were published.
  The next completed-M5 record included both new source envelopes.
- After loading the final code and waiting for readiness: **31.5 seconds,
  15 HTTP checks, three MATCH replays, zero errors**.
- SQLite integrity `ok`, foreign-key violations zero. Every baseline row across
  signal_history, frozen_research_decisions, research_runs, research_labels,
  paper_decision_labels, market_candles, intelligence_decisions and
  intelligence_macro_vintages was retained unchanged in the comparison.
  Normal background additions were not treated as audit modifications.

Artifacts: `output/official-sources-2026-11-16/before-sources.db` (verified backup),
`live-audit.json`, `live-verified.json`, `source-snapshot.jsonl` and server logs.
The final local service remains on `http://127.0.0.1:8765`. MT5 was left running.
No Git commit/push, deployment, broker orders or model promotion occurred.

This validates integration, failure handling and reproducibility—not positive
expectancy. There were still zero automatic publications during this audit.
Independent future cost-aware validation and the earlier listed research work
remain required before claiming better trading accuracy.
