import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { OfficialDocumentsPanel } from "../src/components/OfficialDocumentsPanel";
import type { DocumentSource } from "../src/types/news";

const source = {
  source: "FED_MONETARY_RSS", source_url: "https://www.federalreserve.gov/feeds/press_monetary.xml",
  state: "READY", signal_authority: false, data_class: "OFFICIAL_DOCUMENT_FEED",
  retrieved_at_utc: "2026-11-22T01:00:00Z", next_attempt_at_utc: "2026-11-22T01:15:00Z", reason_codes: [],
  documents: [{ document_id: "one", version_hash: "version", source: "FED_MONETARY_RSS",
    title: "FOMC statement <script>unsafe</script>", summary: "A policy notice, not an actual.",
    url: "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm",
    document_type: "POLICY_STATEMENT", published_at_utc: "2026-11-18T19:00:00Z",
    first_observed_at_utc: "2026-11-22T01:00:00Z", retrieved_at_utc: "2026-11-22T01:00:00Z" }],
} as DocumentSource;

test("Fed documents show publication separately from retrieval without signal authority", () => {
  const html = renderToStaticMarkup(createElement(OfficialDocumentsPanel, { sources: [source] }));
  expect(html).toContain("Federal Reserve communications");
  expect(html).toContain("Published");
  expect(html).toContain("Checked");
  expect(html).toContain("First observed");
  expect(html).toContain("not a forecast or signal confirmation");
  expect(html).toContain("&lt;script&gt;");
  expect(html).not.toContain("<script>");
  expect(html).not.toContain("Gold up");
  expect(html).not.toContain("LIVE");
});

test("delayed and unavailable feeds remain explicit, retaining last-good documents", () => {
  const html = renderToStaticMarkup(createElement(OfficialDocumentsPanel, { sources: [
    { ...source, state: "DELAYED" }, { ...source, source: "FED_SPEECHES_RSS", state: "UNAVAILABLE", documents: [] },
  ] }));
  expect(html).toContain("Delayed");
  expect(html).toContain("Unavailable");
  expect(html).toContain("No cached documents");
  expect(html).toContain("FOMC statement");
});

test("failed page refresh never labels the retained feed current or makes unsafe links", () => {
  const html = renderToStaticMarkup(createElement(OfficialDocumentsPanel, { requestFailed: true,
    sources: [{ ...source, documents: [{ ...source.documents[0], url: "javascript:alert(1)" }] }] }));
  expect(html).toContain("Last snapshot");
  expect(html).not.toContain("Current");
  expect(html).not.toContain('href="javascript:');
});

test("missing optional documents have a useful empty state", () => {
  const html = renderToStaticMarkup(createElement(OfficialDocumentsPanel, { sources: [] }));
  expect(html).toContain("Awaiting the first feed refresh");
  expect(html).not.toContain("undefined");
});

test("document text comparison displays cited passages but no inferred gold bias", () => {
  const html = renderToStaticMarkup(createElement(OfficialDocumentsPanel, { sources: [{ ...source,
    documents: [{ ...source.documents[0], text_evidence: { data_class: "OFFICIAL_DOCUMENT_TEXT", signal_authority: false,
      state: "AVAILABLE", body_hash: "hash", retrieved_at_utc: source.retrieved_at_utc, first_observed_at_utc: source.retrieved_at_utc,
      paragraph_count: 7, excerpt: "Policy text", reason_codes: [], next_attempt_at_utc: null,
      comparison: { state: "TEXT_CHANGES_OBSERVED", method: "paragraph-diff-v1", signal_authority: false,
        before_url: source.documents[0].url, after_url: source.documents[0].url, before_hash: "old", after_hash: "new",
        compared_at_utc: source.retrieved_at_utc!, limitation: "Text differences only; not a gold forecast.",
        changes: [{ before: "Maintain the range.", after: "Lower the range." }] } } }],
  }] }));
  expect(html).toContain("Text comparison");
  expect(html).toContain("Maintain the range.");
  expect(html).toContain("Lower the range.");
  expect(html).toContain("Previous document");
  expect(html).not.toContain("Gold up");
});
