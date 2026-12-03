import { describe, expect, test } from "vitest";
import type { TimeframeEvidence } from "../src/types/api";
import { horizonResearch } from "../src/services/horizonResearch";

const observed = "2026-11-27T12:00:00Z";
function frame(timeframe: TimeframeEvidence["timeframe"], structure: TimeframeEvidence["structure"] = "UPWARD_STRUCTURE"): TimeframeEvidence {
  return { timeframe, window_label: "completed", required_completed_candles: 60, completed_candles: 60,
    data_status: "LIVE", source_timestamp_utc: observed, structure, reason_codes: ["COMPLETED_CANDLES_ONLY"] };
}
const evidence: TimeframeEvidence[] = ["M1", "M5", "M15", "H1", "H4", "D1"].map((value) => frame(value as TimeframeEvidence["timeframe"]));

describe("parallel horizon research", () => {
  test("distinguishes minute, hour and day context from the same completed-candle review", () => {
    const result = horizonResearch(evidence, observed, true);
    expect(result.map((item) => [item.id, item.state])).toEqual([
      ["MINUTE", "BULLISH"], ["HOUR", "BULLISH"], ["DAY", "BULLISH"],
    ]);
    expect(result[0].frames).toEqual(["M1", "M5", "M15"]);
    expect(result[2].frames).toEqual(["H1", "H4", "D1"]);
  });

  test("shows disagreement in affected horizons without changing unrelated horizon", () => {
    const mixed = evidence.map((item) => item.timeframe === "M1" ? { ...item, structure: "DOWNWARD_STRUCTURE" as const } : item);
    expect(horizonResearch(mixed, observed, true).map((item) => item.state)).toEqual(["MIXED", "BULLISH", "BULLISH"]);
  });

  test("withholds each horizon affected by missing, duplicate, incomplete or future evidence", () => {
    const broken = evidence.map((item) => item.timeframe === "H4" ? { ...item, source_timestamp_utc: "2026-11-27T12:00:01Z" } : item);
    expect(horizonResearch(broken, observed, true).map((item) => item.state)).toEqual(["BULLISH", "UNAVAILABLE", "UNAVAILABLE"]);
    expect(horizonResearch([...evidence, frame("M1")], observed, true)[0].state).toBe("UNAVAILABLE");
    const incomplete = evidence.map((item) => item.timeframe === "M5" ? { ...item, completed_candles: 2 } : item);
    expect(horizonResearch(incomplete, observed, true)[0].state).toBe("UNAVAILABLE");
  });

  test("never presents old or disconnected reviews as current context", () => {
    expect(horizonResearch(evidence, observed, false).every((item) => item.state === "UNAVAILABLE")).toBe(true);
    const prior = evidence.map((item) => item.timeframe === "H4" ? { ...item, reason_codes: ["PRIOR_BROKER_SESSION_CONTEXT"] } : item);
    expect(horizonResearch(prior, observed, true).map((item) => item.state)).toEqual(["BULLISH", "UNAVAILABLE", "UNAVAILABLE"]);
    const stale = evidence.map((item) => item.timeframe === "M1" ? { ...item, source_timestamp_utc: "2026-11-27T11:57:00Z" } : item);
    expect(horizonResearch(stale, observed, true)[0].state).toBe("UNAVAILABLE");
  });

  test("rejects timestamps without an explicit timezone", () => {
    const localNaive = new Date(observed).toLocaleString("sv-SE").replace(" ", "T");
    const naive = evidence.map((item) => item.timeframe === "M1" ? { ...item, source_timestamp_utc: localNaive } : item);
    expect(horizonResearch(naive, observed, true)[0].state).toBe("UNAVAILABLE");
    expect(horizonResearch(evidence, localNaive, true).every((item) => item.state === "UNAVAILABLE")).toBe(true);
  });
});
