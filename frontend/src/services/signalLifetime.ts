import type { SignalLevelOutcome } from "../types/api";

interface ThresholdWindow {
  barrier: "TP1" | "SL";
  earliestSeconds: number;
  latestSeconds: number;
  excludedPrefixSeconds: number;
}

const zonedTime = (value: string | null | undefined) => value && /(?:Z|[+-]\d{2}:\d{2})$/i.test(value) ? Date.parse(value) : NaN;

export function firstThresholdWindow(publishedAt: string, outcome: SignalLevelOutcome | null | undefined): ThresholdWindow | null {
  if (!outcome || outcome.coverage_state !== "COMPLETE" || outcome.expected_bars <= 0
    || outcome.observed_bars !== outcome.expected_bars || outcome.state === "AMBIGUOUS"
    || outcome.state === "DATA_GAP" || !["TP1", "SL"].includes(outcome.first_barrier)
    || !Number.isFinite(outcome.excluded_prefix_seconds) || outcome.excluded_prefix_seconds < 0) return null;
  const barrier = outcome.first_barrier as "TP1" | "SL";
  const published = zonedTime(publishedAt);
  const at = zonedTime(barrier === "TP1" ? outcome.tp1_touched_at_utc : outcome.stop_touched_at_utc);
  const through = zonedTime(outcome.observed_through_utc);
  const end = zonedTime(outcome.tracking_end_utc);
  const otherValue = barrier === "TP1" ? outcome.stop_touched_at_utc : outcome.tp1_touched_at_utc;
  const other = otherValue ? zonedTime(otherValue) : null;
  const barSeconds = outcome.timeframe === "M1" ? 60 : outcome.timeframe === "M5" ? 300 : 0;
  const stateMatches = barrier === "TP1" ? ["TP1_TOUCHED", "TP2_TOUCHED", "TP1_THEN_SL"].includes(outcome.state)
    : outcome.state === "SL_TOUCHED";
  if (![published, at, through, end].every(Number.isFinite) || !barSeconds || !stateMatches
    || outcome.excluded_prefix_seconds >= barSeconds || at <= published || at > through || at > end
    || (other !== null && (!Number.isFinite(other) || other <= at))) return null;
  return { barrier, earliestSeconds: Math.max(0, (at - published) / 1000 - barSeconds),
    latestSeconds: (at - published) / 1000, excludedPrefixSeconds: outcome.excluded_prefix_seconds };
}
