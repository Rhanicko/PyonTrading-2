import { expect, test } from "vitest";
import type { SignalHistory } from "../src/types/api";
import { mergeSignalHistory } from "../src/services/signalHistoryState";

const active = { broker_server: "Demo", configured_symbol: "XAUUSD" };
const current: SignalHistory = { broker_server: "Demo", symbol: "XAUUSD", entries: [],
  source: "PYONTRADING2_SIGNAL_HISTORY", data_status: "LIVE", source_timestamp_utc: null,
  observed_at_utc: "2026-11-19T00:00:10Z", reason_codes: [] };

test("a slow older history response cannot replace a newer outcome snapshot", () => {
  expect(mergeSignalHistory(current, { ...current, observed_at_utc: "2026-11-19T00:00:05Z" }, active)).toBe(current);
});

test("an old broker or symbol response is discarded instead of hiding the current history", () => {
  expect(mergeSignalHistory(current, { ...current, broker_server: "Other" }, active)).toBe(current);
  expect(mergeSignalHistory(current, { ...current, symbol: "OtherGold" }, active)).toBe(current);
});

test("a verified new broker may replace the previous broker's saved history", () => {
  const next = { ...current, broker_server: "New-Demo", observed_at_utc: "2026-11-19T00:00:11Z" };
  expect(mergeSignalHistory(current, next, { ...active, broker_server: "New-Demo" })).toBe(next);
});

test("unverified source identity and invalid observation times cannot replace history", () => {
  expect(mergeSignalHistory(current, { ...current, observed_at_utc: "invalid" }, active)).toBe(current);
  expect(mergeSignalHistory(current, { ...current, broker_server: null }, active)).toBe(current);
  expect(mergeSignalHistory(null, current, null)).toBeNull();
});
