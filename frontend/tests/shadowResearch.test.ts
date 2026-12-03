import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { ArchiveReplayResults, ShadowResearchResults, ShadowResearchWorkbench } from "../src/components/ShadowResearchWorkbench";
import type { ShadowValidation } from "../src/types/intelligence";

test("thin shadow results explain missing probability instead of displaying invented accuracy", () => {
  const report = { state: "INSUFFICIENT_DATA", sampled_decisions: 12, policy_horizons: [], bot_contributions: [],
    candidate_filter: { state: "INSUFFICIENT_DATA", labels: 4, minimum_labels: 150, live_probability: null },
    volatility: { state: "INSUFFICIENT_DATA", labels: 20, direction_probability: null },
    selection_control: { registered_trials: 8, interval: null, per_comparison_alpha: .00625 },
    regime_challenger: { eligible: 0 }, promotion: "NOT_APPROVED", live_probability: null } as ShadowValidation;
  const html = renderToStaticMarkup(createElement(ShadowResearchResults, { report }));
  expect(html).toContain("4 / 150");
  expect(html).toContain("Not a live win probability");
  expect(html).toContain("Shadow only");
  expect(html).not.toContain("NaN");
});

test("horizon audit separates expired review from observed outcomes and unknown costs", () => {
  const report = { state: "REVIEW_REQUIRED", sampled_decisions: 12,
    policy_horizons: [{ horizon_minutes: 60, labelled: 2, published_clusters: 1, exposure_clusters: 2,
      outcomes: { TP1_TOUCHED: 1, SL_TOUCHED: 1 }, overlap_excluded: 1, unresolved_or_gapped: 0,
      hypothetical_cost_stress: [{ extra_points_per_observation: 0, close_movement_points_after_spread_and_stress: 10 }] }],
    bot_contributions: [], candidate_filter: { state: "INSUFFICIENT_DATA", labels: 2, minimum_labels: 150 },
    volatility: { state: "INSUFFICIENT_DATA", labels: 0 }, selection_control: { registered_trials: 8, interval: null },
    regime_challenger: { eligible: 1 }, promotion: "NOT_APPROVED", live_probability: null } as ShadowValidation;
  const html = renderToStaticMarkup(createElement(ShadowResearchResults, { report }));
  expect(html).toContain("TP1 touched: 1");
  expect(html).toContain("SL touched: 1");
  expect(html).toContain("Actual fees and net profitability unavailable");
});

test("research controls expose a keyboard-submittable form without enabling unconfigured writes", () => {
  const html = renderToStaticMarkup(createElement(ShadowResearchWorkbench, {
    broker: "TEST", symbol: "XAUUSD", operatorToken: "", onTokenChange: () => {},
  }));
  expect(html).toContain('aria-label="Shadow validation controls"');
  expect(html).toContain('type="submit" disabled=""');
});

test("broad historical replay distinguishes price candidates from full-policy signals", () => {
  const html = renderToStaticMarkup(createElement(ArchiveReplayResults, { report: {
    broker_server: "TEST", symbol: "XAUUSD", evaluated: 250, technical_candidates: 80, full_policy_eligible: 0,
    historical_quote_missing: 250, historical_calendar_missing: 250,
    frozen_replays: { matched: 12, mismatched: 0, unreplayable: 0 }, cohorts: [], partitions: [],
  } }));
  expect(html).toContain("80 price-only candidates");
  expect(html).toContain("0 complete-policy eligible");
  expect(html).toContain("not published signals");
  expect(html).toContain("250 historical quote");
});

test("shadow safeguards expose the time buffer and drift without a live confidence score", () => {
  const report = { state: "REVIEW_REQUIRED", sampled_decisions: 180, policy_horizons: [], bot_contributions: [],
    candidate_filter: { state: "INSUFFICIENT_DATA", labels: 2, minimum_labels: 150,
      validation_plan: { gap_seconds: 3600, excluded: 2 },
      drift_psi: { state: "SHIFT_DETECTED", max_psi: .8, reference_count: 100, recent_count: 40, features: [] } },
    volatility: { state: "INSUFFICIENT_DATA", labels: 0 }, selection_control: { registered_trials: 8, interval: null },
    regime_challenger: { eligible: 0 }, promotion: "NOT_APPROVED", live_probability: null } as ShadowValidation;
  const html = renderToStaticMarkup(createElement(ShadowResearchResults, { report }));
  expect(html).toContain("60-minute buffer");
  expect(html).toContain("0.800");
  expect(html).toContain("shift detected");
  expect(html).toContain("not a live confidence score");
});
