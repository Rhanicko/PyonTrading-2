import type { SourceCapabilities, SourceCapability } from "../types/api";
import { pht } from "../services/format";

function SourceList({ items }: { items: SourceCapability[] }) {
  return <ul className="source-capability-list">{items.map((item) => {
    const optional = item.requirement === "OPTIONAL";
    const label = optional && item.data_status === "NOT_CONFIGURED" ? "Not configured"
      : optional && item.state === "ACTION_REQUIRED" ? "Check optional source"
      : item.state.replaceAll("_", " ");
    return <li key={item.source_id}>
      <strong>{item.label}</strong>
      <span className={`source-state ${item.state.toLowerCase()}`}>{label}</span>
      <small>{item.provider.replaceAll("_", " ")}{item.source_category !== "UNAVAILABLE" ? ` · ${item.source_category.replaceAll("_", " ")}` : ""} · {item.data_status.replaceAll("_", " ")}</small>
      <p>{item.summary}</p>
      {item.state !== "READY" && <small className="source-setup-hint">{item.setup_hint}</small>}
    </li>;
  })}</ul>;
}

export function SourceCapabilitiesPanel({ snapshot, checking, error, onCheck, hidden }: {
  snapshot: SourceCapabilities | null; checking: boolean; error: string | null;
  onCheck: () => void; hidden: boolean;
}) {
  const required = snapshot?.capabilities.filter((item) => item.requirement === "REQUIRED") ?? [];
  const supporting = snapshot?.capabilities.filter((item) => item.requirement === "SUPPORTING") ?? [];
  const optional = snapshot?.capabilities.filter((item) => item.requirement === "OPTIONAL") ?? [];
  const available = required.filter((item) => item.state === "READY").length;
  const archive = snapshot?.archives.find((item) => item.timeframe === "M5");
  const archiveFailed = snapshot?.reason_codes.some((code) => code.startsWith("ARCHIVE_CAPABILITY_CHECK_FAILED"));
  return <article className="panel lower-card source-setup-card" hidden={hidden} aria-busy={checking}>
    <span className="eyebrow">SOURCE HEALTH</span>
    <div className="backtest-heading"><h2>Required & optional sources</h2><button type="button" className="analyze-button" onClick={onCheck} disabled={checking}>{checking ? "Checking…" : "Check sources"}</button></div>
    <p>Source availability, not signal approval. The analyst pipeline still checks timeframe alignment, risk and publication evidence.</p>
    {error && <p className="settings-feedback error" role="alert">Source check failed: {error}. {snapshot ? "The previous snapshot below may be out of date." : "Use Check sources to retry."}</p>}
    {snapshot ? <>
      <div className="source-check-summary"><strong>{available}/{required.length} required checks available</strong><span>{snapshot.symbol ?? "No symbol"} · {snapshot.broker_server ?? "Broker unverified"}</span><small>Checked {pht(snapshot.observed_at_utc)} PHT · refreshes every 30s while this page is open</small></div>
      <section aria-label="Required sources"><h3>Required sources</h3><SourceList items={required} /></section>
      {supporting.length > 0 && <section aria-label="Supporting analysis"><h3>Supporting analysis</h3><SourceList items={supporting} /></section>}
      <details className="optional-sources"><summary>Optional research sources <span>{optional.length} extensions</span></summary>
        <section aria-label="Optional source diagnostics"><p>These do not replace the required sources. Missing depth or context does not by itself block the core price-analysis rules; dependent research remains unavailable.</p><SourceList items={optional} /></section>
      </details>
      <details className="source-archive-details"><summary>Historical archive <span>{archiveFailed ? "Coverage unavailable" : archive ? `${archive.completed_candles.toLocaleString()} M5 bars` : "No M5 archive"}</span></summary>
        {archiveFailed && <p className="settings-feedback error" role="alert">Archive coverage could not be checked. This is not proof that no history exists. Retry the source check.</p>}
        <p>{archive ? `${archive.broker_server ?? "Broker unverified"} · ${archive.completed_candles.toLocaleString()} completed M5 bars. ${archive.readiness === "WALK_FORWARD_READY" ? "Enough count and time span to attempt a walk-forward test—not evidence of profitable signals or complete history." : "Still collecting the history needed for chronological testing."}` : "No completed M5 archive is retained for this source."}</p>
        <small>Other timeframe coverage and gaps are checked separately in Monitoring and Validation.</small>
      </details>
    </> : <p>{checking ? "Checking the local terminal and configured public sources…" : "Verify research sources with Check sources. No credentials are requested."}</p>}
  </article>;
}
