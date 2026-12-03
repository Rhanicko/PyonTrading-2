import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { ReferenceContextPanel } from "../src/components/ReferenceContextPanel";
import type { ReferenceContext } from "../src/types/intelligence";
import { LiveResearchWatch } from "../src/components/LiveResearchWatch";

test("macro backdrop labels historical dates, units and lack of signal authority", () => {
  const data = { state: "REFERENCE_ONLY", channel_state: "BOTH_RISING", observed_at_utc: "2026-11-16T20:00:00Z",
    comparison: { periods: ["2026-11-12", "2026-11-13"], dollar_change_percent: 2, real_yield_change_basis_points: 10, period_age_days: 3 },
    sources: [], reason_codes: [], live_probability: null, signal_authority: false } as ReferenceContext;
  const html = renderToStaticMarkup(createElement(ReferenceContextPanel, { data }));
  expect(html).toContain("2026-11-13");
  expect(html).toContain("2.00%");
  expect(html).toContain("10.00 bps");
  expect(html).toContain("not DXY");
  expect(html).toContain("not a signal confirmation");
});

test("missing or delayed references never display a directional assessment", () => {
  const html = renderToStaticMarkup(createElement(ReferenceContextPanel, { data: { state: "DELAYED", comparison: null,
    channel_state: "UNAVAILABLE", sources: [], reason_codes: [] } as unknown as ReferenceContext }));
  expect(html).toContain("No usable matched-period assessment");
  expect(html).not.toContain("Both rising");
  expect(html).not.toContain("NaN");
});

test("manual review failure stays visible beside its action without becoming a research-source error", () => {
  const html = renderToStaticMarkup(createElement(LiveResearchWatch, { watch: null, quote: null,
    quoteFresh: false, nowMs: Date.now(), coordination: {totalBots: 0, liveBots: 0, blockedBots: 0,
      notConfiguredBots: 0, degradedBots: 0, agreementCount: null, requiredAgreementCount: null, ensembleDecision: null},
    onSaveReview: () => {}, savingReview: false, reviewError: "Owner access required in Sources & rules" }));
  expect(html).toContain('role="alert"');
  expect(html).toContain("Owner access required");
  expect(html).not.toContain("Research refresh issue");
});
