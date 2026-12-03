# News confirmation upgrade — 2026-11-20 PHT

## Findings

The old news panel supplied conditional scenarios and first-window M5 observations,
not verified predictions or calibrated confidence. Consumer Sentiment was
unclassified. A full dialog could retain directional-looking analysis after a
failed/stale refresh, and a premature calendar actual could be displayed as a
released fact. Upcoming-only event rows also dropped releases just when their
results became useful.

The live [weekly calendar export](https://nfs.faireconomy.media/ff_calendar_thisweek.json)
was checked on November 20: 125 records, zero `actual` fields; its fields were
title, country, date, impact, forecast and previous. The adapter accepts actuals
if supplied, but this export is not an actual-release wire. Faster UI polling
cannot fill that source gap.

## Implemented scope

- `news-scenarios-v2` reads completed M1 and M5 through the existing read-only MT5
  boundary. Before/after broker identity, symbol and source-generation checks
  reject a changed/unverified source. M1/M5 read failures are isolated.
- The earliest observation uses the first fully post-event completed M1 bar;
  the early window grows to three M1 bars. An aligned release can first be
  observed after one minute, plus polling/provider latency. Non-aligned releases
  wait for a fully post-event bar; forming candles never qualify.
- M5 follow-through uses the first three fully post-event bars. Invalid prices,
  nonfinite results, missing elapsed bars, duplicate timestamps and misaligned
  timestamps are rejected. The preceding 12 contiguous valid bars supply each
  timeframe's mean high-low range, not an ATR or standard deviation.
- Displayed metrics include signed percentage move from the pre-release close,
  absolute net move / pre-release mean range, largest range ratio and successive
  directional closes. M1 and M5 are one broker's observations, not independent
  votes. Window-end times remain visible; these are not ongoing price forecasts.
- Persistence requires all three successive M5 close changes in the net direction
  and a net move at least one pre-release mean range. This is an explicit,
  uncalibrated descriptive rule, not evidence of future continuation.
- Compatible numeric actual/forecast comparisons retain count scaling and
  percentage-point units. Bare numeric units remain `SOURCE_UNITS`; their economic
  unit is not guessed. A delta is not a standardized surprise or win probability.
- Existing official Philadelphia Fed MBOS current-file facts can cross-check a
  same-month calendar actual. Disagreement is retained as a possible revision or
  source conflict, not silently overwritten. First-known/download times must be
  after the event and not in the future.
- When the calendar has no actual, an eligible MBOS actual can be compared with
  the currently displayed public forecast. Both source identities are explicit;
  the raw calendar record stays unchanged. This single actual source is never
  counted as agreement between two actual sources. Original release vintage and
  original consensus remain unverified.
- Evidence stages separate before-release, waiting, early M1, M5 observed,
  persistent and mixed/conflicting observations. A matching official/public value,
  persistent price response and consistent conditional channel without scheduled
  overlaps are needed for `CORROBORATED`. It describes corroborated observations,
  **not a validated prediction**. Reversal/source/scenario conflicts are explicit.
- Separate checks expose missing USD/real-yield transmission and unvalidated
  news-specific predictive skill. Daily Treasury and weekly CFTC references do
  not become minute-level confirmations. Optional gaps cannot bypass signal gates.
- Consumer Sentiment now has growth scenarios; inflation expectations stay mixed.
  Federal Reserve and UoM issuer links are manual-verification links, not ingested
  release confirmations. No speech stance is inferred from its title.
- The compact panel replaces scenarios with the observed result after release;
  the full dialog exposes calculations, source checks, next possible bar time and
  limitations. Recent six-hour / next-24-hour events remain selectable. Selection
  stays on a release as the upcoming calendar advances. Failed/stale/wrong-broker
  snapshots withhold calculations in both panel and dialog.

## Source research and limits

The [Chicago Fed study](https://www.chicagofed.org/publications/chicago-fed-letter/2021/464)
examines multiple gold drivers; its coefficients are not transplanted into a
minute-level forecast. The [New York Fed discussion](https://libertystreeteconomics.newyorkfed.org/2013/10/whats-news/)
is background research, not a current news feed or validation of these rules.
The [Philadelphia Fed methodology](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-methodology)
explicitly describes historical seasonal revisions, so a current CSV cannot be
represented as an original release vintage.

The [Michigan release summary](https://www.sca.isr.umich.edu/) was inspected, but
no scraper or data ingestion was added. Its [usage agreement](https://data.sca.isr.umich.edu/agreement.php)
distinguishes internal/noncommercial use from commercial predictors and dashboard
redistribution requiring licensing contact. Its [FAQ](https://data.sca.isr.umich.edu/faq.php)
also distinguishes the current summary from the delayed historical data site.
The [Federal Reserve speech index](https://www.federalreserve.gov/newsevents/speeches-testimony.htm)
is linked for manual content verification; no automatic hawkish/dovish classifier
or licensed wire was invented.

Remaining: broad official actual/consensus coverage, synchronized live USD/real
yield evidence, unscheduled headlines and chronological event-specific calibration.
No claim of better trading accuracy, profits, exhaustive possibilities or knowing
an unpublished release early is supported. News research still has no signal
authority and adds no broker orders, account controls or strategy votes.

## Verification

- Full backend suite: 469 passed; existing Starlette/AnyIO deprecation warning.
- Full frontend suite: 86 passed. Typecheck and production build passed.
  Vite warns that the main JS chunk is 502.13 kB (154.81 kB gzip), above its
  default 500 kB advisory. No warning threshold was raised; bundle splitting
  remains a separate performance follow-up.
- Final targeted Playwright run: 18 passed across desktop, tablet and mobile
  Chromium. Covered readable/fit layout, many events, early observations, explicit
  conflicts, wrong-broker rejection, calendar failure and selection retained after
  the upcoming calendar advances. The selection regression was reproduced red
  before its fix; it is included in the final green run.
- Backend Ruff and Git whitespace checks passed. No broker or publication-gate
  behavior was relaxed. UI/browser tests use controlled API fixtures; no generated
  test signals were inserted into the live database.
- Live service was restarted after verifying its exact local process identity;
  `/api/news/intelligence` returned v2 / XAUUSD / MetaQuotes-Demo / LIVE around
  11:39 PHT. A recent Paulson event had real completed observations: three M1 bars
  through 07:33 PHT, -0.1244%; three M5 bars through 07:45 PHT, -0.4799%. These
  are observed broker price changes, not speech causation, predicted fills or profit.
- Final actual-browser checks at 375/768/1024/1440px had no horizontal overflow
  or outer calendar-card overflow, with the real Paulson result selected. The
  clean final browser session reported zero console errors/warnings. Evidence:
  `output/playwright/news-confirmation-final-*.png`; the targeted browser results
  are `output/news-confirmation-complete-browser-2026-11-20.json`.
  Initial heavy testing/restart produced a temporary request timeout; the subsequent
  live health read reported connected MT5 and LIVE market data. This is not an
  uptime guarantee or a verified real-time release-delivery test. Quotes also
  intermittently became STALE during the final visual checks; the main dashboard
  correctly withheld current prices/entry confirmation while retaining explicitly
  recorded candles and historical news-window observations.

No historical decisions were rewritten, test signals inserted, credentials changed,
orders placed, commits made or GitHub publication performed.
