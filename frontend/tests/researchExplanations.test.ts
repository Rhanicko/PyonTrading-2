import { expect, it } from "vitest";
import { failureExplanation, validationSummaryExplanation } from "../src/services/researchExplanations";
import type { LiveResearchWatch } from "../src/types/api";

it("a calendar failure never displays its success condition", () => {
  const watch = { event_risk_state: "ELEVATED_EVENT_WINDOW", gates: [] } as unknown as LiveResearchWatch;
  const value = failureExplanation("CALENDAR_RISK_CHECKED", watch);
  expect(value).toContain("Elevated event window");
  expect(value).not.toContain("no known elevated");
  expect(value).toContain("fresh calendar review");
});

it("unknown failures remain unmet, not claimed successful", () => {
  expect(failureExplanation("NEW_GATE", null)).toContain("not satisfied");
});

it("does not describe a CLEAR summary as the cause of a failed quality proof", () => {
  const watch = { gates: [], data_quality: { status: "CLEAR", candle_gap_count: 0, spread_state: "NORMAL" } } as unknown as LiveResearchWatch;
  expect(failureExplanation("DATA_QUALITY_CLEAR", watch)).toContain("proof is not satisfied");
});

it("distinguishes directional observations from recorded paper candidates", () => {
  const result = validationSummaryExplanation({paper_candidates: 3, labelled_candidates: 3, directional_observations: 85, labelled_directional_observations: 84});
  expect(result).toContain("84/85 directional observations");
  expect(result).toContain("3/3 recorded paper candidates");
  expect(result).not.toContain("84/85 paper candidates");
  expect(result).toContain("not a TP/SL win rate");
});
