import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import type { CachedReferenceSource } from "../src/types/intelligence";

const source: CachedReferenceSource = { source: "BLS_REVIEWED_MONTHLY_SERIES", state: "READY", kind: "MONTHLY_LEVELS",
  source_url: "https://api.bls.gov/publicAPI/v1/timeseries/data/", retrieved_at_utc: "2026-11-22T03:00:00Z", reason_codes: [],
  observations: [
    { series_id: "CUSR0000SA0", label: "CPI all items", period: "2026-10-01", value: 325.1, units: "INDEX_1982_84_100_SA" },
    { series_id: "CUSR0000SA0", label: "CPI all items", period: "2026-09-01", value: 324.1, units: "INDEX_1982_84_100_SA" },
  ] };

test("current source coverage shows latest series values with units, separate from recorded decisions", async () => {
  const { MacroCoveragePanel } = await import("../src/components/MacroCoveragePanel");
  const html = renderToStaticMarkup(createElement(MacroCoveragePanel, { sources: [source] }));
  expect(html).toContain("Current official source coverage");
  expect(html).toContain("325.1");
  expect(html).not.toContain("324.1");
  expect(html).toContain("index 1982 84 100 sa");
  expect(html).toContain("not historical decision evidence");
  expect(html).toContain("No votes or confidence scores");
});

test("missing keys show not configured, without zero observations or fabricated values", async () => {
  const { MacroCoveragePanel } = await import("../src/components/MacroCoveragePanel");
  const html = renderToStaticMarkup(createElement(MacroCoveragePanel, { sources: [{ ...source,
    source: "FRED_ALFRED", state: "NOT_CONFIGURED", observations: [], reason_codes: ["SERVER_SIDE_FRED_API_KEY_REQUIRED"] }] }));
  expect(html).toContain("Not configured");
  expect(html).toContain("No usable values");
  expect(html).not.toContain("325.1");
});

test("delayed values remain labelled last known rather than current confirmations", async () => {
  const { MacroCoveragePanel } = await import("../src/components/MacroCoveragePanel");
  const html = renderToStaticMarkup(createElement(MacroCoveragePanel, { sources: [{ ...source, state: "DELAYED" }] }));
  expect(html).toContain("Last known values");
  expect(html).toContain("Delayed");
  expect(html).not.toContain("href=\"javascript:");
});

test("Cleveland Fed nowcast is visibly separated from consensus and release actuals", async () => {
  const { MacroCoveragePanel } = await import("../src/components/MacroCoveragePanel");
  const html = renderToStaticMarkup(createElement(MacroCoveragePanel, { sources: [{ ...source,
    source: "CLEVELAND_FED_INFLATION_NOWCAST", kind: "CURRENT_PERIOD_MODEL_NOWCAST_NOT_OFFICIAL_ACTUAL",
    source_url: "https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting",
    documentation_url: "https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting",
    terms_url: "https://www.clevelandfed.org/privacy",
    attribution: "Federal Reserve Bank of Cleveland current-period model estimates. They are not market consensus or official actuals, not a gold-direction forecast and not a signal vote.",
    observations: [{ series_id: "CORE_CPI_MOM", label: "Core CPI month-over-month inflation model nowcast for November 2026",
      period: "2026-11-01", value: 0.21, units: "PERCENT_MOM_SA_NONANNUALIZED" }] }] }));
  expect(html).toContain("Cleveland Fed inflation nowcast");
  expect(html).toContain("not market consensus");
  expect(html).toContain("not a signal vote");
  expect(html).toContain("Terms");
  expect(html).toContain("https://www.clevelandfed.org/privacy");
  expect(html).toContain("https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting");
  expect(html).toContain("0.21");
});
