# Source/chart recovery patch — 21 November 2026 PHT

## Finding

Reproduced the screenshot's BROKER_CLOCK_CALIBRATION_PENDING with the actual
MetaQuotes-Demo XAUUSD connection. MT5 was connected, but no advancing tick was
available to establish the session-local clock after startup. The adapter
correctly withheld unverified pricing; the display incorrectly had no recovery
path to its already recorded, normalized broker history. Restarting on a closed
market could therefore leave a blank chart indefinitely.

A second browser regression reproduced delayed recovery: a first fresh stream
quote did not request a complete native snapshot when the previous requests had
succeeded with unavailable/archived data. The chart could remain labelled as
archived until a later bar-close or refresh.

## Changes

- Display-only `/api/candles` recovery reads SQLite in read-only mode and requires
  the currently identified exact broker, configured symbol and requested frame.
  It returns STALE / MT5_LOCAL_ARCHIVE, original raw/normalized timestamps and
  RECORDED_HISTORY_ONLY / LIVE_PRICE_AND_SIGNALS_WITHHELD. It neither creates nor
  migrates a missing database. Unknown broker, failed identity or invalid history
  does not substitute another source.
- Native M30 had no research archive. When absent, the display can aggregate six
  contiguous completed same-broker M5 bars per aligned M30 bucket. Missing slots
  and mixed clock metadata skip that bucket. The distinct source is
  MT5_LOCAL_ARCHIVE_M5_AGGREGATE; no broker spread is invented. Nothing is written
  back as native M30 or fed into live research.
- The clock-pending UI says VERIFYING CLOCK, explains the wait and automatic
  retries, labels recorded charts and their date/time, and offers expandable
  help plus a read-only Check source action. The underlying API SOURCE_ERROR
  remains explicit until independent calibration succeeds.
- A newly verified stream source requests a bounded/coalesced complete snapshot,
  removing the archived origin on the next successful native response. Existing
  request ordering, source-generation and timeout guards remain.
- Added `Check-Market-Source.bat`, read-only `scripts/source-doctor.py`, and
  `docs/SOURCE_TROUBLESHOOTING.md`. The checker reports only selected non-secret
  fields from four local GETs. Exit 0 = verified at check; 2 = waiting/degraded;
  1 = action required. It cannot alter MT5, account/rule settings or orders.

## Verification

- Backend full suite: **529 passed**, one existing Starlette/AnyIO deprecation
  warning; final run 236.81 seconds.
- Frontend full unit suite: **102 passed**, 17 files. TypeScript and Vite
  production build passed. Served main asset: index-DzRlPfX7.js, 312.43 kB.
- Affected Playwright selection: **12 passed** across desktop/tablet/mobile
  Chromium. Includes first-live-packet archive recovery, stale-price/level
  withdrawal and chart-fit stability. This is not a rerun of all browser cases.
- Ruff, pip dependency check and whitespace checks passed. Read-only SQLite
  quick_check was `ok`.
- Actual running API after one verified workspace-backend restart: M1/M5/M15/
  H1/H4/D1 each returned 300 archived completed bars; M30 returned 298 complete
  derived buckets. Native MT5 remained open, on the same account. The standard
  no-browser launcher loaded the service; no power or rule setting was changed.
- Actual quote still had bid/ask null and clock calibration pending; live-watch
  lifecycle UNAVAILABLE with no reference levels. This verifies the display
  fallback cannot itself enable a signal.
- Actual checker returned **2** with the waiting-for-advancing-ticks explanation,
  not a false source-ready message. Its isolated HTTP test verifies the four
  read paths and that an account-login sentinel is not printed.
- Actual UI checked at 375/768/1024/1440px: canvas visible, no horizontal page
  overflow. Expanded mobile help and Check source worked. Final fresh browser
  session console: zero errors/warnings. Desktop/mobile screenshots visually
  inspected under `output/playwright/source-recovery-*.png`.

## Limits and next use

The market is closed during the final check. A real market reopening cannot be
claimed tested now; automatic first-live recovery passed controlled browser
tests, and existing advancing-tick calibration tests remain green. No cached
quote, forced clock offset, fabricated price or relaxed signal gate was added.
Archived chart availability is not fresh broker availability or profitability.

An installation with no valid same-broker archive still needs real history and
advancing ticks. Broker outages, DST/clock changes, computer sleep and long-term
uptime cannot be eliminated by this patch. The unrelated authorization, costly
research-read and failed-job findings in the full-flow audit are not claimed
resolved here. No Git commit/push was performed.

The application and checker run without a Codex subscription. Follow
[the troubleshooting guide](SOURCE_TROUBLESHOOTING.md) if a future feed problem
occurs; preserve reason codes and never delete the evidence database to repair
a source connection.
