# Signal-only workspaces and collection recovery

Verified locally on November 20, 2026 PHT. No commit, push or public deployment.

## Product boundary

PyonTrading fetches market data and coordinates research analysts. It does not
connect trading accounts for execution, read account balances, manage positions,
place broker orders or self-promote a trading model. MT5 remains the read-only
quote/candle/contract/source-metadata boundary. Credentials stay in MT5.

Removed HFM account selection/portal links, demo safety binding, balance/equity
polling, their client types/helpers, adapter functions, configuration fields and
three API routes. Historical audit documents and immutable evidence are retained.
Unknown API URLs now return JSON 404 instead of the frontend HTML page.

## Interface

- All six views use the available screen width rather than a centered 1180px
  content column. The market desk retains its viewport-sized chart-first layout.
- Research uses a setup rail plus an adaptive analyst grid. Validation, history,
  sources and controls use consistent full-width grids and readable type.
- Automation is now **Monitoring**; old `?view=automation` links still resolve.
  Only research pause/resume and optional plugged-in idle-sleep protection remain.
- Monitoring controls are above the fold at 1366x768, use an accessible form and
  accept Enter. Archive timestamps/legacy gaps are expandable; main health and
  publication states stay visible.
- A six-stage source/archive/analyst/publication/outcome/validation view exposes
  dependencies without treating worker uptime or vote agreement as profitability.
  Missing, stale and unavailable evidence never becomes a positive confidence score.
  A fresh eligible snapshot cannot override blocked coverage, missing worker
  verification or a worker-health veto in the publication-readiness display.

## Backend recovery

Verified completed broker history can now be archived while a quote is STALE,
DELAYED or MARKET_CLOSED, provided the terminal/broker identity is verified and
the candle read itself is valid. Such cycles do not enqueue live decisions or
publish new signals. Disconnected/error sources still fail closed.

Recent collection detects an old archive tail and expands the read with overlap,
capped at the existing per-timeframe bootstrap limits. It no longer relies only
on total stored candle count. Broker identity is checked around both bootstrap
and recent native reads to prevent writing another broker's bars under the old
source identity. The monitoring summary now reports STALE_REVIEWS for an overdue
last review, even if no later review exists to close the outage interval.

## Verification

- Full backend: **429 passed**. One upstream Starlette/AnyIO deprecation plus
  JUnit xunit2/record_property reporting warnings; no failed tests.
- Frontend: **78 unit tests passed**, TypeScript and production Vite build passed.
- Full browser run: 133/135 initially passed. Two tests expecting the MT5-close
  guidance passed after restoring it. All 135 cases therefore passed with reruns.
- Final monitoring/form/layout changes: **24 affected browser checks passed**
  across desktop Chromium, tablet Chrome and mobile Chrome. These include three
  new viewport/keyboard cases, giving 138 unique browser cases covered overall.
  Nine final browser gate/control checks also passed after the worker-veto guard.
- Running production app: all six views checked at 375, 768, 1024, 1440 and 1920px;
  **30 page/width combinations completed without horizontal page overflow**.
  Screenshots are under `output/playwright/signal-only-*`.
- Ruff and `git diff --check` passed. Existing user changes were preserved.
- App loaded on localhost:8765; health, pipeline and history returned 200. All
  three retired account APIs returned 404. No account/control changes were made
  during live verification. Pause/resume and power-control tests used fixtures.

## Actual source and data results

The active source is MetaQuotes-Demo / exact XAUUSD, not an HFM execution account.
After loading this patch, the worker automatically recovered **334 M1** and
**66 M5** completed bars while the current quote remained stale. All four recent
automatic signals changed from incomplete derived coverage to **59/59 M1 bars**:
three TP2-before-stop paths and one stop-first path. These are price touches,
not fills, executed profits or a statistical accuracy estimate.

SQLite quick_check is **ok**. SHA-256 comparisons of all columns in the original
**36 signal_history rows** match before/after. Ten automatic publications remain;
no synthetic live signals were inserted. Derived outcome displays changed only
because real missing candles became available. A real coordinator response had
**11 reports sharing its decision ID**. Worker status RUNNING, zero worker failures
and no last error; monitoring correctly reported STALE_REVIEWS and publication
BLOCKED while the source tick stayed stale.

Evidence: `output/signal-only-live-before.json`, `output/signal-only-live-after.json`,
`output/signal-only-backend-2026-11-20.xml`, browser JSON reports under `output/`,
and production screenshots under `output/playwright/`.

## Remaining limits

No profitability, higher win probability or uninterrupted 24/7 operation is proven.
The PC, backend and MT5 must remain running; sleep stops real-time collection.
Keep-awake stays opt-in and does not override manual/lid sleep. Current stale
quotes correctly withhold new publication. Broker retention and bounded windows
can leave older/longer outages incomplete. Unknown fills, tick ordering, commission
and other costs remain explicit; signal rules, weights and promotion gates were
not weakened or changed by this cleanup.
