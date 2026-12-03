# Broker-clock recovery fix — 2026-11-19 PHT

## Finding

The reported `FUTURE_BROKER_CANDLE_TIMESTAMP` was reproducible. MT5 was
connected, but gold's last tick had stopped advancing. The previous normalizer
inferred the broker offset independently from each tick's apparent age. A frozen
tick could therefore change the inferred offset from +2h to +1h, briefly appear
LIVE again, then become an uncorrected future timestamp and hide the chart.

Independent system-time comparison agreed with UTC; no Windows time or power
settings were changed. Same-broker advancing FX ticks confirmed a +2h offset.
The paused gold tick's raw timestamp was 22:59:59 UTC, normalized to 20:59:59 UTC
(04:59:59 PHT). It was old data, not a fresh market quote.

## Changes

- `market/timestamps.py`: separate explicit timestamp correction from calibration.
  Confirm a whole-hour offset using two advancing, time-consistent recent samples
  from one instrument. A frozen tick cannot prove or change that offset.
- `adapters/mt5.py`: keep calibration scoped to terminal path, broker server and
  account identity. Clear it on shutdown, identity loss or scope change. Check
  only up to three already-visible same-broker FX references per two-second probe
  while uncalibrated, prioritizing major pairs. No symbol selection, credentials,
  account switching or substitution of FX prices for gold.
- Reject non-finite/crossed calibration quotes. Preserve raw timestamps and the
  confirmed correction. Keep future-timestamp guards after normalization.
- Return recorded history with corrected timestamps even when the target tick
  is stale; the UI still labels the market STALE and withholds live prices/levels.
  Add an explicit recorded-candles notice; remove it when fresh ticks return.
- Add regression tests for paused ticks, false-LIVE prevention, peer calibration,
  recovery, UTC clocks, identity changes/errors, invalid prices, future ticks and
  bounded/prioritized reference reads. Stabilize one unrelated news API test's
  date fixture; production news logic is unchanged.

## Verification

- Backend: **301 passed**, one existing Starlette/AnyIO deprecation warning.
- Frontend: **59 unit tests passed**, TypeScript/production build passed.
- Affected Playwright regression selection: **18 passed** across desktop, tablet
  and mobile; the stale-price test now distinguishes the header status from the
  new feed notice. This was not a rerun of the full browser suite.
- Ruff and `git diff --check` passed (Git emits existing CRLF conversion warnings).
- Actual MT5 cold start recovered the +2h offset and 300 real M5 candles while
  correctly marking the frozen gold tick STALE. The service was restarted once
  to load the patch; MT5 and account configuration were left untouched.
- At **07:00 PHT**, gold started advancing again. The same running patched service
  and browser changed to LIVE automatically without another restart. At
  **07:01:53 PHT**, API tick age was **0.787503 seconds**, raw timestamp
  `2026-11-19T01:01:53Z`, normalized `2026-11-18T23:01:53Z`, offset **7200**.
  `/api/health` reported ready=true, market_data_status=LIVE,
  market_data_live=true. These are time-specific observations, not future uptime
  guarantees.
- Live UI checked at 375, 768, 1024 and 1440px: chart canvas present, no horizontal
  page overflow; M15/M5 history switching succeeded; browser console had no errors.
  Screenshots: `output/playwright/clock-fix-*.png` (local artifacts).
- SQLite `quick_check` was OK. The targeted raw-provenance audit found no +1h/zero
  offset rows; existing historical audit records were not rewritten.

## Limits and unchanged boundaries

Cold starts without any valid advancing visible broker instrument remain
unverified until calibration is possible. Supported calibration is UTC or a
positive whole-hour offset up to 14h. A genuine broker-clock/DST change requires
a fresh adapter session to recalibrate; it is not silently inferred from old
prices. One broker/session was exercised live; broader broker compatibility is
not proven.

The market-fetch defect is resolved in the tested environment. Signal publication
still requires its existing quality, agreement, timing and validation gates;
restoring quotes is not proof of profitable signals. No strategy thresholds,
order permissions or database schema were changed. Signal-only; no broker orders.
Changes are local and have not been committed or pushed.
