import type { FundingContext } from "../types/intelligence";

export function FundingContextPanel({ data }: { data?: FundingContext | null }) {
  const valid = data?.state === "REFERENCE_ONLY" && [data.sofr_percent, data.effr_percent, data.spread_basis_points]
    .every(value => typeof value === "number" && Number.isFinite(value));
  const priorValid = data?.previous_effective_date && [data.sofr_change_basis_points, data.effr_change_basis_points]
    .every(value => typeof value === "number" && Number.isFinite(value));
  return <details className="reference-context" aria-label="Current funding reference">
    <summary>SOFR / EFFR funding · {valid ? data!.effective_date : "not established"}</summary>
    <p>Dated overnight reference rates, not a Treasury yield or signal confirmation. Current cache is separate from recorded decision evidence.</p>
    {valid ? <><dl className="intelligence-funnel">
      <div><dt>SOFR</dt><dd>{data!.sofr_percent!.toFixed(2)}%</dd></div>
      <div><dt>EFFR</dt><dd>{data!.effr_percent!.toFixed(2)}%</dd></div>
      <div><dt>SOFR − EFFR</dt><dd>{data!.spread_basis_points!.toFixed(2)} bps</dd></div>
    </dl><p>Effective {data!.effective_date}{priorValid ? ` · Changes since ${data!.previous_effective_date}: SOFR ${data!.sofr_change_basis_points!.toFixed(2)} bps, EFFR ${data!.effr_change_basis_points!.toFixed(2)} bps` : " · Prior changes unavailable"}.</p>
    {data!.reason_codes.includes("COMMON_DATE_OLDER_THAN_LATEST_SOURCE") && <p>The matched effective date is older than one source&apos;s latest record. No dates are forward-filled.</p>}</>
      : <p>No current matched-date funding assessment. Missing, delayed or inconsistent references do not produce a spread.</p>}
    <ul>{data?.sources.map(source => <li key={source.source}>{source.source.replaceAll("_", " ")} · {source.state.toLowerCase()}
      {source.source_url?.startsWith("https://markets.newyorkfed.org/") && <> · <a href={source.source_url} target="_blank" rel="noreferrer">Source ↗</a></>}</li>)}</ul>
    <small>{data?.attribution ?? "Federal Reserve Bank of New York reference data."} <a href="https://www.newyorkfed.org/privacy/termsofuse" target="_blank" rel="noreferrer">Terms of use</a> · Spread and changes calculated by PyonTrading; not a New York Fed forecast.</small>
    <p><small>{data?.reference_rate_disclaimer ?? "The SOFR and EFFR data are subject to the Terms of Use posted at newyorkfed.org. The New York Fed is not responsible for publication of the SOFR and EFFR data by PyonTrading, does not endorse any particular republication, and has no liability for your use."} PyonTrading is not affiliated with the New York Fed. The New York Fed does not sanction, endorse, or recommend any products or services offered by PyonTrading.</small></p>
  </details>;
}
