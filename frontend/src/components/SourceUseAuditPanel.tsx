import type { SourceUseAudit } from "../types/intelligence";

export function SourceUseAuditPanel({ data }: { data?: SourceUseAudit }) {
  return <details className="reference-context" aria-label="Source contribution evidence">
    <summary>Source contribution evidence · Not established</summary>
    <p>Not an ablation or profitability result. Source availability alone cannot establish better predictions, independence or a win probability.</p>
    {!data || data.state === "NO_RECORDED_SOURCE_LEDGER" ? <p>No recorded source ledger yet. Current source caches are not backfilled into old decisions. Collect prospective captures before evaluating contribution.</p>
      : <><p>{data.captured_decisions} captured decisions · advisory context only. Incremental prediction skill: Not established.</p>
        <ul>{data.source_rows.map(row => <li key={row.source}><span>{row.source.replaceAll("_", " ")}<small>Upstream: {row.upstream_origin ?? "Unverified"}</small></span><strong>{row.ready_decisions}/{row.recorded_decisions} captured reviews</strong></li>)}</ul></>}
    <small>Chronological, cost-aware source-by-source experiments and forward outcomes are still required. This panel does not promote a model or relax a gate.</small>
  </details>;
}
