import { expect, test } from "vitest";
import { documentAlertTransition } from "../src/services/documentNotifications";
import type { DocumentAttention, DocumentSource } from "../src/types/news";

const now = Date.parse("2026-11-22T03:00:00Z");
const event = { event_id: "one", document_id: "doc", version_hash: "version", kind: "NEW_DOCUMENT",
  source: "FED_MONETARY_RSS", signal_authority: false, title: "FOMC statement", url: "https://www.federalreserve.gov/newsevents/pressreleases/monetary20261028a.htm",
  observed_at_utc: "2026-11-22T02:59:00Z", published_at_utc: "2026-11-22T02:55:00Z" } as DocumentAttention;
const source = { source: "FED_MONETARY_RSS", state: "READY", attention: [event] } as DocumentSource;

test("initial load seeds document cursor without flooding historical alerts", () => {
  const result = documentAlertTransition([source], null, now);
  expect(result.alerts).toEqual([]);
  expect(result.seen).toContain("one");
});

test("new document emits once per version and repeated polls remain quiet", () => {
  const first = documentAlertTransition([source], [], now);
  expect(first.alerts.map(item => item.event_id)).toEqual(["one"]);
  expect(documentAlertTransition([source], first.seen, now).alerts).toEqual([]);
});

test("delayed, future and old discovery records never become fresh alerts", () => {
  expect(documentAlertTransition([{ ...source, state: "DELAYED" }], [], now).alerts).toEqual([]);
  expect(documentAlertTransition([{ ...source, attention: [{ ...event, observed_at_utc: "2026-11-22T04:00:00Z" }] }], [], now).alerts).toEqual([]);
  expect(documentAlertTransition([source], [], now + 3600000).alerts).toEqual([]);
});
