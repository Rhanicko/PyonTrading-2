import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import type { HorizonExperiment, IntelligenceLab as LabData, PolicyAudit, ReplayResult } from "../types/intelligence";
import { pht } from "../services/format";
import "../styles/intelligence-lab.css";
import { ShadowResearchWorkbench } from "./ShadowResearchWorkbench";
import { ReferenceContextPanel } from "./ReferenceContextPanel";
import { FundingContextPanel } from "./FundingContextPanel";
import { MacroCoveragePanel } from "./MacroCoveragePanel";
import { SourceUseAuditPanel } from "./SourceUseAuditPanel";
import { DurationDiagnostics } from "./DurationDiagnostics";

interface Props { active: boolean; broker: string | null; symbol: string | null; operatorToken: string; onTokenChange: (value: string) => void; referenceContext?: import("../types/intelligence").ReferenceContext | null; fundingContext?: import("../types/intelligence").FundingContext | null; currentSources?: import("../types/intelligence").CachedReferenceSource[]; }
const readable = (text: string) => text.replaceAll("_", " ").toLowerCase();

export function IntelligenceLab({ active, broker, symbol, operatorToken, onTokenChange, referenceContext, fundingContext, currentSources }: Props) {
  const [data, setData] = useState<LabData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [action, setAction] = useState<string | null>(null);
  const [replay, setReplay] = useState<ReplayResult | null>(null);
  const [outcomes, setOutcomes] = useState<HorizonExperiment | null>(null);
  const [policyAudit, setPolicyAudit] = useState<PolicyAudit | null>(null);
  const [extraCost, setExtraCost] = useState(10);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const controller = useRef<AbortController | null>(null);
  const actionController = useRef<AbortController | null>(null);
  const load = useCallback(async () => {
    if (controller.current) return;
    const next = new AbortController();
    controller.current = next; setBusy(true);
    try {
      const result = await api.intelligence(next.signal);
      if (next.signal.aborted) return;
      if (result.broker_server !== broker || result.symbol !== symbol) throw new Error("BROKER_SOURCE_CHANGED_REFRESH_CONNECTION");
      if (!result.funnel || !Array.isArray(result.source_contracts)) throw new Error("INTELLIGENCE_RESPONSE_INVALID");
      setData(result); setError(null);
    } catch (cause) {
      if (!next.signal.aborted) setError(cause instanceof Error ? cause.message : "INTELLIGENCE_REFRESH_FAILED");
    } finally {
      if (controller.current === next) { controller.current = null; setBusy(false); }
    }
  }, [broker, symbol]);

  useEffect(() => {
    if (!active) return;
    void load();
    const timer = window.setInterval(() => void load(), 15_000);
    return () => {
      clearInterval(timer); controller.current?.abort(); controller.current = null;
      actionController.current?.abort(); actionController.current = null;
      setBusy(false); setAction(null);
    };
  }, [active, load]);

  async function run(kind: "replay" | "horizons" | "reserve" | "policy") {
    if (actionController.current) return;
    const next = new AbortController(); actionController.current = next;
    setAction(kind); setError(null);
    try {
      if (kind === "replay" && data?.latest_record_id) setReplay(await api.intelligenceReplay(data.latest_record_id, next.signal));
      if (kind === "horizons") setOutcomes(await api.intelligenceHorizons(operatorToken, next.signal));
      if (kind === "policy") setPolicyAudit(await api.intelligencePolicyAudit(extraCost, operatorToken, next.signal));
      if (kind === "reserve") {
        await api.freezeForwardWindow(new Date(start).toISOString(), new Date(end).toISOString(), operatorToken, next.signal);
        if (!next.signal.aborted) await load();
      }
    } catch (cause) {
      if (!next.signal.aborted) setError(cause instanceof Error ? cause.message : "INTELLIGENCE_ACTION_FAILED");
    } finally {
      if (actionController.current === next) { actionController.current = null; setAction(null); }
    }
  }

  if (!active) return null;
  return <section className="panel intelligence-lab" aria-label="Research intelligence lab">
    <header><div><span className="eyebrow">RECORDED POLICY · {symbol ?? "NO SYMBOL"}</span><h2>Research intelligence lab</h2></div>
      <button type="button" onClick={() => void load()} disabled={busy}>{busy ? "Refreshing…" : "Refresh lab"}</button></header>
    {error && <p className="module-error" role="alert">{error}. Last successful evidence, if shown, is historical.</p>}
    <ReferenceContextPanel data={referenceContext} />
    <FundingContextPanel data={fundingContext} />
    <MacroCoveragePanel sources={currentSources} />
    {!data ? <p>{busy ? "Loading recorded decisions…" : "No diagnostics loaded. Refresh to retry."}</p> : <>
      <p>{broker ?? "Broker identity unavailable"} · {data.funnel.evaluated} evaluated · {data.policy_version}</p>
      {data.monitoring?.state === "STALE_REVIEWS" && <p className="intelligence-boundary" role="status" aria-label="Latest review overdue">
        No recent recorded review: {Math.floor((data.monitoring.latest_review_age_seconds ?? 0) / 60)} minutes since the last decision. Worker uptime does not prove continuous analysis. Check Monitoring and source freshness; the cause is not inferred.
      </p>}
      {data.monitoring?.gaps[0] && <p className="intelligence-boundary" role="status" aria-label="Monitoring coverage warning">
        Review gap recorded: {Math.floor(data.monitoring.longest_gap_seconds / 3600)}h {Math.floor(data.monitoring.longest_gap_seconds % 3600 / 60)}m. No continuous live signal coverage can be assumed for that gap.
        <small>{new Date(data.monitoring.gaps[0].after_review_utc).toLocaleString("en-GB", { timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short" })} → {new Date(data.monitoring.gaps[0].before_review_utc).toLocaleString("en-GB", { timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short" })} PHT. Gaps may include closed sessions, pauses or offline time; the cause is not inferred. See Monitoring for optional idle-sleep protection.</small>
      </p>}
      <dl className="intelligence-funnel">{(["candidates", "confirmed", "eligible", "published"] as const).map((key) => <div key={key}><dt>{key === "confirmed" ? "Top-down confirmed" : key}</dt><dd>{data.funnel[key]}</dd></div>)}</dl>
      {(data.funnel.publication_anomalies ?? 0) > 0 && <p className="module-error" role="alert">Publication consistency requires investigation: {data.funnel.publication_anomalies} recorded publications lack matching eligibility evidence.</p>}
      <p className="intelligence-boundary">Probability not established · Complete costs unavailable. Coverage and agreement are not win probability.</p>
      <ShadowResearchWorkbench key={`${broker}|${symbol}`} broker={broker} symbol={symbol} operatorToken={operatorToken} onTokenChange={onTokenChange} />
      <div className="intelligence-actions"><button type="button" disabled={!data.latest_record_id || Boolean(action)} onClick={() => void run("replay")}>{action === "replay" ? "Verifying…" : "Verify latest replay"}</button>
        <small>Last recorded review: {data.decision_as_of_utc ? `${pht(data.decision_as_of_utc)} PHT` : "No new-format records yet"}. Audit refresh: 15s.</small></div>
      {replay && <p role="status">Replay: <strong>{replay.state}</strong>{replay.reason ? ` · ${replay.reason}` : " · Same recorded inputs, not broker fills or a profit test."}{replay.different_fields?.length ? ` Different: ${replay.different_fields.join(", ")}` : ""}</p>}
      <div className="intelligence-columns"><section><h3>Publication bottlenecks</h3>
        <p>Sole blocker counts are offline availability diagnostics—not approval to remove a safeguard.</p>
        <ul>{data.funnel.blockers.slice(0, 8).map((item) => <li key={item.code}><span>{readable(item.code)}</span><strong>{item.failed} failed · {item.sole_blocker} sole</strong></li>)}</ul>
        {!data.funnel.blockers.length && <p>No failed checks recorded in this sample.</p>}
      </section><section><h3>Shared evidence, not independent votes</h3><ul>{data.funnel.vote_dependence.map((item) => <li key={item.strategies.join("|")}><span>{item.strategies.map(readable).join(" + ")}</span><strong>{item.agreements}/{item.joint_directional_observations} agree</strong></li>)}</ul>
        {!data.funnel.vote_dependence.length && <p>Not enough joint directional observations.</p>}
      </section></div>
      <SourceUseAuditPanel data={data.source_usage} />
      <details><summary>Source contracts and limitations</summary>
        <p>Recorded context, not live prices. Values and status are frozen at the review above. Refresh intervals vary by source; report dates can be older than the download.</p>
        <ul>{data.source_contracts.map((item) => <li key={item.source} className="intelligence-source">
          <div className="intelligence-source-heading"><span><strong>{readable(item.source)}</strong> · <strong>{readable(item.state)}</strong>
            <small>{readable(item.kind)} · {readable(item.cadence)}</small></span>
            {item.url && <a href={item.url} target="_blank" rel="noreferrer">Official source</a>}</div>
          {item.latest_observations?.length ? <dl className="intelligence-source-values">{item.latest_observations.map((observation) => <div key={observation.series_id}>
            <dt>{observation.release_url ? <a href={observation.release_url} target="_blank" rel="noreferrer">{observation.label}</a> : observation.label ?? readable(observation.series_id)}</dt>
            <dd>{observation.units === "RELEASE_NOTICE_NOT_ECONOMIC_ACTUAL" ? "Release notice" : observation.value.toLocaleString("en-US", { maximumFractionDigits: 3 })}{observation.units === "PERCENT_PER_ANNUM" ? "% p.a." : observation.units === "FUTURES_CONTRACTS" ? " contracts" : ""}</dd>
            <small>Period {observation.period}{observation.units !== "PERCENT_PER_ANNUM" && observation.units !== "FUTURES_CONTRACTS" ? ` · ${readable(observation.units)}` : ""}</small>
          </div>)}</dl> : null}
          {item.observation_series_total != null && item.observation_series_total > (item.latest_observations?.length ?? 0) && <small>Showing the {item.latest_observations?.length} most recent of {item.observation_series_total} recorded series/notices.</small>}
          {item.period_age_days != null && <small>Latest report: {item.period_age_days} days old{item.reason_codes?.includes("LATEST_PUBLISHED_PERIOD_OLD") ? " · Outside the reference freshness window" : ""}.</small>}
          {item.retrieved_at_utc && <small>Downloaded {new Date(item.retrieved_at_utc).toLocaleString("en-GB", { timeZone: "Asia/Manila", dateStyle: "medium", timeStyle: "short" })} PHT · Not the original publication time.</small>}
          <small>{readable(item.purpose)}</small>
          {item.upstream_origin && <small>Upstream {readable(item.upstream_origin)} · Consumers: {item.consumer_ids?.join(" · ")} · {item.allowed_horizon ? readable(item.allowed_horizon) : "horizon unverified"}. No additional signal votes.</small>}
        </li>)}</ul>
      </details>
      <details><summary>Outcome experiments and future-period reservation</summary>
        <p>15-minute, 1-hour and 4-hour completed-close outcomes. No assumed fills, live promotion or guaranteed holding period. At most 100 recent scoped decisions per run.</p>
        <small>Uses the research operator token entered in the shadow workbench above. Collection and replay do not require it.</small>
        <section aria-label="Full policy shadow validation"><h3>Full-policy shadow audit</h3>
          <p>Only frozen, fully eligible setups. M1 threshold observations over one hour; overlapping watches count as one exposure. Missing bars remain unresolved. No fills or net-profit claim.</p>
          <label>Hypothetical extra cost per observation (points)<input type="number" min="0" max="10000" step="1" value={extraCost} onChange={(event) => setExtraCost(Number(event.target.value))} /></label>
          <button type="button" disabled={!operatorToken.trim() || Boolean(action) || !Number.isFinite(extraCost) || extraCost < 0 || extraCost > 10000} onClick={() => void run("policy")}>{action === "policy" ? "Auditing frozen policy…" : "Audit full policy & cost stress"}</button>
          {policyAudit && <div role="status"><p>{policyAudit.state} · {policyAudit.eligible} eligible / {policyAudit.exposure_clusters} exposure clusters / {policyAudit.labelled} resolved · {policyAudit.overlap_excluded} overlaps excluded.</p>
            <p>{policyAudit.unresolved_or_gapped} unresolved/gapped · {policyAudit.reserved_rows_withheld} protected rows withheld · {policyAudit.prospective_labels} pre-registered labels.</p>
            <p>{Object.entries(policyAudit.outcomes).map(([state, count]) => `${readable(state)}: ${count}`).join(" · ") || "No complete M1 outcomes yet."}</p>
            <h4>Hypothetical cost sensitivity</h4><ul>{policyAudit.hypothetical_cost_stress.map((item, index) => <li key={index}>Extra {item.extra_points_per_observation} points per observation: {item.close_movement_points_after_spread_and_stress?.toFixed(1) ?? "Unavailable"} total close-movement points.</li>)}</ul>
            <small>Fixed-horizon price movement after recorded spread and hypothetical extras, not TP/SL execution returns. Actual commission, slippage and financing remain unknown.</small>
            <h4>Confidence: not established</h4><p>{policyAudit.confidence.adequate_sample ? "Diagnostic sample threshold reached; this alone does not validate a probability." : `At least ${policyAudit.confidence.minimum_diagnostic_labels} non-overlapping resolved observations are needed for diagnostics.`} No stored probability forecasts; no automatic training or promotion.</p>
            {policyAudit.duration_diagnostics && <DurationDiagnostics data={policyAudit.duration_diagnostics} />}
            <h4>Session / regime evidence</h4><ul>{policyAudit.cohorts.map((item) => <li key={`${item.session}|${item.regime}|${item.volatility}`}>{readable(item.session)} / {readable(item.regime)} / {readable(item.volatility)} · {item.exposures} exposures, {item.labelled} resolved.</li>)}</ul>
          </div>}
        </section>
        <button type="button" disabled={!operatorToken.trim() || Boolean(action)} onClick={() => void run("horizons")}>{action === "horizons" ? "Evaluating…" : "Evaluate recorded horizons"}</button>
        {outcomes && <><p role="status">{outcomes.state} · {outcomes.decisions} decisions · Experiment {outcomes.experiment_id}</p><div className="intelligence-horizons">{outcomes.horizons.map((item) => <article key={item.minutes}><h3>{item.minutes < 60 ? `${item.minutes} minutes` : `${item.minutes / 60} hour${item.minutes > 60 ? "s" : ""}`}</h3><p>{item.labelled} labels · {item.overlap_excluded} overlaps excluded</p><p>Spread-adjusted points: {item.spread_adjusted_points?.toFixed(1) ?? "Unavailable"}</p><small>{item.unresolved_or_gapped} unresolved/gapped · net profitability unavailable</small></article>)}</div></>}
        <form onSubmit={(event) => { event.preventDefault(); void run("reserve"); }}><h3>Reserve a future evaluation period</h3><p>Local date/time. Reservation is append-only; parameter selection stops before its start. This lab withholds reserved outcomes until its end. Other market and journal views remain visible; this is not a guaranteed blind hold-out.</p>
          <div className="intelligence-dates"><label>Future start<input type="datetime-local" required value={start} onChange={(event) => setStart(event.target.value)} /></label><label>Future end<input type="datetime-local" required value={end} onChange={(event) => setEnd(event.target.value)} /></label></div>
          <button type="submit" disabled={!operatorToken.trim() || Boolean(action) || !start || !end}>Freeze evaluation period</button></form>
        <ul>{data.forward_windows.map((window) => <li key={window.window_id}>{new Date(window.start_utc).toLocaleString()} → {new Date(window.end_utc).toLocaleString()} · {window.policy_version}</li>)}</ul>
      </details>
      <small>Current-policy sample only; legacy unscoped runs excluded. Original snapshots remain immutable.</small>
    </>}
  </section>;
}
