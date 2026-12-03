import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import type { KeepAwakeStatus } from "../types/api";
import "../styles/monitoring-power.css";

const labels: Record<KeepAwakeStatus["state"], string> = {
  OFF: "Protection off", PENDING: "Applying preference…", ACTIVE: "Idle sleep protection active",
  RESEARCH_INACTIVE: "Waiting for research to run", ON_BATTERY: "Suspended on battery",
  POWER_UNKNOWN: "Power source unverified", UNSUPPORTED: "Windows required",
  ERROR: "Protection unavailable", STOPPED: "Protection worker stopped",
};

export function MonitoringPower({ active, operatorToken }: { active: boolean; operatorToken: string }) {
  const [status, setStatus] = useState<KeepAwakeStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  const action = useRef<AbortController | null>(null);
  const load = useCallback(async () => {
    if (request.current || action.current) return;
    const next = new AbortController(); request.current = next;
    try {
      const value = await api.power(next.signal);
      if (!next.signal.aborted) { setStatus(value); setError(null); }
    } catch (cause) {
      if (!next.signal.aborted) setError(cause instanceof Error ? cause.message : "POWER_STATUS_UNAVAILABLE");
    } finally { if (request.current === next) request.current = null; }
  }, []);
  useEffect(() => {
    if (!active) return;
    void load();
    const interval = window.setInterval(() => void load(), 5_000);
    return () => {
      clearInterval(interval); request.current?.abort(); request.current = null;
      action.current?.abort(); action.current = null; setBusy(false);
    };
  }, [active, load]);

  async function change(enabled: boolean) {
    if (action.current) return;
    request.current?.abort(); request.current = null;
    const previous = status;
    if (previous) setStatus({ ...previous, enabled, state: "PENDING" });
    const next = new AbortController(); action.current = next; setBusy(true);
    try {
      const value = await api.setPowerEnabled(enabled, operatorToken, next.signal);
      if (!next.signal.aborted) { setStatus(value); setError(null); }
    } catch (cause) {
      if (!next.signal.aborted) {
        setStatus(previous);
        setError(cause instanceof Error ? cause.message : "POWER_CONTROL_FAILED");
      }
    } finally {
      if (action.current === next) { action.current = null; setBusy(false); }
    }
  }

  if (!active) return null;
  return <section className="monitoring-power" aria-label="Monitoring power protection">
    <div className="monitoring-power-heading"><strong>Stay available for signals</strong><span role="status">{error ? "Power status unverified" : status ? labels[status.state] : "Checking power status…"}</span></div>
    <label className="monitoring-power-toggle"><input type="checkbox" checked={status?.enabled ?? false}
      disabled={!status || !operatorToken.trim() || busy || (!status.supported && !status.enabled)}
      onChange={(event) => void change(event.target.checked)} />Keep PC awake while monitoring</label>
    <p>Plugged-in only, while research is running. The display may turn off. This does not override lid/manual sleep or change your power plan. No signals can be monitored while the PC is asleep.</p>
    {!operatorToken.trim() && <small>Enter the local operator token below to change this optional setting. Default: off.</small>}
    {(error || status?.error) && <p role="alert" className="module-error">{error ?? status?.error} <button type="button" onClick={() => void load()}>Retry status</button></p>}
  </section>;
}
