import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { CalendarNews, NewsAnalysisPreview, NewsIntelligenceContent } from "../src/components/CalendarNews";
import type { NewsEventIntelligence, NewsIntelligence } from "../src/types/news";
import { NewsConfirmationDetails } from "../src/components/NewsConfirmation";

it("labels a Census release by its real provider and percent units, not MBOS", () => {
  const selected: NewsEventIntelligence = { ...data.events[0], title: "Retail Sales m/m", phase: "OFFICIAL_REFERENCE",
    official_release: { source: "CENSUS_ADVANCE_RETAIL", source_url: "https://www.census.gov/econ_datasets/",
      methodology_url: "https://www.census.gov/econ_datasets/", state: "PUBLISHED_REFERENCE", period: "2026-10-01",
      actual: 0.4, consensus: null, previous_period_value: null, units: "PERCENT_MOM_SA", known_at_utc: null,
      retrieved_at_utc: null, release_time_utc: null, distinct_values_observed: 1, earlier_observed_values: [], reason_codes: [] } };
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data, selected }));
  expect(markup).toContain("Census advance retail");
  expect(markup).toContain("0.4%");
  expect(markup).not.toContain("MBOS");
  expect(markup).not.toContain("Official Philadelphia Fed reference");
  expect(markup).not.toContain("once per 15 minutes");
});

const data: NewsIntelligence = {
  source: "CALENDAR_SCENARIO_RESEARCH", source_timestamp_utc: "2026-11-18T14:00:00Z",
  observed_at_utc: "2026-11-18T14:00:00Z", data_status: "LIVE", reason_codes: [],
  calendar_source: "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", source_url: "https://www.forexfactory.com/calendar",
  symbol: "XAUUSD", signal_authority: false, rule_version: "news-scenarios-v1",
  summary: "Conditional gold scenarios; direction remains unconfirmed.", limitations: ["Scheduled events only"],
  events: [{ title: "Building Permits", currency: "USD", impact: "Low", event_time_utc: "2026-11-18T14:30:00Z",
    event_time_manila: "2026-11-18T22:30:00+08:00", forecast: "1.5M", previous: "1.4M", actual: null,
    source: "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", source_url: "https://www.forexfactory.com/calendar",
    family: "HOUSING", phase: "UPCOMING", direction: "UNCONFIRMED", reported_surprise: "UNAVAILABLE", volatility_watch: "POSSIBLE",
    scenarios: [{ condition: "Above consensus", gold_bias: "DOWN", mechanism: "If real rates rise, gold may face pressure.", confirmation: "Check released details and market reaction." }],
    reaction: { state: "UNAVAILABLE", source: "MT5_COMPLETED_M5", data_status: "NOT_CONFIGURED", direction: null,
      change_percent: null, baseline_price: null, baseline_time_utc: null, through_utc: null, completed_bars: 0,
      max_bar_range_ratio: null, volatility: "UNAVAILABLE", reason_codes: [] },
    overlapping_events: ["Housing Starts"], missing_evidence: ["Official release not verified"], references: [
      { title: "Chicago Fed methodology", url: "https://www.chicagofed.org/publications/chicago-fed-letter/2021/464", role: "METHODOLOGY_REFERENCE", verified_on: "2026-11-18" },
    ], reason_codes: [],
  }],
};

it("separates conditional scenarios from unavailable actuals and observed reaction", () => {
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data, selected: data.events[0] }));
  expect(markup).toContain("If / then scenarios");
  expect(markup).toContain("DOWN if confirmed");
  expect(markup).toContain("Not reported");
  expect(markup).toContain("Reaction unavailable");
  expect(markup).toContain("Housing Starts");
  expect(markup).toContain("Official release not verified");
  expect(markup).not.toContain("BUY");
  expect(markup).not.toContain("confidence score");
});

it("reports an empty calendar as a coverage gap, not a quiet-market prediction", () => {
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data: { ...data, events: [] }, selected: undefined }));
  expect(markup).toContain("not a no-news guarantee");
});

it("labels a measured completed-candle move separately from the release surprise and prediction", () => {
  const selected = { ...data.events[0], phase: "REPORTED" as const, actual: "1.6M", reported_surprise: "ABOVE" as const,
    reaction: { ...data.events[0].reaction, state: "OBSERVED" as const, data_status: "LIVE" as const,
      direction: "UP" as const, change_percent: 0.25, baseline_price: 4000, completed_bars: 3,
      baseline_time_utc: "2026-11-18T14:30:00Z", through_utc: "2026-11-18T14:45:00Z",
      max_bar_range_ratio: 2.5, volatility: "ELEVATED" as const } };
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data, selected }));
  expect(markup).toContain("0.250");
  expect(markup).toContain("completed M5 bars");
  expect(markup).toContain("Not a forecast or causal proof");
  expect(markup).toContain("Unconfirmed");
  expect(markup).toContain("2.50");
  expect(markup).not.toContain("Reaction unavailable");
});

it("makes news analysis visible directly in the calendar without opening a dialog", () => {
  const markup = renderToStaticMarkup(createElement(CalendarNews, { calendar: null, active: true, symbol: "XAUUSD", brokerServer: "Demo" }));
  expect(markup).toContain('aria-label="Inline news analysis"');
  expect(markup).toContain("Loading news analysis");
});

it("shows conditional scenarios and overlap context in the compact analysis", () => {
  const markup = renderToStaticMarkup(createElement(NewsAnalysisPreview, {
    data, selected: data.events[0], error: null, outdated: false,
  }));
  expect(markup).toContain("Building Permits");
  expect(markup).toContain("Above consensus");
  expect(markup).toContain("Gold down if confirmed");
  expect(markup).toContain("Housing Starts");
  expect(markup).toContain("Direction unconfirmed");
});

it.each(["failure", "stale", "unverified"])("does not show active scenario calls on %s evidence", (state) => {
  const markup = renderToStaticMarkup(createElement(NewsAnalysisPreview, {
    data, selected: state === "unverified" ? { ...data.events[0], phase: "UNVERIFIED" } : data.events[0],
    error: state === "failure" ? "SOURCE_UNAVAILABLE" : null, outdated: state === "stale",
  }));
  expect(markup).toContain("Analysis unverified");
  expect(markup).not.toContain("Gold down if confirmed");
});

function earlyEvent(): NewsEventIntelligence {
  return { ...data.events[0], phase: "AWAITING_ACTUAL",
    early_reaction: { ...data.events[0].reaction, source: "MT5_COMPLETED_M1", state: "OBSERVED", direction: "DOWN", change_percent: -0.12,
      through_utc: "2026-11-18T14:33:00Z", completed_bars: 3, move_in_pre_ranges: 1.2, directional_closes: 3 },
    surprise_calculation: { actual: null, forecast: null, delta: null, units: null },
    confirmation: { stage: "EARLY_REACTION", evidence_level: "PARTIAL", price_direction: "DOWN", source_agreement: "UNAVAILABLE",
      scenario_alignment: "UNAVAILABLE", next_check_at_utc: "2026-11-18T14:35:00Z", summary: "Early reaction is noisy and reversible.",
      checks: [{ key: "official", label: "Official published cross-check", state: "UNAVAILABLE", detail: "Official actual not verified.", source: "NO_OFFICIAL_RELEASE_FEED", source_url: null }],
      reason_codes: ["EVIDENCE_NOT_WIN_PROBABILITY"] },
  };
}

it("shows an early completed-M1 result in the compact panel without presenting it as a signal", () => {
  const markup = renderToStaticMarkup(createElement(NewsAnalysisPreview, { data, selected: earlyEvent(), error: null, outdated: false }));
  expect(markup).toContain("Early reaction");
  expect(markup).toContain("-0.120%");
  expect(markup).toContain("M1");
  expect(markup).toContain("M5 pending");
  expect(markup).toContain("Not a probability");
  expect(markup).not.toContain("Gold down if confirmed");
});

it("exposes source conflicts and verification gaps alongside the early and M5 calculations", () => {
  const selected = earlyEvent();
  selected.confirmation = { ...selected.confirmation!, stage: "MIXED_EVIDENCE", source_agreement: "CONFLICT", summary: "Official and public values conflict." };
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data, selected }));
  expect(markup).toContain("Mixed evidence");
  expect(markup).toContain("Official and public values conflict");
  expect(markup).toContain("Official published cross-check");
  expect(markup).toContain("Official actual not verified");
  expect(markup).toContain("1.20");
  expect(markup).toContain("not independent");
});

it("does not display a prematurely supplied actual as a released fact", () => {
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data, selected: { ...data.events[0], actual: "999.99M" } }));
  expect(markup).not.toContain("999.99M");
});

it("shows original observed consensus timing separately from current displayed forecasts", () => {
  const selected = { ...earlyEvent(), pre_release_consensus: { forecast: "205K", known_at_utc: "2026-11-18T13:00:00Z", source: "PUBLIC_CALENDAR" } };
  const markup = renderToStaticMarkup(createElement(NewsConfirmationDetails, { event: selected }));
  expect(markup).toContain("Observed pre-release forecast: 205K");
  expect(markup).toContain("Not verified market-wide consensus");
  expect(markup).toContain("observed before release");
});

it.each(["status", "phase", "outdated"])("withholds actionable-looking full analysis when %s is unverified", (reason) => {
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, {
    data: reason === "status" ? { ...data, data_status: "DELAYED" } : data,
    selected: reason === "phase" ? { ...earlyEvent(), phase: "UNVERIFIED" } : earlyEvent(),
    unverified: reason === "outdated",
  }));
  expect(markup).toContain("Analysis unverified");
  expect(markup).not.toContain("DOWN if confirmed");
  expect(markup).not.toContain("-0.120%");
});

it("keeps an official-only actual separate from the public calendar and shows both calculation sources", () => {
  const selected = { ...earlyEvent(), phase: "OFFICIAL_REFERENCE" as const,
    surprise_calculation: { actual: 6.3, forecast: 5, delta: 1.3, units: "SOURCE_UNITS" as const,
      actual_source: "PHILADELPHIA_FED_MBOS", actual_source_url: "https://www.philadelphiafed.org/", forecast_source: "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT" } };
  const markup = renderToStaticMarkup(createElement(NewsIntelligenceContent, { data, selected }));
  expect(markup).toContain("Official published reference");
  expect(markup).toContain("+1.3 source units");
  expect(markup).toContain("Actual source");
  expect(markup).toContain("PHILADELPHIA_FED_MBOS");
  expect(markup).toContain("Forecast source");
  expect(markup).toContain("Calendar actual is not reported");
});
