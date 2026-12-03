# News intelligence — 2026-11-18 PHT

## Delivered scope

The calendar now shows a **direct inline analysis preview**, alongside four
compact event rows on desktop. Selecting an event updates the conditional gold
scenarios in place. The original 124px desktop support-row allocation is retained;
the chart is not shortened. Tablet/mobile stack the preview below the calendar.
Stale, failed or unverified inputs suppress active-looking preview calls; a missing
selected event is not replaced by an unrelated analysis.

The **News intelligence** button still opens the keyboard-accessible full dialog
for mechanisms, facts, observations and gaps. Desktop uses an event rail; small
screens use an event selector. Both surfaces share one abortable, single-flight
five-second AJAX poll while the market desk is active. Opening/closing the dialog
does not create/stop a second poll. Leaving the desk aborts the request and stops
the panel's polling. Existing background research remains independent.

`GET /api/news/intelligence` is read-only and uses the same cached Forex Factory
calendar as the macro watcher. Its opt-in window retains recent six hours and
next 24 hours. The ordinary calendar filtering and event-risk gates are unchanged.
The new service does not call the research coordinator or create extra votes,
signals, training results, positions or journal records. No database migration.

## Interpretation rules

- Housing, growth and labor: stronger/weaker-than-consensus branches describe a
  conditional rate/USD channel, not a guaranteed gold response. Unemployment and
  claims reverse the higher-value interpretation relative to activity reports.
- Inflation: explicitly mixed; inflation-demand and expected-real-rate channels
  may offset each other. Headline/core and revisions remain unverified.
- Fed: hawkish/dovish/unchanged scenarios only. No speech-content sentiment is
  inferred from the event title or a numerical comparison.
- Oil inventories: indirect, two-way gold context; never an automatic gold call.
- Unknown events: no fabricated rule; classification and direction unresolved.
- Releases within 15 minutes of one another are flagged; they are not independent
  confirmations. Prior values are not used as a substitute for consensus.
- Public actual/forecast values are compared only after the scheduled release,
  with a current calendar snapshot and strictly compatible numeric units.
  K/M/B scale normalization uses Decimal; malformed/mixed-unit values abstain.
- Calendar status other than LIVE, missing retrieval time, age above 15 minutes,
  or a retrieval timestamp over 60 seconds in the future disables release
  interpretation. Displayed raw values still retain their public-calendar label.

`direction=UNCONFIRMED` and `signal_authority=false` are deliberate. Qualitative
volatility watches are not probabilities or validated confidence scores.

## Observed-reaction calculation

Only the selected XAUUSD broker symbol and MT5-completed M5 candles qualify.
The baseline is the last completed close at/before the release, less than one
M5 interval away. Ignore a candle straddling the scheduled time. Use up to the
first three fully post-release bars, completed by calculation time, with no
missing/duplicate timestamps or invalid OHLC/source evidence. Broker source
errors and non-XAUUSD symbols produce unavailable reaction evidence.

`change_percent = 100 × (last_post_close / baseline_close - 1)`.

The range comparison is the largest individual post-release M5 high-low range
divided by the average range of 12 contiguous valid pre-release M5 bars. At least
2× is labelled elevated. This threshold is descriptive, not calibrated against
future returns. Invalid or missing pre-history disables this range comparison
without inventing a value. A measured move is association, not causal proof.

## Sources and limits

References checked November 18, 2026. They support background mechanisms, **not**
current official release verification or news-specific predictive performance:

- [Chicago Fed: What Drives Gold Prices?](https://www.chicagofed.org/publications/chicago-fed-letter/2021/464)
  studies real rates, inflation expectations and macroeconomic pessimism.
- [New York Fed: What's News?](https://libertystreeteconomics.newyorkfed.org/2013/10/whats-news/)
  discusses announcement surprises and changing market sensitivity.
- [Census: Residential construction methodology](https://www.census.gov/construction/nrc/methodology.html)
  identifies the distinct housing construction surveys.
- [EIA: Inventories and oil prices](https://www.eia.gov/finance/markets/crudeoil/balance.php)
  explains oil inventories in their supply/demand context, not a gold-direction rule.
- [Federal Reserve: Monetary policy goals and transmission](https://www.federalreserve.gov/monetarypolicy/monetary-policy-what-are-its-goals-how-does-it-work.htm).

Scenario mapping is our qualitative inference from these channels, not an
algorithm endorsed or empirically validated by those publishers. No new external
feed, provider credentials, paid API, model weights or LLM dependency was added.
Official schedules, published BLS/Treasury/CFTC observations and the public
calendar are not conflated. This panel does not confirm live USD/real-yield
reactions; it explicitly lists that evidence as missing.

The five-second screen refresh does not accelerate the calendar's configured
10-minute cache. This is not a low-latency release feed. Actuals can be absent
or late. Unscheduled/geopolitical news, exhaustive possibilities, independently
verified release/revision surprises and calibrated directional probabilities are
not provided. No news-driven entry/stop/target strategy or profit claim.

## Verification

Inline layout follow-up: 49 frontend unit tests passed, including default inline
visibility, conditional scenarios/overlap, and unavailable/stale/error handling.
The first taller-row attempt failed the existing 1280×720 minimum-chart-height
test; restored 124px row and compact event layout passed all six desk regressions.
Tablet overflow found during live CLI inspection was addressed by stacking the
calendar and preview at tablet widths. Final CLI passed at 1920, 1440, 1366,
1280, 1024, 768 and 375px: zero card/list scrolling for the four-event live
calendar, no horizontal page overflow, and desktop chart-height protection.
Selected-event retention, shared dialog/preview polling, continued monitoring
after closing the dialog, stopping off-desk, simulated HTTP 503 recovery and
missing-event non-substitution passed with no unhandled page exceptions.
Production build rebuilt for this patch. Screenshots:
`output/playwright/news-inline-{1920,1440,1366,1280,1024,768,375}.png`.

- Backend complete suite: **271 passed**, one existing AnyIO deprecation warning;
  focused calendar/news tests: **35 passed**. Cases include stale/future/missing
  timestamps, release timing, compatible/incompatible units, overlap, unknown
  rules, source failures, partial/forming/future/duplicate/gapped/malformed bars,
  and measured up movement without changing signal authority.
- Frontend: **44 unit tests passed**, production build passed; SSR covers
  conditional/empty/observed states.
- Existing Playwright desk regressions: **6 passed** across Chromium desktop,
  tablet and mobile. New CLI flow verified 1440×1000, 1024×768, 768×1024 and
  375×812; no horizontal dialog overflow or collapsed content.
- Original dialog CLI flow: selection retained through polling, no document reload, simulated
  503 recovery, wrong-symbol rejection, Escape/focus restoration; no unhandled
  page exceptions. The inline follow-up deliberately keeps polling after dialog
  close and stops when leaving the market desk. Expected HTTP 503 console entries
  belong to the controlled failure test, not a live-source outage.
- Live local endpoint: HTTP 200, XAUUSD, ten scheduled events, same calendar
  source and retrieval timestamp as `/api/events`, `signal_authority=false`.
  All ten events were upcoming at inspection; actual release/reaction states
  were unavailable, not manufactured. Real post-release predictive accuracy
  remains unverified. Production assets rebuilt and local service restarted.

Ignored diagnostic artifacts: `output/playwright/check-news.cjs`,
`output/playwright/news-{1440,1024,768,375}.png`.

Local patches only; no commit, GitHub push, deployment or broker orders.
