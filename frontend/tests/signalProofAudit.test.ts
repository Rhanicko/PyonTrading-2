import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { SignalProofAuditPanel } from "../src/components/SignalProofAuditPanel";
import type { ValidationSummary } from "../src/types/api";

it("explains why legacy candidate counts are not a held-out accuracy result", () => {
  const summary: ValidationSummary = { symbol: "XAUUSD", total_frozen_decisions: 30,
    paper_candidates: 30, labelled_candidates: 30, directional_matches: 20, accuracy_percent: null,
    calibration_state: "UNSCOPED_EVIDENCE", walk_forward: { held_out_labels: null }, regime_counts: {},
    maximum_drawdown_points: null, cost_status: "COSTS_INCOMPLETE", reason_codes: ["UNSCOPED_OVERLAPPING_LABELS_NOT_VALIDATION"],
    proof_audit: { source: "LOCAL_FROZEN_RESEARCH_RUNS", sample_limit: 500, sampled_runs: 30,
      proof_evaluated_runs: 30, eligible_runs: 0, published_signals: 0, latest_proof_anchor_utc: null,
      failed_checks: [], reason_codes: [] } };
  const html = renderToStaticMarkup(createElement(SignalProofAuditPanel, { summary, hidden: false }));
  expect(html).toContain("Legacy candidates may overlap and mix strategy versions");
  expect(html).toContain("Held-out direction labels unavailable");
});
