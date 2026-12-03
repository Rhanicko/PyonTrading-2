import type { SignalHistory } from "../types/api";

type ActiveSource = { broker_server: string | null; configured_symbol: string | null };

/** Keep late AJAX responses from replacing newer outcomes or another source. */
export function mergeSignalHistory(current: SignalHistory | null, next: SignalHistory, active: ActiveSource | null): SignalHistory | null {
  if (!active?.broker_server || !active.configured_symbol || next.broker_server !== active.broker_server
    || next.symbol !== active.configured_symbol || !Number.isFinite(Date.parse(next.observed_at_utc))) return current;
  const sameSource = current?.broker_server === next.broker_server && current?.symbol === next.symbol;
  return sameSource && Date.parse(current.observed_at_utc) > Date.parse(next.observed_at_utc) ? current : next;
}
