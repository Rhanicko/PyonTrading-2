# Dashboard polish — 2026-11-18 PHT

## Scope

Interface and job-feedback improvements on the existing React/FastAPI workstation.
No strategy thresholds, publication gates, frozen decision payloads, broker-order
boundary, providers or database schema were changed for this polish task.
Existing unrelated local changes were preserved. No commit, push or deployment.

## Changes

- One compact chart command row: instrument, source, timeframe and indicator controls.
  Repeated candle-count text is retained as a chart-title tooltip; the completed
  candle count and forming-bar timestamp remain below the chart.
- Quieter panels, consistent radii and spacing, readable proportional navigation,
  and monospaced market values. The chart remains the primary desktop surface.
- The setup rail fits its content rather than stretching an empty card. Expanded
  evidence has bounded scrolling; research navigation and snapshot actions stay
  outside that scrolling content.
- Entry, stop, TP1 and TP2 remain a clearly labelled 2×2 **indicative** scenario.
  Eligibility is separate: checking, source verification required, awaiting
  confirmation, indicative/unqualified, or qualified research. Qualification
  requires current evidence, displayed levels and all publication checks passing.
  It is not a win probability, validated profitability or an order instruction.
- Removed redundant review-time/explanation paragraphs from the default rail.
  Frozen proof, top-down confirmation, bot/source details and invalidation rules
  remain available under Review evidence.
- Initial state no longer describes zero observed bots as “All sources ready”.
- Tick-activity pane now uses 18% of chart height, bounded to 52–96px, preserving
  price-chart room on shorter screens. Chart persistence, manual zoom/pan,
  broker/symbol/timeframe scope, default view and disabled auto-scale are unchanged.
- Archive jobs now expose additive `job_started_at_utc` and
  `job_finished_at_utc` fields. The frontend reports elapsed time from the server
  start, with indeterminate progress and explicit background/rejoin guidance.
  No percentage-complete or estimated completion time is invented.

## Verified evidence

- Backend: **283 passed**; targeted archive coordinator tests **12 passed**.
  Ruff passed. One pre-existing Starlette/AnyIO deprecation warning remains.
- Frontend unit tests: **56 passed**, including three new dashboard/readiness
  regressions. Production TypeScript/Vite build passed.
- Browser matrix: **147 cases run across three profiles; 145 passed and two
  spacing assertions failed** in the full run. Corrected the remaining action-gap
  spacing, then **all 18 affected browser regressions passed** across desktop,
  tablet and mobile, including both prior failures. The full matrix was not
  repeated after that last CSS change. Earlier development passes also exposed
  removed-copy assertions, updated for the intentional compact UI.
- Controlled browser-only source fixtures: qualified, unqualified scenario and
  stale-source rendering; stale research hides levels. Six viewport widths:
  1920, 1366, 1280, 1024, 768 and 375px; no horizontal overflow; desktop actions
  remained visible, including with evidence/top-down detail expanded.
- Controlled background job: elapsed clock rejoined a server start 65 seconds
  earlier, advanced from 1:10 to 1:13, used one POST and one status poll, then
  stopped polling on leaving Validation.
  Fixtures did not create database signals or alter broker/account state.
- Live service: all six workspace views at 1366 and 375px opened without page
  exceptions or horizontal overflow. HTTP readiness true, quote LIVE; all 11
  bot reports shared the current decision ID. The initial real watch was WITHHELD.
  The real screenshot at 20:49:50 PHT showed WATCH SHORT with 11/11 checks and
  qualified research; a later API sample after reload was ACTIVE_RESEARCH_WATCH
  with publication WITHHELD. These are time-specific source observations, not
  profitability or automatic-publication proof. Controlled screenshots are
  separately labelled below. Horizontal chart zoom changed through a real wheel
  gesture and survived live data updates and reload.
- Real read-only archive job after restart: acknowledgement **2.14 seconds**;
  duplicate start joined the same job; **32,178 completed M5 candles / nine
  strategy results**, completed in **334.44 seconds** under concurrent test load.
  Start timestamp was retained, finish was later, and broker/symbol scope matched.
  A follow-up health request took 0.84 seconds and the quote remained LIVE.

## Artifacts

Ignored local evidence lives in `output/playwright/`:

- `polish-before.png`, `polish-live-final-1920.png`
- `polish-qualified-{width}.png` (controlled rendering, not published signals)
- `polish-expanded-1366.png`, `polish-scenario.png`, `polish-stale.png`
- `polish-background-validation.png`
- `polish-live-market-desk-{width}.png`, `polish-live-research-network-1366.png`
- `polish-checks.cjs`, `polish-job-feedback.cjs`, `polish-live-views.cjs`,
  `polish-live-job.py`

## Remaining boundaries

This work does not establish signal profitability, complete execution costs or
24/7 availability through sleep, power loss or provider outages. Archive validation
remains CPU-heavy on this PC; the timer is visibility, not a speed-up. No claim of
increased market accuracy or higher signal frequency is made. The system remains
signal/research-only and cannot place or manage broker orders.
