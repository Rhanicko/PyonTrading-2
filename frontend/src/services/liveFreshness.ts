import type { ResearchSignalProof } from "../types/api";
import { pht } from "./format";

type QuoteFreshness = { data_status: string; observed_at_utc: string | null; tick_age_seconds: number | null };
export type QuoteBuffer<T> = { latest: T | null; previous: T | null };

export function isQuoteFresh(quote: QuoteFreshness | null, nowMs: number): boolean {
  if (!quote || quote.data_status !== "LIVE" || quote.tick_age_seconds === null
    || !Number.isFinite(quote.tick_age_seconds) || quote.tick_age_seconds < -2 || quote.tick_age_seconds > 5) return false;
  const observedMs = Date.parse(quote.observed_at_utc ?? "");
  const ageMs = nowMs - observedMs;
  const currentTickAge = quote.tick_age_seconds + Math.max(0, ageMs / 1_000);
  // A signed age was measured at observation time. A small future tick must
  // mature before use; it must not remain invalid after the local clock catches up.
  return Number.isFinite(ageMs) && ageMs >= -2_000 && ageMs <= 6_000
    && currentTickAge >= 0 && currentTickAge <= 5;
}

export function receiveQuote<T extends QuoteFreshness>(buffer: QuoteBuffer<T>, next: T, nowMs: number): QuoteBuffer<T> {
  if (buffer.latest && Date.parse(buffer.latest.observed_at_utc ?? "") > Date.parse(next.observed_at_utc ?? "")) return buffer;
  return { latest: next, previous: next.data_status !== "LIVE" ? null : isQuoteFresh(buffer.latest, nowMs) ? buffer.latest : buffer.previous };
}

export function selectCurrentQuote<T extends QuoteFreshness & { symbol: string | null }>(buffer: QuoteBuffer<T>, nowMs: number): T | null {
  const latest = buffer.latest;
  if (!latest || isQuoteFresh(latest, nowMs)) return latest;
  const ageMs = nowMs - Date.parse(latest.observed_at_utc ?? "");
  const measuredAge = latest.tick_age_seconds;
  const brieflyFuture = latest.data_status === "LIVE" && measuredAge !== null && Number.isFinite(measuredAge)
    && measuredAge >= -2 && measuredAge < 0 && ageMs >= -2_000 && ageMs <= 6_000
    && measuredAge + Math.max(0, ageMs / 1_000) < 0;
  // This is not a stale/source-error fallback. Only a still-fresh, same-source
  // previous observation may bridge the subsecond maturity wait.
  return brieflyFuture && buffer.previous?.symbol === latest.symbol && isQuoteFresh(buffer.previous, nowMs)
    ? buffer.previous : latest;
}

export function isWatchCurrent(expiresAtUtc: string | null, nowMs: number): boolean {
  const expiresMs = Date.parse(expiresAtUtc ?? "");
  return Number.isFinite(expiresMs) && nowMs < expiresMs;
}

export function isResearchFresh(observedAtUtc: string | null | undefined, nowMs: number): boolean {
  const ageMs = nowMs - Date.parse(observedAtUtc ?? "");
  return Number.isFinite(ageMs) && ageMs >= -2_000 && ageMs <= 15_000;
}

export function marketFeedNotice(quote: (QuoteFreshness & { reason_codes?: string[]; source_timestamp_utc?: string | null }) | null, nowMs: number): string | null {
  if (!quote) return null;
  if (quote.reason_codes?.includes("BROKER_CLOCK_CALIBRATION_PENDING")) return "Verifying the MT5 broker clock. Waiting for advancing broker ticks; this can continue while the market is closed. Retrying automatically. Recorded history only; live prices and signals are withheld.";
  if (quote.data_status === "SOURCE_ERROR") return "MT5 data could not be verified. Live prices and signals are withheld.";
  if (quote.data_status === "MARKET_CLOSED") return "Market closed · showing recorded candles, not live prices or a new signal.";
  const inactive = quote.data_status === "STALE" || quote.data_status === "DELAYED" || (quote.data_status === "LIVE" && !isQuoteFresh(quote, nowMs));
  if (!inactive) return null;
  const timestamp = quote.source_timestamp_utc;
  const lastTick = timestamp && Number.isFinite(Date.parse(timestamp)) ? ` · Last tick ${pht(timestamp)} PHT` : "";
  return `MT5 feed ${quote.data_status === "DELAYED" ? "delayed" : "stale"}${lastTick}. Showing recorded candles, not live prices or a new signal.`;
}

export function marketStatusLabel(status: string, reasons?: string[]): string {
  return status === "SOURCE_ERROR" && reasons?.includes("BROKER_CLOCK_CALIBRATION_PENDING")
    ? "VERIFYING CLOCK" : status.replaceAll("_", " ");
}

export function researchReadiness(proof: ResearchSignalProof | null | undefined, current: boolean, hasLevels: boolean) {
  if (!proof?.checks.length) return { state: "checking", label: "Checking evidence" };
  if (!current) return { state: "unverified", label: "Source verification required" };
  if (hasLevels && proof.publication_state === "ELIGIBLE" && proof.checks.every((check) => check.passed)) {
    return { state: "qualified", label: "Qualified research" };
  }
  return hasLevels ? { state: "scenario", label: "Indicative scenario · not publication qualified" }
    : { state: "pending", label: "Awaiting confirmation" };
}
