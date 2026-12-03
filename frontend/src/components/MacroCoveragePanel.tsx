import { pht } from "../services/format";
import type { CachedReferenceSource } from "../types/intelligence";

const names: Record<string, string> = {
  BLS_REVIEWED_MONTHLY_SERIES: "BLS inflation & employment", CENSUS_ADVANCE_RETAIL: "Census advance retail",
  CENSUS_ADVANCE_DURABLES: "Census advance durable goods", FRED_ALFRED: "FRED / ALFRED",
  BEA_NIPA_GDP: "BEA GDP", CENSUS_RESIDENTIAL_CONSTRUCTION: "Census housing",
  EIA_WEEKLY_CRUDE_STOCKS: "EIA weekly crude stocks",
  CLEVELAND_FED_INFLATION_NOWCAST: "Cleveland Fed inflation nowcast",
};
const states = { READY: "Cache available", DELAYED: "Delayed", UNAVAILABLE: "Unavailable", NOT_CONFIGURED: "Not configured" };
const readable = (text: string) => text.replaceAll("_", " ").toLowerCase();
function sourceLink(value: string) {
  try { const url = new URL(value); return url.protocol === "https:" && !url.username && !url.password; }
  catch { return false; }
}

export function MacroCoveragePanel({ sources = [] }: { sources?: CachedReferenceSource[] }) {
  return <details className="reference-context macro-coverage" aria-label="Current official source coverage">
    <summary>Current official source coverage · {sources.filter(source => source.state === "READY").length}/{sources.length} cached</summary>
    <p>Current source cache, not historical decision evidence. No votes or confidence scores come from this coverage count. Daily/monthly values are not live prices or original release vintages.</p>
    {!sources.length ? <p>Waiting for source snapshots.</p> : <ul>{sources.map(source => {
      const latest = new Map<string, CachedReferenceSource["observations"][number]>();
      for (const row of source.observations) {
        if (Number.isFinite(row.value) && (!latest.has(row.series_id) || row.period > latest.get(row.series_id)!.period)) latest.set(row.series_id, row);
      }
      return <li key={source.source}><details><summary>{names[source.source] ?? source.source.replaceAll("_", " ")} · {states[source.state]}</summary>
        <p>{source.retrieved_at_utc ? `Checked ${pht(source.retrieved_at_utc)} PHT` : "Not retrieved"}{sourceLink(source.documentation_url ?? source.source_url) && <> · <a href={source.documentation_url ?? source.source_url} target="_blank" rel="noreferrer">Source contract ↗</a></>}{sourceLink(source.terms_url ?? "") && <> · <a href={source.terms_url} target="_blank" rel="noreferrer">Terms</a></>}</p>
        {source.source === "CLEVELAND_FED_INFLATION_NOWCAST" && <p>{source.attribution ?? "Cleveland Fed current-period model estimate. Not market consensus or an official actual; not a gold-direction forecast and not a signal vote."} Credited, noncommercial personal/educational research use; prospective archive starts at first local observation.</p>}
        {source.state === "DELAYED" && <strong>Last known values — not current confirmations.</strong>}
        {!latest.size ? <p>No usable values. {source.reason_codes.map(readable).join(" · ")}</p> : <dl className="macro-coverage-values">{[...latest.values()].slice(0, 12).map(row => <div key={row.series_id}>
          <dt>{row.label}<small>{row.period} · {readable(row.units)}</small></dt><dd>{row.value.toLocaleString("en-US", { maximumFractionDigits: 6 })}</dd>
        </div>)}</dl>}
      </details></li>;
    })}</ul>}
  </details>;
}
