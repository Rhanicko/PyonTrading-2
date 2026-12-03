import { describe, expect, it } from "vitest";
import { isQuoteFresh, isResearchFresh, isWatchCurrent, receiveQuote, selectCurrentQuote } from "../src/services/liveFreshness";
import * as feedFreshness from "../src/services/liveFreshness";

describe("live research freshness", () => {
  const now = Date.parse("2026-11-13T00:00:10Z");

  it("withdraws a frozen LIVE quote after updates stop", () => {
    expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: 0.5 }, now)).toBe(true);
    expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:00Z", tick_age_seconds: 0.5 }, now)).toBe(false);
  });

  it("rejects delayed, old-tick and invalid quotes", () => {
    expect(isQuoteFresh({ data_status: "DELAYED", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: 0.5 }, now)).toBe(false);
    expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: 8 }, now)).toBe(false);
    expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "bad", tick_age_seconds: 0.5 }, now)).toBe(false);
  });

  it("counts time since receipt as part of the tick's current age", () => {
    expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:06Z", tick_age_seconds: 2 }, now)).toBe(false);
    expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:06Z", tick_age_seconds: .5 }, now)).toBe(true);
  });

  it("never presents future or non-finite tick ages as live", () => {
    for (const tick_age_seconds of [-3, Number.NaN, Number.POSITIVE_INFINITY]) {
      expect(isQuoteFresh({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds }, now)).toBe(false);
    }
  });

  it("waits for a slightly future broker tick to mature without relaxing the five-second age limit", () => {
    const candidate = { data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:10Z", tick_age_seconds: -.4 };
    expect(isQuoteFresh(candidate, now)).toBe(false);
    expect(isQuoteFresh(candidate, now + 500)).toBe(true);
    expect(isQuoteFresh(candidate, now + 5_500)).toBe(false);
  });

  it("retains only a still-fresh verified price while the newest tick is briefly in the future", () => {
    const previous = { symbol: "XAUUSD", data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: .1 };
    const next = { ...previous, observed_at_utc: "2026-11-13T00:00:10Z", tick_age_seconds: -.4 };
    const buffer = receiveQuote({ latest: previous, previous: null }, next, now);
    expect(selectCurrentQuote(buffer, now)).toBe(previous);
    expect(selectCurrentQuote(buffer, now + 500)).toBe(next);
    expect(selectCurrentQuote(buffer, now + 7_000)).toBe(next);
    expect(isQuoteFresh(selectCurrentQuote(buffer, now + 7_000), now + 7_000)).toBe(false);
  });

  it.each(["STALE", "DISCONNECTED", "SOURCE_ERROR"])("never falls back to a LIVE price when the newest source says %s", (data_status) => {
    const previous = { symbol: "XAUUSD", data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: .1 };
    const latest = { ...previous, data_status, observed_at_utc: "2026-11-13T00:00:10Z", tick_age_seconds: -.4 };
    expect(selectCurrentQuote({ latest, previous }, now)).toBe(latest);
  });

  it("rejects cross-symbol and excessive-future fallbacks, and ignores out-of-order responses", () => {
    const previous = { symbol: "XAUUSD", data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: .1 };
    const latest = { ...previous, symbol: "EURUSD", observed_at_utc: "2026-11-13T00:00:10Z", tick_age_seconds: -.4 };
    expect(selectCurrentQuote({ latest, previous }, now)).toBe(latest);
    const excessive = { ...latest, symbol: "XAUUSD", tick_age_seconds: -10 };
    expect(selectCurrentQuote({ latest: excessive, previous }, now)).toBe(excessive);
    const current = { latest, previous: null };
    expect(receiveQuote(current, previous, now)).toBe(current);
  });

  it("clears the verified buffer across a failed source so it cannot be revived by a pending future tick", () => {
    const previous = { symbol: "XAUUSD", data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: .1 };
    const failure = { ...previous, data_status: "SOURCE_ERROR", observed_at_utc: "2026-11-13T00:00:10Z" };
    const failed = receiveQuote({ latest: previous, previous: null }, failure, now);
    expect(failed.previous).toBeNull();
    const pending = { ...previous, observed_at_utc: "2026-11-13T00:00:10.100Z", tick_age_seconds: -.4 };
    const recovering = receiveQuote(failed, pending, now + 100);
    expect(selectCurrentQuote(recovering, now + 100)).toBe(pending);
    expect(isQuoteFresh(selectCurrentQuote(recovering, now + 100), now + 100)).toBe(false);
  });

  it("expires an old directional watch even if its last payload said active", () => {
    expect(isWatchCurrent("2026-11-13T00:00:11Z", now)).toBe(true);
    expect(isWatchCurrent("2026-11-13T00:00:09Z", now)).toBe(false);
  });

  it("does not call a frozen research snapshot current just because quotes still arrive", () => {
    expect(isResearchFresh("2026-11-13T00:00:09Z", now)).toBe(true);
    expect(isResearchFresh("2026-11-12T23:59:54Z", now)).toBe(false);
    expect(isResearchFresh("2026-11-13T00:00:13Z", now)).toBe(false);
    expect(isResearchFresh("bad", now)).toBe(false);
  });

  it("does not clutter a verified live feed with a stale notice", () => {
    expect(feedFreshness.marketFeedNotice({ data_status: "LIVE", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: 0.5 }, now)).toBeNull();
  });

  it("labels recorded candles as non-live when broker ticks are stale", () => {
    const notice = feedFreshness.marketFeedNotice({ data_status: "STALE", observed_at_utc: "2026-11-13T00:00:09Z", source_timestamp_utc: "2026-11-12T22:00:00Z", tick_age_seconds: 7200 }, now);
    expect(notice).toContain("MT5 feed stale");
    expect(notice).toContain("recorded candles");
    expect(notice).toContain("06:00:00 AM PHT");
    expect(notice).toContain("not live prices or a new signal");
  });

  it("distinguishes pending clock verification from a verified but inactive feed", () => {
    const notice = feedFreshness.marketFeedNotice({ data_status: "SOURCE_ERROR", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: -1000, reason_codes: ["BROKER_CLOCK_CALIBRATION_PENDING"] }, now);
    expect(notice).toContain("Verifying the MT5 broker clock");
    expect(notice).not.toContain("feed stale");
  });

  it("explains clock recovery without presenting unavailable quotes as live", () => {
    const quote = { data_status: "SOURCE_ERROR", observed_at_utc: "2026-11-13T00:00:09Z", tick_age_seconds: -1000, reason_codes: ["BROKER_CLOCK_CALIBRATION_PENDING"] };
    expect(feedFreshness.marketStatusLabel(quote.data_status, quote.reason_codes)).toBe("VERIFYING CLOCK");
    expect(feedFreshness.marketFeedNotice(quote, now)).toContain("automatically");
    expect(isQuoteFresh(quote, now)).toBe(false);
    expect(feedFreshness.marketStatusLabel("SOURCE_ERROR", ["INVALID_OR_CROSSED_QUOTE"])).toBe("SOURCE ERROR");
  });
});
