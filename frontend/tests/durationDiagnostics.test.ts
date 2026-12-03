import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { DurationDiagnostics } from "../src/components/DurationDiagnostics";

test("shows insufficient research cases without inventing a duration or confidence", () => {
  const html = renderToStaticMarkup(createElement(DurationDiagnostics, { data: { eligible_cases: 0, excluded_cases: 5,
    validation_state: "INSUFFICIENT_DATA", live_duration_prediction: null, promotion: "NOT_APPROVED", descriptive: null } }));
  expect(html).toContain("0 usable");
  expect(html).toContain("5 excluded");
  expect(html).toContain("Duration estimate not established");
  expect(html).toContain("partial publication bars");
  expect(html).not.toContain("NaN");
});
