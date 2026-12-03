import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { FundingContextPanel } from "../src/components/FundingContextPanel";
import type { FundingContext } from "../src/types/intelligence";

const reference = { state: "REFERENCE_ONLY", data_class: "DERIVED_REFERENCE", signal_authority: false,
  effective_date: "2026-11-19", previous_effective_date: "2026-11-18", sofr_percent: 3.91, effr_percent: 3.88,
  spread_basis_points: 3, sofr_change_basis_points: 1, effr_change_basis_points: 0, sources: [], reason_codes: [],
  terms_url: "https://www.newyorkfed.org/privacy/termsofuse", attribution: "© 2026 Federal Reserve Bank of New York.",
} as FundingContext;

test("funding display distinguishes dated overnight rates and basis-point calculation", () => {
  const html = renderToStaticMarkup(createElement(FundingContextPanel, { data: reference }));
  expect(html).toContain("2026-11-19");
  expect(html).toContain("3.91%");
  expect(html).toContain("3.88%");
  expect(html).toContain("3.00 bps");
  expect(html).toContain("not a Treasury yield or signal confirmation");
  expect(html).toContain("New York Fed");
  expect(html).toContain("not responsible for publication");
  expect(html).toContain("not affiliated with the New York Fed");
});

test("missing funding never fills the spread with zero or displays stale calculations", () => {
  const html = renderToStaticMarkup(createElement(FundingContextPanel, { data: { ...reference, state: "DELAYED" } }));
  expect(html).toContain("No current matched-date funding assessment");
  expect(html).not.toContain("3.00 bps");
});

test("an absent prior change is not rendered as undefined", () => {
  const html = renderToStaticMarkup(createElement(FundingContextPanel, { data: { ...reference,
    sofr_change_basis_points: null, effr_change_basis_points: null } }));
  expect(html).not.toContain("undefined");
  expect(html).toContain("Prior changes unavailable");
});
