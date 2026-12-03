# Bot audit implementation — 19 November 2026

## Result and limits

Implemented the nine approved engineering upgrades. The running workstation is
still signal-only. No broker orders, account changes, strategy promotion, relaxed
publication gates, synthetic live signals, Git commits or pushes were performed.
This is a reliability and evidence-quality release, not proof of profitable signals.

| Upgrade | Implementation |
| --- | --- |
| Accurate blockers | Failed proof checks get failure explanations, not static success predicates. Calendar context is shown only when its decision ID matches the watch. Contradictory CLEAR/failed-proof snapshots explicitly require a refresh. |
| Optional-source resilience | Coordinator and per-reference snapshot boundaries preserve healthy core review and other healthy sources. Versioned cache validation and corrupt-JSON recovery permit bounded normal refresh. Required calendar/quote/risk failures still withhold. |
| Contract metadata | Reject non-finite, zero, negative and malformed broker metadata before publication/calculation. Invalid values are unavailable, not substituted. The profile helper also independently rejects non-finite point sizes. |
| Database lifecycle | Shared SQLite transaction ownership commits/rolls back and always closes. Applied to storage and optional-reference writes; atomic publication guards retained. |
| Contribution/timing ledger | Separates three core votes, professional module directions/conflicts, central vetoes, context and evaluation. Shows source/evaluation timestamps and measured shared-stage duration when decision IDs match. Runtime timing is outside deterministic replay inputs. |
| Full-policy shadow audit | Operator-protected API and Validation form evaluate frozen, fully eligible setups against completed M1 thresholds. Records per-exposure IDs, label version, coverage and outcomes. One-hour overlap clustering avoids counting adjacent watches as independent trials. |
| Cost stress | Configurable hypothetical extra points at 0×/1×/2×, applied to fixed-horizon close movement after recorded spread. Missing costs stay unknown; no TP/SL execution P&L or dollar-profit claims. |
| Cross-market visibility / confidence | Exact configured symbols, signed 20-bar returns, status and source timestamps. No new directional weighting. Session/regime/volatility cohorts, exposure/sample counts and evidence adequacy are visible; live probability remains NOT_ESTABLISHED without recorded forecasts and validation. |
| Official release reference | Philadelphia Fed MBOS adapter: bounded request, 15-minute persistent cache/backoff, strict CSV/index validation, source/period/units, distinct locally observed vintage values. News panel separates official current-file reference, public-calendar consensus and observed completed-M5 reaction. |

## Where to use it

- **Market desk → Review evidence:** current blocking requirements.
- **Research network → Decision contribution ledger:** votes, professional risk
  modules and contextual returns. Expand an observer for its input time and stage.
- **Validation → Research intelligence lab → Outcome experiments:** full-policy
  audit, hypothetical costs and session/regime evidence. Requires the existing
  locally configured operator token; this release does not change authentication.
- **Reserve a future evaluation period:** remains an explicit operator action.
  Outcomes inside an active reservation are withheld until its end. The period is
  policy/broker scoped, append-only, and is not guaranteed blind because other
  market views remain visible. No production period was silently reserved.
- **News intelligence → Philly Fed Manufacturing Index:** official published
  reference, public calendar values and observed reaction remain distinct.

## Verified local evidence

- Final backend suite: **429 passed**, with one dependency deprecation warning.
- Frontend units: **75 passed**; TypeScript/production build passed.
- Existing browser suite: **147 unique cases passed across desktop, tablet and
  mobile**, including targeted reruns. The first run had 141 passing cases and
  six failures from outdated wording/contradictory fixtures; after updating the
  expectations, one loading-timeout case passed when rerun alone. These were not
  147 successes in one uninterrupted run.
- Additional real-browser check: 11 reports, contribution ledger, matching timing,
  operator-token/cost-form wiring, official-news panel, and no horizontal overflow
  at 1920, 1366, 768 and 390 pixels. The form-result fixture was browser-only and
  intercepted; it persisted no experiment or signal to the live database.
- Fixed an observed grid-layout gap: opening one observer no longer stretches its
  closed neighbour. Browser measurement changed from equal ~353px heights to an
  expanded ~334px card beside a compact 80px closed card.
- Live read-only probe: advancing quotes, all 11 decision IDs aligned, RUNNING
  worker, two WebSocket clients with ordered heartbeat/quote/bar messages, SQLite
  quick_check OK and no automatic signal missing replay evidence.
- All **six existing automatic records replay MATCH**. All **32 original history
  payload hashes remained unchanged**. No synthetic history was added.
- Live official CSV fetched/parsed successfully in an isolated temporary DB;
  immediate Windows cleanup succeeded without forced garbage collection.
- Ruff and whitespace checks passed.

Initial focused regressions reproduced optional-source exceptions, invalid numeric
and malformed metadata, corrupt cache payloads/JSON, missing closure and missing
operational timing before their fixes. Required-data rejection/publication/replay
regressions remain in the backend suite.

## What the historical audit actually says

The six existing automatic watches form **two non-overlapping one-hour exposure
clusters** under the reporting heuristic; four watches are excluded as overlaps.
Both clusters have complete M1 observation coverage: one stop-first and one
TP1-then-stop observation. Candle touches are not executable fills, and clustering
does not prove statistical independence. There are no pre-registered new-policy
labels or stored probability forecasts supporting a calibrated probability.

Unknown commission/slippage/financing, scarce independent evidence, unconfigured
broker context symbols and genuine licensed futures flow remain limitations.
No policy was promoted or made execution-capable. Heavy concurrent testing caused
some source-age rejection; stale quotes were correctly withheld rather than used
to manufacture a signal. Overnight uptime and native terminal hangs were not
validated in this session.

## Compatibility and provenance

New default: `mtf-research-v10-resilient-inputs`; v8 and v9 remain supported for
offline replay. Old evidence is not migrated into the new policy or rewritten.
The new lab's current-policy sample starts with v10; historical v9 observations
are historical, not evidence of v10 performance.

The official [MBOS downloads](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/manufacturing-business-outlook-survey)
and [methodology/revisions](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-methodology)
were checked directly. The downloadable CSV is revisable history, not an original
release-time vintage or a consensus feed. Other release families remain pending
unless their actual values are supplied by their labelled source. No universal
news direction predictor or instantaneous free news feed is claimed.

Evidence artifacts (ignored `output/`): `bot-remediation-final-backend.xml`,
`bot-remediation-live.json`, `bot-remediation-verification.py`, and
`playwright/bot-remediation-*.png/.js`.
