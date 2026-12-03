import type { ReferenceContext } from "../types/intelligence";

const labels: Record<string, string> = { BOTH_RISING: "Both rising", BOTH_FALLING: "Both falling", DIVERGENT_OR_FLAT: "Divergent or flat" };

export function ReferenceContextPanel({ data }: { data?: ReferenceContext | null }) {
  const comparison = data?.state === "REFERENCE_ONLY" ? data.comparison : null;
  return <details className="reference-context" aria-label="Cached macro reference review">
    <summary>USD / real-yield backdrop · {data?.state === "REFERENCE_ONLY" ? "lagged reference" : "not established"}</summary>
    <p>Published macro context, not a signal confirmation or a win probability. Broad trade-weighted USD is not DXY.</p>
    {comparison ? <>
      <strong>{labels[data!.channel_state] ?? "Unclassified"}</strong>
      <p>{comparison.periods.join(" → ")} · latest matched observation {comparison.period_age_days} days old.</p>
      <div className="intelligence-columns"><p>Broad USD change: {comparison.dollar_change_percent.toFixed(2)}%</p><p>10-year real-yield change: {comparison.real_yield_change_basis_points.toFixed(2)} bps</p></div>
      {data!.reason_codes.includes("COMMON_PERIOD_OLDER_THAN_LATEST_SOURCE") && <p>The shared date is older than one source&apos;s latest value. No forward filling or synchronized live-market confirmation is assumed.</p>}
    </> : <p>No usable matched-period assessment. Missing, stale or invalid references cannot supply a directional confirmation.</p>}
    <ul>{data?.sources.map((source) => <li key={source.source}><span>{source.source.replaceAll("_", " ")} · {source.state.toLowerCase()}{source.state !== "READY" && Boolean(source.reason_codes?.length) && <small>{source.reason_codes!.join(" · ").replaceAll("_", " ")}</small>}</span>{source.source_url && <a href={source.source_url} target="_blank" rel="noreferrer">Source ↗</a>}</li>)}</ul>
    <small>Daily observations may be released later and revised. A common date does not establish an independent vote, causation or predictive skill.</small>
  </details>;
}
