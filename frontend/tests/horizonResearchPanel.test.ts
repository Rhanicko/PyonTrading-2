import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { HorizonResearchPanel } from "../src/components/HorizonResearchPanel";

test("shows every horizon as unavailable when the source review is not current", () => {
  const html = renderToStaticMarkup(createElement(HorizonResearchPanel, { evidence: [], observedAt: null, current: false }));
  expect(html).toContain("Minute context");
  expect(html).toContain("Hour context");
  expect(html).toContain("Day context");
  expect(html.match(/Unavailable/g)).toHaveLength(3);
  expect(html).toContain("not separate signals");
  expect(html).not.toContain("Bullish structure");
});
