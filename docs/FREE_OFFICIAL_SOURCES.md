# Free official reference context

## Connected scope

The user's selected phase is free official sources first. No paid subscriptions,
provider keys, accounts or broker orders were added. Existing broker, calendar
and official-schedule integrations retain their existing source labels. In
particular, the existing Forex Factory calendar is not an official issuer feed.

| Reader | Official contract | Scope and units | Publication cadence |
| --- | --- | --- | --- |
| BLS public API v1 | [BLS API sample](https://www.bls.gov/developers/api_python.htm), [limits](https://www.bls.gov/developers/api_faqs.htm) | CUUR0000SA0, non-seasonally-adjusted CPI index, 1982–84=100 | Published monthly observations; not a surprise/consensus feed |
| Treasury XML | [Treasury feed contract](https://home.treasury.gov/treasury-daily-interest-rate-xml-feed) | `daily_treasury_real_yield_curve`, `TC_5YEAR` and `TC_10YEAR`, percent per annum | Daily business-day reference curve; not broker US10Y or an intraday yield |
| Federal Reserve H.10 | [Nominal broad-dollar daily index](https://www.federalreserve.gov/releases/h10/summary/jrxwtfb_nb.htm), [technical definitions](https://www.federalreserve.gov/releases/h10/h10_technical_qa.htm) | `JRXWTFB_N`, January 2006=100; broad trade-weighted USD, not ICE DXY | Daily observations published weekly; lagged and revisable, not live FX |
| CFTC public SODA v2 endpoint | [Official dataset](https://publicreporting.cftc.gov/Commitments-of-Traders/Disaggregated-Futures-Only/72hh-3qpy), [release explanation](https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm) | Exact market `088691`, GOLD - COMMODITY EXCHANGE INC., disaggregated futures-only open interest and managed-money long/short/net contracts | Weekly lagged positions; generally Tuesday positions published Friday, with holiday exceptions |
| Cleveland Fed inflation nowcast | [Current-period tables](https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting), [terms](https://www.clevelandfed.org/privacy) | Current-month CPI/PCE monthly and annual rates plus current-quarter PCE annualized rate; model estimates, not consensus or actuals | Issuer says updates each business day around 10 a.m. Eastern; local cache TTL is 18 hours |

CFTC managed-money net is the arithmetic difference of reported longs and shorts,
not a new forecast, live order flow, CVD, executed volume or global spot position.
No direction, entry, target, probability or additional vote is inferred from it.

## Runtime and persistence

- `main.py` wires `OfficialContextAdapter` into the existing optional macro worker.
  It wraps the existing BLS reader plus independent official reference readers,
  including Treasury, CFTC and the Fed broad-dollar reader.
- Research snapshots read local cached values only. No provider request is made
  while a coordinator snapshot/replay is being evaluated. A network failure in
  one optional reader does not prevent the remaining readers from refreshing.
- Each reference reader uses its documented bounded refresh interval, an
  eight-second transport timeout, a one-megabyte response cap, a per-instance
  refresh lock and persistent cooldown. Intervals vary by publication cadence
  (including an 18-hour Cleveland nowcast cache). There is no inline retry or
  browser-driven force-fetch. HTTP 429/503 `Retry-After` can extend cooldown.
  Restarting does not reset it.
- Treasury requests only the current year, below the documented 300-row page
  boundary for daily business-day data. An empty early-January feed remains
  unavailable instead of manufacturing a previous-year observation.
- CFTC requests at most 52 gold report weeks with explicit field projection and
  date ordering. SODA v2 public GET was live-verified without an app token.
  [Socrata warns that tokenless requests share IP throttling](https://dev.socrata.com/docs/app-tokens.html).
  SODA3 requires an application token/authentication; this implementation does not
  claim tokenless SODA3 support or work around access restrictions.
- Successful, validated values persist in `intelligence_macro_vintages` with
  first-observed timestamps. Changes append new value vintages. No migration or
  rewrite of existing audit/history rows is required for these readers.
- Dates identify the economic observation/report period, not when it became
  known. Actual release timestamps remain `null` where not supplied. Retrieval
  and first-observed timestamps never become historical release timestamps.
- Published reference data is captured under `published_macro.reference_sources`
  in the immutable decision inputs. Replays use that frozen envelope, not today's
  providers/cache. Older records without the field remain unchanged/replayable.

## Status and display

`READY` means the cached reference passed the reader's checks; it never means a
live executable quote. A six-hour-old cache or failed refresh with retained data
is `DELAYED`; absent usable data is `UNAVAILABLE`. A fresh download of an old report
also becomes `DELAYED`: the conservative observation-age thresholds are seven
calendar days for Treasury and ten for CFTC/Fed broad USD. These are labelled reference
freshness windows, not authoritative holiday-adjusted publication calendars.

Invalid market identity, nonfinite/invalid counts, future dates, duplicate
series-period rows, oversized/malformed payloads and XML entity declarations are
rejected. Missing Treasury values are not filled with zero. Previous good values
survive a failed refresh but cannot retain a ready status.

Validation → Research intelligence lab → Source contracts and limitations shows
the latest **recorded** value per series, units, period, download time, age/status
and issuer link. Newly refreshed context appears there after a new completed-M5
background review is recorded; refreshing the lab neither rewrites old evidence
nor forces a provider download. The current `/api/research` envelope can show a
newer cache than the lab's last immutable review, with its own timestamps.

## Research boundary and remaining sources

### Matched USD / real-yield backdrop (22 November 2026)

Validation's research intelligence lab includes a collapsed **USD / real-yield
backdrop** of the current cached Fed broad USD and Treasury ten-year real yield.
It requires exact series/units, fresh ready caches and two common observation
dates (no forward filling). It shows USD percent change and real-yield basis-point
change, not gold direction or a new signal vote. Common dates older than ten days
or more than seven days apart are unavailable/delayed. It exposes issuer links,
source states and the matched-date age, including when one source has a newer
unmatched value. `signal_authority=false`; `live_probability=null`.

The Fed reader retains 60 valid observations; `ND` is missing, never zero. The
public HTML endpoint requires `Accept: text/html`. Parser contract
`fed-h10-broad-html-v2` can recover an obsolete invalid cache after the transport
fix, but cannot reset a provider's 429/503 retry cooldown. No retired DDP API or
undocumented live DXY substitute is used. Publication dates are stored as dates;
unknown original release timestamps remain null. Current reference data is not
backdated into a historical decision.

At the live check, the latest common date was nine days old despite a newer
Treasury observation. Both channels rose over the matched dates; this is lagged
descriptive context, not evidence of an earlier intraday prediction or a
confirmed entry. Detailed failure-path tests and limits:
`ANALYSIS_RELIABILITY_UPGRADE_2026-11-22.md`.

These feeds are shadow context only. Current strategy votes, risk gates and
publication requirements are unchanged. The bots share frozen evidence; they are
not independently trained agents. Connecting feeds does not establish predictive
power, causal relationships, profitable signals or calibrated confidence.

Keyed FRED/ALFRED is now an optional reference adapter (see below). Licensed CME
GC trades/depth, low-latency actual/consensus releases and exact broker DXY/US10Y
symbols remain separate integrations. Treasury daily
real yields and COT positioning do not make those gaps disappear.

CFTC government information is public domain with acknowledgement requested;
private contributions can have separate rights ([CFTC web policy](https://www.cftc.gov/WebPolicy/index.htm)).
Keep issuer attribution and consult provider terms before external redistribution.
The Socrata documentation-site licence is not treated as a licence for CFTC data.

## Verification

### Philadelphia Fed manufacturing reference (added 2026-11-19)

[Official MBOS downloads](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/manufacturing-business-outlook-survey)
link the CSV `bos_dif.csv`: DATE and seasonally adjusted diffusion-index columns
GAC (current general activity), NOC (new orders) and PPC (prices paid). The adapter
retains 24 monthly periods, validates unique/non-future periods and finite values
within [-100,100], and checks at most once per 15 minutes on the optional worker.
Requests use an eight-second timeout/one-megabyte response cap, persistent cooldown
and HTTP backoff. Failure cannot stop other optional sources or core review.

[Official revision methodology](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-methodology)
explains annual seasonal-adjustment revisions. The app stores distinct locally
observed values and first-observed times; it does not claim a complete original
revision sequence or original release timestamp. No official consensus is supplied.
The news view matches the exact event family/month, never replaces public-calendar
facts silently, and keeps observed broker reaction separate from causal claims.
This is published reference data, not an instantaneous release wire or signal vote.

Focused coverage is in `test_official_context.py`, the source-registry API test,
the frozen-context replay/vote-invariance test and optional-worker isolation tests.
Live checks and final suite counts are recorded in
`docs/INTELLIGENCE_IMPLEMENTATION_2026-11-16.md`; successful transport is not a
profitability test.

### DOL, BEA and optional FRED/ALFRED (added 2026-11-20)

- [DOL weekly claims PDF](https://www.dol.gov/ui/data.pdf): at most one refresh
  per 15 minutes on the optional worker. Bounded PDF parsing validates the issuer,
  release date, seasonally adjusted initial/continuing counts, week periods and
  reported revisions. Release time is 08:30 America/New_York with DST handling;
  retrieval/first-observed time remains separate. News matching requires the exact
  release time and compatible COUNT/K units. The PDF supplies no market consensus.
- [BEA developer resources](https://www.bea.gov/resources/for-developers) and
  [issuer RSS](https://apps.bea.gov/rss/rss.xml): at most one refresh per 30 minutes.
  Official dated release notices/links only. A stored value of one is a notice
  marker with `RELEASE_NOTICE_NOT_ECONOMIC_ACTUAL` units, never a GDP/PCE actual.
  The UI labels it a notice and caps displayed observations without losing the
  total count. Structured GDP is a separate optional keyed reader below.
- [FRED/ALFRED observation contract](https://fred.stlouisfed.org/docs/api/fred/series_observations.html),
  [real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)
  and [API key requirements](https://fred.stlouisfed.org/docs/api/api_key.html):
  optional server-only `PYON_FRED_API_KEY`, DFII10 daily 10-year real-yield reference,
  one refresh per six hours, at most 90 observations. Requests fix the date-vintage
  interval to the requested as-of date. A date vintage is not an exact intraday
  knowledge timestamp. Keys are excluded from public/cache URLs and error text.
  Without a key, status is `NOT_CONFIGURED` and no request is attempted.
- [Census economic indicators API](https://www.census.gov/data/developers/data-sets/economic-indicators.html)
  requires a key. The connected reader instead uses the separately published
  [public bulk RESCONST file](https://www.census.gov/econ_datasets/), which was
  live-read without a key. Its internal dictionary establishes APERMITS and
  ASTARTS, TOTAL, US, seasonally adjusted annual rates, thousands of housing units.
  At most one bounded ZIP download per six hours; at most five members, one named
  CSV at most 5 MB inflated, no filesystem extraction. Only the last two years of
  valid numeric observations are retained. Current/reference values and
  first-observed vintages are not backdated to release time.
- [BEA official API](https://apps.bea.gov/API/docs/index.htm), with
  `PYON_BEA_API_KEY`: NIPA T10101, series A191RL/line 1, quarterly real GDP,
  percent change at annual rate, unit multiplier zero. Two years only, at most
  one refresh per six hours. No key means no request. Source identity, units,
  completed quarters, numeric bounds and response size are checked. This is a
  current revisable file, not an original-release or consensus wire.

Limited Census/BEA news cross-checks recognize exact event families and expected
prior-month/prior-quarter periods. A delayed period does not get substituted.
The value's first-observed time must follow the scheduled event; original release
time remains null. Current-file cross-checks must not be interpreted as an
original-vintage surprise or validated pre-release prediction.

Calendar retrieval completion now appends genuinely observed pre-release forecast
vintages separately, even without a completed market review. Later changes are
distinct observations; no forecast first seen after release can become a stored
pre-release prediction. The calendar remains a public, non-issuer source.

These readers reuse bounded transport, isolated failures, persistent backoff,
cache/vintage lineage and frozen decision capture. They neither refresh from a
replay nor become independent votes. DOL and BEA were read live during this change;
FRED and keyed BEA GDP were tested with fixtures only because no keys were
configured. Census bulk was live-read. Preserve issuer
attribution and check the issuer/API terms before redistribution; a freely
reachable endpoint does not establish blanket redistribution rights.

## Fed communications metadata — 2026-11-22

The [official feed directory](https://www.federalreserve.gov/feeds/feeds.htm)
identifies the connected
[monetary-policy RSS](https://www.federalreserve.gov/feeds/press_monetary.xml) and
[speech RSS](https://www.federalreserve.gov/feeds/speeches.xml). No key is needed.
These are official document notices, not numeric actuals, consensus, live market
prices, full-article analysis, directional votes or calibrated probabilities.

- Separate strict `OfficialDocument` / `DocumentSourceSnapshot` contracts reject
  numeric actual fields. Publication, first-observed version and retrieval times
  remain distinct. A newly retrieved old notice is not a newly published decision.
- Fetches run on one bounded document worker, separately from bulk references.
  Each feed has an eight-second timeout, one-MB response limit, 50-item limit,
  15-minute cache and persistent 429/503 cooldown (including parser recovery).
  Due fetches start on the next active monitoring cycle, not at an exact wall-clock
  deadline. Pausing monitoring pauses refresh scheduling; stale metadata stays labelled.
  UI polling reads cache only. Feed redirects are rejected, not followed.
- Accept only the fixed HTTPS feed URLs and canonical Fed press-release/speech
  item links; reject DTD/entities, malformed XML, future/naive publication times,
  conflicting duplicate identities and foreign/private URLs. Linked articles
  are **not fetched**. RSS summaries render as escaped plain text.
- Additive SQLite migration 15 stores append-only `(source, document_id,
  version_hash)` records independently of numeric macro vintages. Metadata
  corrections do not overwrite earlier versions or frozen research evidence.
  The version covers normalized full RSS summary metadata; only a bounded
  600-character excerpt is retained, not an entire linked article.
- `published_macro.document_sources` captures advisory source snapshots for
  decision lineage; `/api/news/intelligence.official_documents` returns current
  cache health independently of calendar status. No existing signal gate uses
  these documents as confirmation. News intelligence exposes both sources in an
  expandable panel with dates, status, excerpts and issuer links.

Both sources were fetched successfully (15 notices each). Offline and browser
fault tests cover retained delayed data, unavailable sources, restart/backoff,
revision idempotency and recovery. Full linked-document comparison, a deduplicated
attention lane and broader contract/provider batches are still pending; see
`FREE_API_FED_IMPLEMENTATION_2026-11-22.md` for evidence and limits.

## Cleveland Fed inflation nowcast pilot - 2026-11-27

The optional adapter reads only the issuer's current-month/current-quarter HTML
tables and validates their captions, headers, period labels and units. It keeps
monthly nonannualized rates, year-over-year rates and quarterly annualized rates
as distinct measures. A blank value is skipped only where the issuer explains
that the corresponding actual has already been released. The page's displayed
update label is not treated as a timestamp; each value's local first-observed
time begins when this integration first retrieves it. Earlier vintages are not
reconstructed.

This provider model estimate is shown in source coverage and captured as research
evidence; no analyst currently calculates a view from it. It is
not market consensus, a published actual, a gold-direction forecast, a signal
vote or evidence of predictive skill. The Cleveland Fed says its page updates
each business day around 10 a.m. Eastern and describes the results as uncertain.
Use is subject to the issuer's [terms](https://www.clevelandfed.org/privacy);
the source snapshot carries issuer attribution and terms link. The live contract
check found 12 current observations across October/November 2026 and returned
READY; that verifies retrieval/parsing, not forecast accuracy.

Successful snapshots have an 18-hour cache. Ordinary failures retry after five
minutes; rate-limited and 503 responses retain their protected cooldown. When
the target month or quarter rolls over in New York, retained previous-period
values are marked DELAYED even before the next scheduled refresh.

Philadelphia Fed SPF remains unconnected. Its quarterly survey is not monthly
release consensus, and its downstream use contract has not been established.
