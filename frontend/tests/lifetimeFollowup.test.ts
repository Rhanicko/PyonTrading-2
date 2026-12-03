import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { LifetimeFollowupResults } from "../src/components/LifetimeFollowup";
import type { SignalLifetime } from "../src/types/api";

test("distinguishes a review, unknown invalidation and incomplete longer price evidence", () => {
  const outcome = { label_version: "test", state: "DATA_GAP" as const, review_state: "EXPIRED" as const,
    source: "MT5_COMPLETED_BROKER_CANDLES" as const, timeframe: "M5" as const, tracking_end_utc: null,
    observed_through_utc: null, entry_touched_at_utc: null, tp1_touched_at_utc: null, tp2_touched_at_utc: null,
    stop_touched_at_utc: null, first_barrier: "NONE" as const, coverage_state: "GAPS" as const,
    expected_bars: 48, observed_bars: 3, excluded_prefix_seconds: 0, favorable_excursion_r: null,
    adverse_excursion_r: null, reason_codes: [] };
  const data: SignalLifetime = { signal_id: "one", broker_server: "Demo", symbol: "XAUUSD", provided_at_utc: "2026-11-18T12:00:00Z",
    case_context: null, review: { state: "EXPIRED", scheduled_at_utc: "2026-11-18T12:05:00Z" },
    invalidation: { state: "NOT_TRACKED", invalidated_at_utc: null },
    duration_estimate: { state: "NOT_ESTABLISHED", predicted_range_minutes: null, reason: "No validated model" },
    followups: [{ horizon_minutes: 240, outcome }], limitations: [] };
  const html = renderToStaticMarkup(createElement(LifetimeFollowupResults, { data }));
  expect(html).toContain("4 hours");
  expect(html).toContain("Incomplete price history");
  expect(html).toContain("3/48");
  expect(html).toContain("Invalidation not tracked");
  expect(html).toContain("Duration estimate not established");
  expect(html).toContain("Not a fill");
});
