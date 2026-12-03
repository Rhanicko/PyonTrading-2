import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import type { AuctionContext } from "../src/types/news";

const data: AuctionContext = { source: "US_TREASURY_AUCTIONS_V2", state: "READY", signal_authority: false,
  retrieved_at_utc: "2026-11-22T03:00:00Z", source_url: "https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/",
  auctions: [{ auction_id: "a".repeat(64), version_hash: "b".repeat(64), state: "ANNOUNCED", cusip: "91282CRY9",
    description: "2-Year Note", term: "2-Year", auction_date: "2026-11-23", auction_close_time_text: "01:00 PM",
    issue_date: "2026-11-30", source_record_date: "2026-11-30", reopening: false, high_yield_percent: null,
    bid_to_cover_ratio: null, first_observed_at_utc: "2026-11-22T03:00:00Z", versions_observed: 1 }], reason_codes: [] };

test("auction announcements do not display unpublished yields, zero demand or invented intraday timestamps", async () => {
  const { AuctionContextPanel } = await import("../src/components/AuctionContextPanel");
  const html = renderToStaticMarkup(createElement(AuctionContextPanel, { data }));
  expect(html).toContain("2-Year Note");
  expect(html).toContain("Date-only schedule");
  expect(html).toContain("Results not verified");
  expect(html).not.toContain("0.00");
  expect(html).toContain("No auction-tail or gold-direction inference");
});

test("published result measures are descriptive and delayed caches are labelled", async () => {
  const { AuctionContextPanel } = await import("../src/components/AuctionContextPanel");
  const html = renderToStaticMarkup(createElement(AuctionContextPanel, { data: { ...data, state: "DELAYED", auctions: [{ ...data.auctions[0],
    state: "RESULT_AVAILABLE", auction_date: "2026-11-19", bid_to_cover_ratio: 2.55, high_yield_percent: 4.2 }] } }));
  expect(html).toContain("Last snapshot");
  expect(html).toContain("2.55");
  expect(html).toContain("4.200%");
  expect(html).not.toContain("Gold up");
});
