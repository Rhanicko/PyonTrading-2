import { expect, test } from "vitest";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { SignalHistoryPanel } from "../src/components/SignalHistoryPanel";
import { ResearchBotNetwork } from "../src/components/ResearchBotNetwork";
import type { SignalHistory, SignalHistoryEntry, SignalLevelOutcome } from "../src/types/api";

const outcome: SignalLevelOutcome = {
  label_version: "price-level-observation-v1", state: "TP2_TOUCHED", review_state: "EXPIRED",
  source: "MT5_COMPLETED_BROKER_CANDLES", timeframe: "M1", tracking_end_utc: "2026-11-18T13:00:00Z",
  observed_through_utc: "2026-11-18T13:00:00Z", entry_touched_at_utc: "2026-11-18T12:01:00Z",
  tp1_touched_at_utc: "2026-11-18T12:10:00Z", tp2_touched_at_utc: "2026-11-18T12:20:00Z",
  stop_touched_at_utc: null, first_barrier: "TP1", coverage_state: "COMPLETE",
  expected_bars: 59, observed_bars: 59, excluded_prefix_seconds: 58,
  favorable_excursion_r: 2.3, adverse_excursion_r: .4, reason_codes: ["PARTIAL_PUBLICATION_BAR_EXCLUDED"],
};
const entry: SignalHistoryEntry = {
  signal_id: "auto-test", provided_at_utc: "2026-11-18T12:00:02Z", symbol: "XAUUSD", source: "MT5",
  source_timestamp_utc: "2026-11-18T12:00:00Z", data_status: "LIVE", analysis_mode: "AUTOMATIC_RESEARCH_WATCH_V1",
  decision: "WATCH_LONG", market_context: "UPWARD_STRUCTURE", summary: "Frozen directional watch",
  event_risk_state: "CLEAR", paper_status: "NOT_CREATED", input_fingerprint: "original", reason_codes: [],
  signal_kind: "AUTOMATIC", broker_server: "Demo", expires_at_utc: "2026-11-18T12:05:00Z",
  reference_levels: { entry: 100, stop_loss: 98, take_profit_1: 102, take_profit_2: 104,
    source_candle_close_utc: "2026-11-18T12:00:00Z", quote_observed_at_utc: "2026-11-18T12:00:01Z", basis: "M5_ATR14_1R_2R_UNVALIDATED" },
  level_outcome: outcome,
};

function render(value = entry, activeBroker = "Demo") {
  const history: SignalHistory = { entries: [value], source: "PYONTRADING2_SIGNAL_HISTORY", data_status: "STALE",
    observed_at_utc: "2026-11-18T14:00:00Z", source_timestamp_utc: null, reason_codes: [], broker_server: "Demo", symbol: "XAUUSD" };
  return renderToStaticMarkup(createElement(SignalHistoryPanel, { history, error: null, nowMs: Date.parse("2026-11-18T14:00:00Z"),
    desktopPermission: "unsupported", onEnableDesktopAlerts: () => {}, hidden: false, activeBroker }));
}

test("an expired review does not hide the observed TP2 result or claim a fill", () => {
  const html = render();
  expect(html).toContain("TP2 reached");
  expect(html).toContain("Review expired");
  expect(html).toContain("Not a fill or P&amp;L");
  expect(html).not.toContain("Historical · expired");
});

test("history separates review expiry from the observed threshold-time range and unvalidated duration estimate", () => {
  const html = render();
  expect(html).toContain("First recorded TP1: 8m 58s–9m 58s after publication");
  expect(html).toContain("Estimated setup lifetime: Not established");
  expect(html).toContain("first 58 seconds excluded");
});

test("missing price bars do not produce an apparently certain threshold-time range", () => {
  const html = render({ ...entry, level_outcome: { ...outcome, state: "DATA_GAP", coverage_state: "GAPS", observed_bars: 3 } });
  expect(html).toContain("Incomplete price history");
  expect(html).not.toContain("First recorded TP1:");
});

test("ambiguous same-bar outcomes display uncertainty and the evidence window", () => {
  const html = render({ ...entry, level_outcome: { ...outcome, state: "AMBIGUOUS", first_barrier: "AMBIGUOUS" } });
  expect(html).toContain("Order uncertain");
  expect(html).toContain("59/59");
  expect(html).toContain("first 58 seconds excluded");
});

test("missing outcome evidence never defaults to SL or success", () => {
  const html = render({ ...entry, level_outcome: null });
  expect(html).toContain("Awaiting outcome evidence");
  expect(html).not.toContain("SL reached first");
});

test("a delayed history response from the previous broker cannot display old outcomes", () => {
  const html = render(entry, "Different-Demo");
  expect(html).toContain("Waiting for history from the selected broker");
  expect(html).not.toContain("TP2 reached");
});

test("postmortem observer displays the same history feedback without claiming training", () => {
  const html = renderToStaticMarkup(createElement(ResearchBotNetwork, {
    bots: [{ bot_id: "postmortem", label: "Postmortem", source: "LOCAL_AUDIT", source_url: null,
      data_status: "LIVE", state: "COLLECTING_EVIDENCE", source_timestamp_utc: null,
      updated_at_utc: "2026-11-18T14:00:00Z", summary: "Frozen evidence", skills: [], facts: [], reason_codes: [], evidence_count: 0 }],
    professional: null, pipeline: null, error: null, nowMs: Date.parse("2026-11-18T14:00:00Z"),
    onSources: () => {}, onAutomation: () => {}, outcomeSummary: {
      automatic_signals: 6, overlapping_clusters: 1, favorable_closes: 2, adverse_closes: 4,
      outcome_counts: { SL_TOUCHED: 4, TP1_THEN_SL: 2 }, performance_state: "INSUFFICIENT_INDEPENDENT_EVIDENCE",
      reason_codes: [], offset: 0, has_more: false, scope: "CURRENT_PAGE_SAME_BROKER",
    },
  }));
  expect(html).toContain("6 published watches / 1 overlapping clusters");
  expect(html).toContain("4 stop-first / 2 TP1-then-stop");
  expect(html).toContain("not automatic training");
});
