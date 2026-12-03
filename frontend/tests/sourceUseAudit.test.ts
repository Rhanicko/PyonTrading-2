import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";

test("no recorded ledger means no retroactive source confidence or invented test outcome", async () => {
  const { SourceUseAuditPanel } = await import("../src/components/SourceUseAuditPanel");
  const html = renderToStaticMarkup(createElement(SourceUseAuditPanel, {}));
  expect(html).toContain("No recorded source ledger yet");
  expect(html).toContain("Not established");
  expect(html).not.toContain("0% accuracy");
});

test("recorded source availability is not called measured predictive contribution", async () => {
  const { SourceUseAuditPanel } = await import("../src/components/SourceUseAuditPanel");
  const html = renderToStaticMarkup(createElement(SourceUseAuditPanel, { data: {
    state: "AVAILABILITY_ONLY_NOT_ABLATION", captured_decisions: 2,
    source_rows: [{ source: "NYFED_SOFR", upstream_origin: "NYFED", recorded_decisions: 2, ready_decisions: 1 }],
    incremental_prediction_skill: null, probability: null, policy_effect: "NONE_ADVISORY_ONLY", limitations: [] } }));
  expect(html).toContain("1/2 captured reviews");
  expect(html).toContain("Not an ablation or profitability result");
  expect(html).not.toContain("50% confidence");
});
