# Reliability gap audit — 19 November 2026

## Scope and result

Audited the running read-only XAUUSD research pipeline, live delivery, automatic
publication, history and notifications. Reproduced failures with focused tests
before patching. The changes below are loaded in the local service. Existing
unrelated working-tree changes were preserved. No commit, push, account changes,
strategy promotion or order execution was performed.

These fixes improve delivery and evidence integrity. They do not establish a
profitable strategy or a higher win rate, and do not remove legitimate blockers.

## Patched gaps

| Gap | Effect before the patch | Correction and regression coverage |
| --- | --- | --- |
| Slow live-stream client | One stalled send could hold the quote poller indefinitely and delay healthy tabs. | Concurrent delivery with a bounded per-client timeout; failed peers are removed/closed. A stalled-peer test verifies healthy delivery continues. |
| Overlapping live writes | Quote and research broadcasts could write concurrently to one socket. | Per-peer send locks serialize writes and sequence assignment. Concurrent-send regression verifies ordering. |
| Failed or obsolete provider read | A cached quote could remain marked LIVE after a provider exception; a previous-symbol failure could poison the newly selected source. Repeated start could orphan another poller. | Current-generation failures withdraw the cached LIVE state without changing its evidence timestamps; obsolete failures are ignored; start is idempotent. Recovery/source-switch tests cover these paths. |
| Quote ages during evidence collection | Calendar/bootstrap work could make the original quote obsolete before analysis, unnecessarily withholding an otherwise timely review. | Refresh an aged observation once before analysis and use that same captured quote for both analysis and frozen evidence. |
| Publication races and elapsed freshness | Cycle-start time could allow an expired review or stale quote to publish. A source switch, acknowledged pause or database wait could occur after initial checks. | Validate nonempty passing proof, source identity, anchor, actual publication time, normalized tick age and observation age. Recheck deadline/freshness/controls inside the final SQLite write transaction after acquiring its lock. Record the captured quote and actual publication time. |
| Publication before durable replay | A replay-capture failure could leave a published alert without its decision evidence. | Persist replay first; publish only the newly captured decision, then notify clients. Capture-failure and duplicate-decision regressions verify no new publication. |
| Browser freshness and late AJAX | Tick age and packet age were checked separately, allowing an aged tick to appear fresh. Delayed history responses could replace newer outcomes or a different source's history. | Add elapsed packet time to tick age; reject invalid ages. Accept history only for the verified active broker/symbol and a non-older observation; clear history on source change. |
| Missed recovered notification | The cursor advanced even when an unready source suppressed the alert, so fresh quotes arriving later could never notify it. | Retain the cursor while unready; notify once on recovery if still valid. Preserve first-load baselining, expiry, proof and source checks. |

Primary implementation: `backend/app/services/live.py`,
`backend/app/services/pipeline.py`, `backend/app/storage/database.py`,
`frontend/src/App.tsx`, `frontend/src/services/liveFreshness.ts`,
`frontend/src/services/signalHistoryState.ts`,
`frontend/src/services/signalNotifications.ts`.

## Verification

- Full backend suite: **339 passed**, one dependency deprecation warning.
- Full frontend unit suite: **71 passed**; production TypeScript/Vite build passed.
- Ruff passed; publication guards rerun after the final test-import cleanup:
  **14 passed**. Git whitespace check passed.
- Existing affected Playwright regressions: **18/18 passed**, across desktop,
  tablet and mobile. Coverage includes silent-stream AJAX recovery, closed-market
  handling, stale-level withdrawal, signal alerts/history and research-bot UI.
- A first browser run exposed the missed-alert cursor bug; the final run above
  passed after its fix. A load-sensitive calibration test fixture was also fixed:
  its fake worker now waits for the test's guaranteed cleanup signal instead of
  auto-releasing on an eight-second wall-clock timer. No calibration policy changed.
- Browser-only controlled recovery against the built local app passed: no alert
  while stale, one alert after fresh-quote recovery, no repeated alert after
  dismissal, and an older AJAX response cannot replace newer history.
  Fixture data stayed in the private browser; no database writes.
- Actual history/filter/postmortem flow passed at **375, 768, 1024 and 1440px**,
  without horizontal overflow. Six records and their four stop-first / two
  TP1-then-stop observations remained aligned across the UI.

### Actual MT5/local service evidence after restart

Read-only probe at approximately **08:25 PHT**:

- Health ready and market-data-live were true.
- Four concurrent-read rounds: normalized ticks advanced from
  `2026-11-19T00:25:41Z` to `00:25:49Z`; reported tick ages **0.89–1.51s**.
- Research worker RUNNING, no reported last error. All **11** reports shared the
  same nonempty decision ID in every round.
- HTTP round-trip ranges in this short sample: quote **9–254ms**, pipeline
  **342–520ms**, history **356–552ms**, research **511–713ms**. These are
  observations, not latency guarantees or proof of improvement over another run.
- Two simultaneous real WebSocket clients each received heartbeat, quote,
  bar-update and heartbeat with strictly increasing sequences.
- SQLite `quick_check`: **ok**. Existing **six automatic signals**, all linked to
  replay evidence. No synthetic signals were inserted. Current publication check
  remained **WITHHELD / PUBLICATION_PROOF_NOT_ELIGIBLE**; no new eligible live
  publication was witnessed during this short verification window.

Reproduction helpers/artifacts are under ignored `output/`:
`reliability-readonly-probe.py`, `playwright/reliability-recovery.js`,
`playwright/signal-outcomes-smoke.js` and four-width history screenshots.

## Remaining limits

- The historical six automatic watches are a small, overlapping sample. Earlier
  outcome review found four stop-first and two TP1-then-stop observations; these
  changes do not reverse those results. No profitability or calibrated probability
  claim is supported. See `SIGNAL_OUTCOME_REVIEW_2026-11-19.md`.
- Optional cross-market inputs and genuine executed order flow still require
  suitable configured/licensed sources. Missing evidence is not fabricated and
  must not be relabelled as healthy merely to increase publication frequency.
- PC sleep, power loss, connectivity, broker closure and an unresponsive native
  MT5 call cannot be eliminated by browser/WebSocket timeouts. Worker backpressure
  bounds duplicate work; it cannot safely force-cancel a native provider call.
- This was a bounded local verification, not an overnight soak or a witnessed new
  live signal cycle. Real source/account switches and real terminal failures were
  not forced on the signed-in terminal; controlled regressions cover those paths.
- Signal-only boundary, frozen research policy/evidence, completed-candle rules
  and broker-specific lineage remain unchanged. Refresh an already open tab to
  load the new frontend bundle.
