import type { LiveResearchWatch, ValidationSummary } from "../types/api";

export function validationSummaryExplanation(summary: Pick<ValidationSummary, "paper_candidates" | "labelled_candidates" | "directional_observations" | "labelled_directional_observations">): string {
  const directional = summary.directional_observations == null || summary.labelled_directional_observations == null
    ? ""
    : `${summary.labelled_directional_observations}/${summary.directional_observations} directional observations have a fixed-horizon label. `;
  return `${directional}${summary.labelled_candidates}/${summary.paper_candidates} recorded paper candidates have a label. Direction labels are not a TP/SL win rate or proof of net profitability.`;
}

/** Explain a failed check from the same frozen review; never reuse success text. */
export function failureExplanation(code: string, watch: LiveResearchWatch | null): string {
  const quality = watch?.data_quality;
  const blocked = watch?.gates.filter((gate) => gate.state !== "PASS").map((gate) => `${gate.label}: ${gate.reason.replaceAll("_", " ")}`).join("; ");
  switch (code) {
    case "CALENDAR_RISK_CHECKED": {
      const state = watch?.event_risk_state?.replaceAll("_", " ").toLowerCase() ?? "unverified calendar";
      return `${state.charAt(0).toUpperCase()}${state.slice(1)}. Wait for the event window to clear and a fresh calendar review; entry is not confirmed.`;
    }
    case "DATA_QUALITY_CLEAR": return quality?.status === "CLEAR" && quality.candle_gap_count === 0 && quality.spread_state === "NORMAL"
      ? "Data-quality proof is not satisfied despite a CLEAR summary. Refresh to obtain a consistent decision snapshot."
      : quality
      ? `Data quality is ${quality.status}.${quality.candle_gap_count ? ` Detected ${quality.candle_gap_count} gap${quality.candle_gap_count === 1 ? "" : "s"} in completed M5 candles.` : ""}${quality.spread_state !== "NORMAL" ? ` Spread state: ${quality.spread_state.replaceAll("_", " ")}.` : ""}`
      : "Data integrity has not been verified.";
    case "CENTRAL_RISK_GATE": return blocked || "Central risk checks have not cleared. A risk veto is an evaluated result, not a stopped worker.";
    case "RULE_AGREEMENT_NO_OPPOSITION": return "Fewer than two core rules agree, or an opposing vote remains. Wait for a new completed-candle review.";
    case "TOP_DOWN_CONFIRMATION": return "Required D1/H4 bias, H1 direction, M15 setup, M5 trigger or risk confirmation is incomplete. Optional M1 timing cannot override it.";
    case "COMPLETED_CLOSE_TRIGGER": return "The completed M5 close has not confirmed the required 20-close break. Direction alone is not an entry.";
    case "SOURCE_BACKED_LEVELS": return "Fresh quote, completed M5 ATR and required confirmation are not all available for this review.";
    case "SPREAD_BUFFER_WITHIN_ATR": return "Spread is unavailable, inconsistent with bid/ask, or too large relative to the completed M5 ATR.";
    default: return `${code.replaceAll("_", " ")}: requirement not satisfied at this review.`;
  }
}
