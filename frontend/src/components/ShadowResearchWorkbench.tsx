import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../services/api";
import { pht } from "../services/format";
import type { ArchiveReplay, ArchiveReplayJob, ShadowValidation, ShadowWorkbench } from "../types/intelligence";

const readable = (text: string) => text.replaceAll("_", " ").toLowerCase();
const outcomeName = (text: string) => readable(text).replace("tp1", "TP1").replace("tp2", "TP2").replace("sl ", "SL ");

export function ArchiveReplayResults({ report }: { report: ArchiveReplay }) {
  return <section aria-label="Historical coordinator replay results">
    <h4>Broader historical replay · {report.evaluated} hourly reviews</h4>
    <p>{report.technical_candidates} price-only candidates · {report.full_policy_eligible} complete-policy eligible. Reconstructed candidates are not published signals.</p>
    <p>{report.historical_quote_missing} historical quote gaps · {report.historical_calendar_missing} calendar gaps. Missing historical controls, prices and news checks are not backfilled from today.</p>
    <p>Frozen-policy parity: {report.frozen_replays.matched} matched · {report.frozen_replays.mismatched} mismatched · {report.frozen_replays.unreplayable} unavailable.</p>
    <div className="intelligence-horizons">{report.partitions.map((item) => <article key={item.partition}><h4>{readable(item.partition)}</h4>
      <p>{item.evaluated} reviews · {item.resolved_price_candidates} resolved price candidates</p>
      <small>Gross movement: {item.gross_price_movement?.toFixed(3) ?? "Unavailable"} broker price units. Not net returns, TP success or a new untouched holdout.</small></article>)}</div>
    <details><summary>Session and regime coverage</summary><ul>{report.cohorts.map((item) => <li key={`${item.session}|${item.regime}|${item.volatility}`}>
      {readable(item.session)} · {readable(item.regime)} · {readable(item.volatility)}: {item.evaluated} reviews / {item.technical_candidates} price candidates
    </li>)}</ul></details>
  </section>;
}

export function ShadowResearchResults({ report }: { report: ShadowValidation }) {
  const filter = report.candidate_filter;
  const volatility = report.volatility;
  return <div className="shadow-results">
    <p className="intelligence-boundary">Shadow only · {report.sampled_decisions} frozen decisions. Not a live win probability. Actual fees and net profitability unavailable.</p>
    <div className="intelligence-horizons">{report.policy_horizons.map((item) => <article key={item.horizon_minutes}>
      <h4>{item.horizon_minutes < 60 ? `${item.horizon_minutes} minutes` : `${item.horizon_minutes / 60} hour${item.horizon_minutes > 60 ? "s" : ""}`}</h4>
      <strong>{item.labelled} resolved / {item.exposure_clusters} exposure clusters</strong>
      <p>{item.published_clusters} published clusters · {item.overlap_excluded} overlaps excluded · {item.unresolved_or_gapped} unresolved/gapped</p>
      <ul>{Object.entries(item.outcomes).map(([state, count]) => <li key={state}>{outcomeName(state)}: {count}</li>)}</ul>
      <small>Review expiry and outcome horizon are separate. A touch is not a fill.</small>
      <details><summary>Cost sensitivity, not net returns</summary>{item.hypothetical_cost_stress.map((cost, index) => <p key={index}>Extra {cost.extra_points_per_observation} points: {cost.close_movement_points_after_spread_and_stress?.toFixed(1) ?? "Unavailable"} close-movement points</p>)}</details>
    </article>)}</div>
    <div className="intelligence-columns"><section><h4>Candidate filter · {readable(filter.state)}</h4>
      <p>{filter.labels} / {filter.minimum_labels} minimum diagnostic observations. Target: favourable one-hour close movement after recorded spread—not TP success or account profit.</p>
      {filter.test && <><p>Held-out Brier: {filter.test.brier_score.toFixed(3)} · Constant baseline: {filter.test.baseline_brier_score.toFixed(3)}</p>
        <p>{filter.test.labels} held-out labels · {(filter.test.coverage * 100).toFixed(0)}% retained by the fixed research threshold.</p>
        <p>{filter.test.brier_score < filter.test.baseline_brier_score ? "Lower loss than the baseline in this inspected test; forward validation is still required." : "Did not beat the baseline. Do not promote."}</p>
        <small>Model frozen through {filter.trained_until_utc ? `${pht(filter.trained_until_utc)} PHT` : "Unavailable"}. Retrospective evaluation—not prospective performance.</small></>}
      {!filter.test && <p>Waiting for sufficient non-overlapping labels and both outcome classes in separate training/calibration partitions.</p>}
      {(filter.validation_plan || filter.drift_psi) && <details><summary>Validation safeguards and feature drift</summary>
        {filter.validation_plan && <p>{Math.round(filter.validation_plan.gap_seconds / 60)}-minute buffer before calibration and testing; overlapping label outcomes are purged. {filter.validation_plan.excluded === undefined ? "Exclusion counts await enough labels." : `${filter.validation_plan.excluded} observations excluded.`}</p>}
        {filter.drift_psi && <><p>Feature drift: {readable(filter.drift_psi.state)} · Maximum PSI {filter.drift_psi.max_psi?.toFixed(3) ?? "Unavailable"}.</p>
          <p>{filter.drift_psi.reference_count} training-reference / {filter.drift_psi.recent_count} test observations. Bins are fitted on training only.</p>
          <ul>{filter.drift_psi.features.map((item) => <li key={item.feature}>{readable(item.feature)}: {item.psi.toFixed(3)}</li>)}</ul></>}
        <small>Shadow diagnostic, not a live confidence score. PSI 0.25 is advisory, not a validated signal-veto threshold.</small>
      </details>}
    </section><section><h4>Volatility research · {readable(volatility.state)}</h4>
      <p>Multi-scale one-hour range forecast, separate from direction.</p>
      {volatility.test ? <><p>Held-out range error: {volatility.test.mae.toFixed(3)} · Recent-range baseline: {volatility.test.baseline_mae.toFixed(3)}</p><p>Observed interval coverage: {(volatility.test.interval_coverage*100).toFixed(0)}% across {volatility.test.labels} labels. Not guaranteed coverage.</p></> : <p>{volatility.labels} usable observations. Missing and non-contiguous history is excluded.</p>}
    </section></div>
    {report.news_studies && <section><h4>Historical news study · descriptive only</h4>
      <p>{report.news_studies.total_events} distinct releases · {report.news_studies.comparable_surprises} official actual/pre-release-consensus comparisons.</p>
      <p>{Object.entries(report.news_studies.families).map(([family, count]) => `${readable(family)}: ${count}`).join(" · ") || "No archived events in this sample."}</p>
      <small>Post-release consensus cannot replace a missing pre-release forecast. Reactions and overlapping releases are not independent prediction successes.</small>
    </section>}
    <section><h4>Stored prospective forecasts</h4>
      {report.forward_evaluation?.length ? report.forward_evaluation.map((item) => <p key={item.model_id}>Model {item.model_id.slice(0, 8)} · {item.labels} resolved non-overlapping observations · Brier {item.brier_score?.toFixed(3) ?? "Unavailable"} · {readable(item.state)}</p>) : <p>No resolved prospective shadow forecasts in this sample. Retrospective test predictions do not count here.</p>}
    </section>
    <details><summary>Bot contribution and search controls</summary>
      <p>Recorded subsets only. Omitting a vote never overrides a source, calendar or risk gate.</p>
      <ul>{report.bot_contributions.map((item) => <li key={item.strategy_id}><span>Without {readable(item.strategy_id)}</span><strong>{item.eligible_without_vote} retained · {item.eligible_removed} removed · {item.labelled} resolved</strong></li>)}</ul>
      <p>Predefined trend/structure/momentum challenger: {report.regime_challenger.eligible} eligible observations.</p>
      <p>{report.selection_control.registered_trials} registered comparisons. Search-adjusted approximate interval: {report.selection_control.interval?.map((value) => value.toFixed(1)).join(" to ") ?? "Insufficient observations"} spread-adjusted points.</p>
      <small>Moving-block bootstrap with Bonferroni adjustment. Dependence/stationarity assumptions and unrecorded historical searches limit interpretation. No automatic promotion.</small>
    </details>
  </div>;
}

interface Props { broker: string | null; symbol: string | null; operatorToken: string; onTokenChange: (value: string) => void; }

export function ShadowResearchWorkbench({ broker, symbol, operatorToken, onTokenChange }: Props) {
  const [data, setData] = useState<ShadowWorkbench | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [running, setRunning] = useState(false);
  const [runType, setRunType] = useState<"shadow" | "archive">("shadow");
  const [archiveJob, setArchiveJob] = useState<ArchiveReplayJob | null>(null);
  const [extraCost, setExtraCost] = useState(10);
  const pending = useRef<AbortController | null>(null);
  const action = useRef<AbortController | null>(null);
  const refresh = useCallback(async () => {
    if (pending.current) return;
    const controller = new AbortController(); pending.current = controller;
    try {
      const result = await api.shadowWorkbench(controller.signal);
      if (controller.signal.aborted) return;
      if (result.broker_server !== broker || result.symbol !== symbol) throw new Error("BROKER_SOURCE_CHANGED_REFRESH_CONNECTION");
      setData(result); setError(null); setArchiveJob(result.archive_job ?? null);
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "SHADOW_REFRESH_FAILED");
    } finally { if (pending.current === controller) pending.current = null; }
  }, [broker, symbol]);
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => { if (document.visibilityState === "visible") void refresh(); }, 30_000);
    return () => { clearInterval(timer); pending.current?.abort(); pending.current = null; action.current?.abort(); action.current = null; };
  }, [refresh]);
  async function run(kind: "shadow" | "archive" = "shadow") {
    if (action.current || !data?.operator_configured || !operatorToken.trim() || data.running || !Number.isFinite(extraCost) || extraCost < 0 || extraCost > 10000) return;
    const controller = new AbortController(); action.current = controller; setRunning(true); setRunType(kind); setError(null);
    try {
      const result = kind === "archive" ? await api.runArchiveReplay(extraCost, operatorToken, controller.signal, (job) => { if (!controller.signal.aborted) setArchiveJob(job); }) : await api.runShadowValidation(extraCost, operatorToken, controller.signal);
      if (controller.signal.aborted) return;
      if (result.broker_server !== broker || result.symbol !== symbol) throw new Error("BROKER_SOURCE_CHANGED_REFRESH_CONNECTION");
      if (data) setData({ ...data, ...(kind === "archive" ? { latest_archive_replay: result as ArchiveReplay } : { latest_experiment: result as ShadowValidation }) });
      await refresh();
    } catch (cause) {
      if (!controller.signal.aborted) setError(cause instanceof Error ? cause.message : "SHADOW_VALIDATION_FAILED");
    } finally { if (action.current === controller) { action.current = null; setRunning(false); } }
  }
  return <section className="shadow-workbench" aria-label="Shadow research workbench">
    <header><div><span className="eyebrow">VALIDATE BEFORE PROMOTING</span><h3>Shadow research workbench</h3></div><button type="button" onClick={() => void refresh()} disabled={running}>Refresh shadow results</button></header>
    <p>One bounded run compares the frozen policy across horizons, vote omissions, a predefined regime filter, candidate calibration and volatility baselines. It never changes live publication rules.</p>
    {error && <p role="alert" className="module-error">{error}. Results already shown are historical; a timed-out run may still complete. Refresh before retrying.</p>}
    <form aria-label="Shadow validation controls" onSubmit={(event) => { event.preventDefault(); void run(); }}>
    <div className="intelligence-columns"><label>Research operator token<input type="password" autoComplete="off" value={operatorToken} onChange={(event) => onTokenChange(event.target.value)} placeholder="Server-configured token; never persisted here" /></label>
      <label>Hypothetical extra cost (points per observation)<input type="number" min="0" max="10000" step="1" value={extraCost} onChange={(event) => setExtraCost(Number(event.target.value))} /></label></div>
    {!data?.operator_configured && <p>Configure PYON_OPERATOR_TOKEN or run scripts/configure-research-access.py and restart the server. Existing analysis and read-only results remain available.</p>}
    <div className="intelligence-actions"><button type="submit" disabled={!data?.operator_configured || !operatorToken.trim() || running || data.running || !Number.isFinite(extraCost) || extraCost < 0 || extraCost > 10000}>{running && runType === "shadow" ? "Evaluating shadow research…" : "Run shadow validation"}</button>
    <button type="button" onClick={() => void run("archive")} disabled={!data?.operator_configured || !operatorToken.trim() || running || data.running || !Number.isFinite(extraCost) || extraCost < 0 || extraCost > 10000}>{running && runType === "archive" ? "Replaying coordinator…" : "Replay historical coordinator"}</button></div>
    </form>
    {archiveJob?.job_state === "RUNNING" && <p role="status">Historical replay: {readable(archiveJob.progress?.stage ?? "running")} {archiveJob.progress?.total ? `${archiveJob.progress.completed} / ${archiveJob.progress.total}` : ""}. Runs on the server; leaving this page does not cancel it.</p>}
    {archiveJob?.job_state === "INTERRUPTED_SERVER_RESTART" && <p role="alert">The previous historical replay was interrupted by a server restart. No completed result was recorded; you can start a new run.</p>}
    {archiveJob?.job_state === "FAILED" && <p role="alert">Historical replay failed: {archiveJob.error}. Previous results are not evidence for this failed run.</p>}
    {data && <p role="status">{data.registry.runs} registered runs · {data.registry.registered_trials} comparisons · {data.shadow_status.prospective_forecasts} prospective shadow forecasts. Model: {readable(data.shadow_status.state)}.</p>}
    {data?.latest_experiment ? <ShadowResearchResults report={data.latest_experiment} /> : <p>No shadow experiment recorded for this broker and policy yet.</p>}
    {data?.latest_archive_replay && <ArchiveReplayResults report={data.latest_archive_replay} />}
    {data?.forward_monitor && <section aria-label="Automatic forward validation monitor"><h4>Prospective model monitor</h4>
      <p>{data.forward_monitor.forecast_count} stored forecasts · Checked {pht(data.forward_monitor.observed_at_utc)} PHT. Scoring refreshes every five minutes while research runs.</p>
      {data.forward_monitor.reports.map((item) => <p key={item.model_id}>{readable(item.monitor_state)} · {item.labels} resolved · recent Brier {item.recent.brier_score?.toFixed(3) ?? "Unavailable"} / frozen-baseline {item.recent.baseline_brier_score?.toFixed(3) ?? "Unavailable"}. Manual review only.</p>)}
      {!data.forward_monitor.reports.length && <p>No eligible resolved forecasts yet. Legacy predictions without actual recording timestamps cannot count as verified forward evidence.</p>}
    </section>}
  </section>;
}
