interface TraceableSnapshot {
  observed_at_utc: string;
  decision_trace?: { decision_id: string; evaluated_at_utc: string } | null;
  bots: Array<{ decision_id?: string | null }>;
  live_research_watch: { decision_id?: string | null } | null;
}

export function isDecisionAligned(snapshot: TraceableSnapshot): boolean {
  const trace = snapshot.decision_trace;
  if (!trace) return true; // Older responses have no trace claim to validate.
  return Boolean(trace.decision_id)
    && Date.parse(trace.evaluated_at_utc) === Date.parse(snapshot.observed_at_utc)
    && snapshot.bots.every((bot) => bot.decision_id === trace.decision_id)
    && snapshot.live_research_watch?.decision_id === trace.decision_id;
}
