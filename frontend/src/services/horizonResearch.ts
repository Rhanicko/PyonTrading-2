import type { TimeframeEvidence } from "../types/api";

export interface HorizonResearch {
  id: "MINUTE" | "HOUR" | "DAY";
  frames: TimeframeEvidence["timeframe"][];
  state: "BULLISH" | "BEARISH" | "MIXED" | "UNAVAILABLE";
  unavailableFrames: TimeframeEvidence["timeframe"][];
}

const profiles: Pick<HorizonResearch, "id" | "frames">[] = [
  { id: "MINUTE", frames: ["M1", "M5", "M15"] },
  { id: "HOUR", frames: ["M15", "H1", "H4"] },
  { id: "DAY", frames: ["H1", "H4", "D1"] },
];
const durationMs: Record<TimeframeEvidence["timeframe"], number> = {
  M1: 60_000, M5: 300_000, M15: 900_000, H1: 3_600_000, H4: 14_400_000, D1: 86_400_000,
};
const zonedTime = (value: string | null | undefined) => value && /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? Date.parse(value) : NaN;

export function horizonResearch(evidence: TimeframeEvidence[], observedAt: string | null | undefined, current: boolean): HorizonResearch[] {
  const observedMs = zonedTime(observedAt);
  return profiles.map(({ id, frames }) => {
    const rows = frames.map((name) => evidence.filter((item) => item.timeframe === name));
    const unavailableFrames = frames.filter((name, index) => {
      const items = rows[index];
      const item = items[0];
      if (!current || !Number.isFinite(observedMs) || items.length !== 1 || !item) return true;
      const closedMs = zonedTime(item.source_timestamp_utc);
      return item.data_status !== "LIVE" || item.structure === "UNAVAILABLE"
        || item.completed_candles < item.required_completed_candles
        || item.reason_codes.includes("PRIOR_BROKER_SESSION_CONTEXT")
        || !Number.isFinite(closedMs) || closedMs > observedMs
        || observedMs - closedMs > durationMs[name] + 60_000;
    });
    const structures = rows.map((items) => items[0]?.structure);
    const state = unavailableFrames.length ? "UNAVAILABLE"
      : structures.every((value) => value === "UPWARD_STRUCTURE") ? "BULLISH"
      : structures.every((value) => value === "DOWNWARD_STRUCTURE") ? "BEARISH" : "MIXED";
    return { id, frames, state, unavailableFrames };
  });
}
