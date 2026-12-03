import { useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import type { SignalHistoryEntry, SignalLevelOutcome, SignalLifetime } from "../types/api";

const labels: Record<SignalLevelOutcome["state"], string> = {
  UNAVAILABLE: "Unavailable", TRACKING: "Tracking", TP1_TOUCHED: "TP1 observed", TP2_TOUCHED: "TP2 observed",
  SL_TOUCHED: "SL first observed", TP1_THEN_SL: "TP1 then SL", AMBIGUOUS: "Order uncertain",
  HORIZON_ENDED: "No threshold observed", DATA_GAP: "Incomplete price history", AWAITING_DATA: "Awaiting bars",
};
const windows = { 15: "15 minutes", 60: "1 hour", 240: "4 hours", 1440: "24 hours" };

export function LifetimeFollowupResults({ data }: { data: SignalLifetime }) {
  const context = data.case_context;
  return <div className="lifetime-followup-results">
    <p>Review: {data.review.state.toLowerCase()} · Invalidation not tracked · Duration estimate not established</p>
    <ul>{data.followups.map(({ horizon_minutes, outcome }) => <li key={horizon_minutes}>
      <strong>{windows[horizon_minutes]}</strong><span>{labels[outcome.state]}</span>
      <small>{outcome.observed_bars}/{outcome.expected_bars} completed {outcome.timeframe} bars</small>
    </li>)}</ul>
    <p>Windows start at the source candle close. Partial publication bars are excluded. Not a fill or P&amp;L; ambiguous or missing bars remain unresolved.</p>
    {context ? <p>Recorded context: {context.session_regime?.session_label?.replaceAll("_", " ") ?? "session unavailable"} · {context.session_regime?.volatility_regime?.replaceAll("_", " ") ?? "volatility unavailable"} · spread {context.quote?.spread_points ?? "unavailable"} points · {context.event_risk_state?.replaceAll("_", " ") ?? "news risk unavailable"}.</p>
      : <p>Decision-time context was not recorded for this older signal.</p>}
  </div>;
}

export function LifetimeFollowup({ entry }: { entry: SignalHistoryEntry }) {
  const [data, setData] = useState<SignalLifetime | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => pending.current?.abort(), []);
  async function load() {
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setLoading(true); setError(null);
    try {
      const result = await api.signalLifetime(entry.signal_id, controller.signal);
      if (result.signal_id !== entry.signal_id || result.broker_server !== entry.broker_server || result.symbol !== entry.symbol) throw new Error("SOURCE_CHANGED");
      if (!controller.signal.aborted) setData(result);
    } catch {
      if (!controller.signal.aborted) { setData(null); setError("Follow-up unavailable. Check the selected source or restart the workstation after an update, then retry."); }
    } finally { if (!controller.signal.aborted) setLoading(false); }
  }
  return <section className="lifetime-followup" aria-label="Longer signal follow-up">
    <h3>Longer follow-up</h3>
    <button type="button" onClick={() => void load()} disabled={loading}>{loading ? "Loading…" : data ? "Refresh follow-up" : "Load follow-up"}</button>
    {error && <p role="alert">{error}</p>}
    {data && <LifetimeFollowupResults data={data} />}
  </section>;
}
