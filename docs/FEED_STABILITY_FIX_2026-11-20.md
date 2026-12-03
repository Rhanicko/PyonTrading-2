# LIVE/STALE and dashboard stability fix — 2026-11-20 PHT

## Reproduced causes

- A 50-second read-only localhost probe received 23 LIVE WebSocket quotes, with
  no four-second stream gaps and maximum observed receipt age of 226 ms. Eight
  quotes had signed tick ages from -27 to -413 ms: broker timestamps were slightly
  ahead of the local clock. The old UI permanently rejected those packets for a
  negative age measured at observation time, even after that tick was in the past.
  The source was not disconnected in that observation window.
- In the old live browser, a 20-second observation sampled STALE 69 times and
  LIVE 27 times, with four transitions. Chart height switched between 255/294px,
  and its top moved between 213/174px.
- A conditional stale-feed notice consumed chart layout space. Separately, any
  snapshot request error removed the fitted-desktop class, replacing its grid.
  Browser regression reproduced a 39.39px chart movement on the first transition.
- A transient snapshot error could remain visible after quotes resumed because
  no successful snapshot retry was scheduled from that recovery.

## Patch

- Interpret signed tick age at the current observation age. A future tick remains
  unusable until the local clock reaches its normalized source time. A measured
  clock lead beyond two seconds, nonfinite values and genuinely stale observations
  remain unusable. The five-second current tick-age and six-second observation-age
  limits were not increased.
- Retain at most one previous verified observation to bridge only the brief future
  maturity wait. It must still independently pass freshness checks and have the
  same symbol/source scope. Do not modify its timestamps or prices. New STALE,
  DISCONNECTED or SOURCE_ERROR states withdraw data immediately; they cannot use
  this fallback. Source changes/disconnects clear the buffer. Older HTTP responses
  cannot overwrite a newer observation.
- Keep the existing fitted desktop grid after recoverable errors while recorded
  candles remain available. Place feed/error notices inside the chart stage as
  visible overlays, so they do not resize the canvas or push support cards away.
  Setup/empty states and non-desk pages retain their normal error display.
- Retry failed snapshots on resumed LIVE packets, bounded to one recovery attempt
  per ten seconds. The error clears only after a successful source-scoped refresh.
  This neither changes broker state nor relaxes publication/validation gates.

## Verification

- Red/green: signed-age maturity, fresh-only buffering, hard-failure withdrawal,
  cross-symbol/excessive-future rejection, response ordering, actual WebSocket
  maturity in React, stable chart geometry and transient-error recovery.
- Full frontend suite: 93 passed; typecheck and production build passed.
- Targeted browser suite: 27 passed across desktop/tablet/mobile Chromium. Includes
  desktop viewport fit, all workspace widths, calendar layout/failure handling,
  stale-level withdrawal, stopped-quote withdrawal and the new regressions.
  A final additional unit regression clears the historical quote buffer across
  source failure, so a later pending tick cannot revive pre-failure data.
  Following that hardening, 12 final stale/clock/recovery browser cases passed
  again across all three Chromium projects.
- Full backend suite: 469 passed. Backend code was unchanged. Ruff and whitespace
  checks passed. Existing Starlette/AnyIO deprecation and Vite's >500 kB main-chunk
  advisory remain; neither warning was hidden.
- After loading the new frontend, another 20-second real-browser observation
  sampled LIVE 96 times, with zero status transitions. Chart height/top stayed at
  294/174px. Eight distinct bids and nine observation timestamps showed continuing
  updates rather than a frozen price. These short before/after observations used
  different moments/load; they are not an uptime or controlled latency benchmark.
- Real responsive checks at 375/768/1024/1366/1920px had no horizontal overflow.
  At 1366×768 and 1920×942, the calendar ended 10px above the viewport bottom.
  Smaller screens retain normal vertical scrolling. Browser console: zero errors
  and warnings in the observed session.
- Real terminal/quote failures can still produce delayed/stale states. This patch
  must not conceal them. No claim of uninterrupted 24/7 delivery is made.

## Evidence and scope

Read-only diagnostic: `output/probe_feed_stability.py` and
`output/feed-before-2026-11-20.json`. Browser results:
`output/feed-stability-browser-2026-11-20.json`. Responsive screenshots:
`output/playwright/feed-stability-*.png`.

Only frontend source/tests and this documentation were changed for the patch.
Built assets were copied locally, assets first and index last. The backend and
MT5 terminal were not restarted, no Windows clock/power settings or broker
credentials were changed, and no orders, test signals, commits or pushes occurred.
