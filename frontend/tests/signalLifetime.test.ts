import { expect, test } from "vitest";
import type { SignalLevelOutcome } from "../src/types/api";
import { firstThresholdWindow } from "../src/services/signalLifetime";

const outcome: SignalLevelOutcome = {
  label_version: "price-level-observation-v1", state: "TP2_TOUCHED", review_state: "EXPIRED",
  source: "MT5_COMPLETED_BROKER_CANDLES", timeframe: "M1", tracking_end_utc: "2026-11-18T13:00:00Z",
  observed_through_utc: "2026-11-18T12:20:00Z", entry_touched_at_utc: null,
  tp1_touched_at_utc: "2026-11-18T12:10:00Z", tp2_touched_at_utc: "2026-11-18T12:20:00Z",
  stop_touched_at_utc: null, first_barrier: "TP1", coverage_state: "COMPLETE", expected_bars: 19,
  observed_bars: 19, excluded_prefix_seconds: 58, favorable_excursion_r: 2, adverse_excursion_r: 0.5, reason_codes: [],
};

test("reports the observed bar as a time range after publication rather than an exact hit time", () => {
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", outcome)).toEqual({
    barrier: "TP1", earliestSeconds: 538, latestSeconds: 598, excludedPrefixSeconds: 58,
  });
});

test("uses the stop-first time for a stop-first short or long outcome", () => {
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, state: "SL_TOUCHED", first_barrier: "SL",
    stop_touched_at_utc: "2026-11-18T12:05:00Z", tp1_touched_at_utc: "2026-11-18T12:10:00Z" })?.latestSeconds).toBe(298);
});

test("never assigns a first threshold duration to incomplete, ambiguous or inconsistent evidence", () => {
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, state: "DATA_GAP", coverage_state: "GAPS" })).toBeNull();
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, state: "AMBIGUOUS", first_barrier: "AMBIGUOUS" })).toBeNull();
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, stop_touched_at_utc: "2026-11-18T12:09:00Z" })).toBeNull();
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, state: "HORIZON_ENDED" })).toBeNull();
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, excluded_prefix_seconds: 120 })).toBeNull();
  expect(firstThresholdWindow("2026-11-18T12:00:02", outcome)).toBeNull();
  expect(firstThresholdWindow("2026-11-18T12:00:02Z", { ...outcome, observed_through_utc: "2026-11-18T12:09:00Z" })).toBeNull();
});
