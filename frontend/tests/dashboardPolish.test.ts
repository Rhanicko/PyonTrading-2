import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { LiveResearchWatch } from "../src/components/LiveResearchWatch";
import * as viewport from "../src/services/chartViewport";
import * as freshness from "../src/services/liveFreshness";
import type { ResearchSignalProof } from "../src/types/api";

test("an unverified setup exposes its eligibility separately from price levels", () => {
  const html = renderToStaticMarkup(createElement(LiveResearchWatch, {
    watch: null, quote: null, quoteFresh: false, nowMs: 0,
    coordination: { totalBots: 0, liveBots: 0, blockedBots: 0, notConfiguredBots: 0, degradedBots: 0,
      agreementCount: null, requiredAgreementCount: null, ensembleDecision: null },
    onSaveReview: () => {}, savingReview: false,
  }));
  expect(html).toContain('aria-label="Research eligibility"');
  expect(html).toContain("Checking evidence");
  expect(html).not.toContain("Qualified research");
  expect(html).not.toContain("All sources ready");
  expect(html).toContain("Expected duration: not established");
  expect(html).toContain("Next review");
});

test("indicative levels are not labelled qualified without current, complete publication evidence", () => {
  const proof: ResearchSignalProof = { publication_state: "ELIGIBLE", performance_state: "UNVALIDATED",
    checks: [{ code: "SOURCE", passed: true, detail: "Fresh source" }], rule_versions: [], reason_codes: [] };
  expect(freshness.researchReadiness(proof, true, true)).toEqual({ state: "qualified", label: "Qualified research" });
  expect(freshness.researchReadiness(proof, false, true).state).toBe("unverified");
  expect(freshness.researchReadiness(proof, true, false).state).toBe("pending");
  expect(freshness.researchReadiness({ ...proof, checks: [] }, true, true).state).toBe("checking");
  expect(freshness.researchReadiness({ ...proof, publication_state: "WITHHELD" }, true, true).state).toBe("scenario");
  expect(freshness.researchReadiness({ ...proof, checks: [{ ...proof.checks[0], passed: false }] }, true, true).state).toBe("scenario");
});

test("the activity pane leaves price-chart room on shorter screens", () => {
  expect(viewport.activityPaneHeight(300)).toBe(54);
  expect(viewport.activityPaneHeight(200)).toBe(52);
  expect(viewport.activityPaneHeight(900)).toBe(96);
});
