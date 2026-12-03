import type { ProfessionalAnalysis, Research, ResearchBot, ResearchPipelineStatus, SignalOutcomeSummary } from "../types/api";
import { pht } from "../services/format";
import "../styles/bot-network-health.css";

export function ResearchBotNetwork({ bots, professional, pipeline, error, nowMs, onSources, onMonitoring, outcomeSummary, research }: {
  bots: ResearchBot[]; professional: ProfessionalAnalysis | null; pipeline: ResearchPipelineStatus | null;
  error: string | null; nowMs: number; onSources: () => void; onMonitoring: () => void;
  outcomeSummary?: SignalOutcomeSummary | null;
  research?: Research | null;
}) {
  const workerHealth = pipeline?.coverage?.worker_health;
  const running = !error && pipeline?.state === "RUNNING" && !pipeline.last_error
    && Boolean(pipeline.last_cycle_at_utc) && workerHealth !== "STARTING"
    && workerHealth !== "ERROR" && workerHealth !== "STALE";
  const workerLabel = error ? "Worker status unavailable" : !pipeline ? "Checking background worker"
    : pipeline.state === "PAUSED" ? "Research paused" : pipeline.state === "PAUSING" ? "Research pausing"
    : pipeline.state === "STOPPED" ? "Worker stopped" : pipeline.last_error ? "Research retrying after an error"
    : !pipeline.last_cycle_at_utc || workerHealth === "STARTING" ? "Research starting"
    : workerHealth === "STALE" ? "Worker heartbeat overdue" : running ? "Background research running" : "Worker needs attention";
  return <section className="bot-network" aria-label="Connected research bots">
    <div className="network-heading"><div><span className="eyebrow">RESEARCH NETWORK</span><h2>{bots.length ? `${bots.length} source-backed observers` : "Waiting for research inputs"}</h2></div><strong>M5 / M15 / H1 / H4</strong></div>
    <div className="bot-worker-health" role="status" aria-label="Research worker health">
      <div><strong>{workerLabel}</strong><span>{pipeline?.last_cycle_at_utc ? `Last cycle ${pht(pipeline.last_cycle_at_utc)} PHT` : "No cycle verified"}</span></div>
      <p>One coordinated background worker evaluates these analysts. New completed M5 bars trigger durable reviews; live screens refresh automatically. A risk veto is not a stopped bot.</p>
      {pipeline?.metrics?.calibration_state === "RUNNING" && <p>Historical calibration is running separately; it does not occupy the live review queue.</p>}
      {pipeline?.metrics?.calibration_error && <p>Historical calibration unavailable: {pipeline.metrics.calibration_error}. Live reviews continue; calibration is retried independently.</p>}
      {Object.keys(pipeline?.metrics?.history_read_errors ?? {}).length > 0 && <p>History download retry pending: {Object.keys(pipeline?.metrics?.history_read_errors ?? {}).join(", ")}.</p>}
      {Object.keys(pipeline?.metrics?.collection_read_errors ?? {}).length > 0 && <p>Recent candle reads unavailable: {Object.keys(pipeline?.metrics?.collection_read_errors ?? {}).join(", ")}. Affected confirmations remain blocked.</p>}
      {pipeline?.metrics?.last_failure && <p>Last worker failure: {pipeline.metrics.last_failure.error_type} in {pipeline.metrics.last_failure.stage.replaceAll("_", " ")} at {pht(pipeline.metrics.last_failure.at_utc)} PHT. {pipeline.last_error ? "Recovery in progress." : "The current worker error has cleared."}</p>}
      {pipeline?.latest_failed_job && <p>Last recorded failed job: {pht(pipeline.latest_failed_job.completed_at_utc)} PHT · {pipeline.latest_failed_job.reason_codes.join(" · ")}. Historical failure; check the current worker state above.</p>}
      {pipeline?.coverage && <p>{pipeline.coverage.unprocessed_archived_bars.toLocaleString("en-US")} historical bars without decisions; {pipeline.metrics?.pending_jobs ?? "unknown"} queued or running jobs. Historical gaps are not a live queue.</p>}
      {(error || pipeline?.last_error) && <p>{error ?? pipeline?.last_error}</p>}
      <button type="button" onClick={onMonitoring}>Monitoring controls</button>
    </div>
    <details className="bot-contribution-ledger" aria-label="Decision contribution ledger">
      <summary>Decision contribution ledger · votes, vetoes &amp; context</summary>
      <p>One shared snapshot. Agreement reuses price evidence; it is not eleven independent predictions.</p>
      <h4>Core directional votes</h4>
      {research?.strategy_ensemble?.votes.map((vote) => <p key={vote.strategy_id}><strong>{vote.strategy_id.replaceAll("_", " ")}</strong> · {vote.decision.replaceAll("_", " ")}<small>{vote.reason_codes.join(" · ")}</small></p>)}
      {!research?.strategy_ensemble?.votes.length && <p>No recorded core votes loaded.</p>}
      <h4>Professional risk modules</h4>
      <p>Armed or triggered module directions can conflict and veto eligibility. They are not additional core votes.</p>
      {professional?.strategy_modules.map((module) => <p key={module.strategy_id}><strong>{module.strategy_id.replaceAll("_", " ")}</strong> · {module.state} · {module.direction}<small>{module.reason_codes.join(" · ")}</small></p>)}
      <p><strong>Central risk:</strong> {professional?.risk_engine.state ?? "Not evaluated"} · depends on quote/contract, integrity, calendar and professional module directions.</p>
      <h4>Context only</h4>
      <p>Signed 20-bar broker returns, not causal evidence or an automatic directional weight.</p>
      {research?.cross_market.map((item) => <p key={item.key}><strong>{item.key} · {item.configured_symbol ?? "No exact symbol configured"}</strong><br />{item.return_20_bars_percent == null ? "Return unavailable" : `${item.return_20_bars_percent >= 0 ? "+" : ""}${item.return_20_bars_percent.toFixed(3)}%`} · {item.data_status}<small>{item.source_timestamp_utc ? `Source ${pht(item.source_timestamp_utc)} PHT` : "Source time unavailable"} · {item.reason_codes.join(" · ")}</small></p>)}
    </details>
    {bots.map((bot, index) => {
      const age = nowMs - Date.parse(bot.updated_at_utc);
      const stale = !Number.isFinite(age) || age < -60_000 || age > 45_000;
      const proxy = bot.bot_id === "order_flow" && bot.state === "BLOCKED"
        && professional?.estimated_order_flow.data_status === "LIVE";
      const setup = bot.bot_id === "context" && bot.data_status === "NOT_CONFIGURED";
      const diagnostic = pipeline?.metrics?.last_review_diagnostics;
      const timing = diagnostic && bot.decision_id && diagnostic.decision_id === bot.decision_id ? diagnostic.bots[bot.bot_id] : undefined;
      const label = !running ? "Last evaluation" : stale ? "Stale report" : setup ? "Setup needed" : proxy ? "Proxy only"
        : bot.state === "BLOCKED" ? bot.bot_id === "risk" ? "Risk veto" : "Input unavailable"
        : bot.data_status !== "LIVE" ? bot.data_status.replaceAll("_", " ")
        : bot.state === "COLLECTING_EVIDENCE" ? "Collecting evidence" : "Evaluated";
      return <details className={`bot-card ${bot.state.toLowerCase()}`} key={bot.bot_id}>
        <summary><span className="bot-index">{String(index + 1).padStart(2, "0")}</span><span><strong>{bot.label}</strong><small className="bot-health-label">{label}</small></span><span className="bot-open-label">Details</span></summary>
        {proxy && <p className="bot-capability-note">Genuine executed flow is unavailable. The available delta/CVD is a broker tick-activity estimate, not a footprint or consolidated futures book. This optional limitation does not stop price-based research.</p>}
        {setup && <p className="bot-capability-note">Choose exact broker symbols in Sources &amp; rules. Context is optional; missing symbols do not create a directional vote.<br /><button type="button" onClick={onSources}>Configure context sources</button></p>}
        <p>{bot.summary}</p>
        {bot.bot_id === "postmortem" && outcomeSummary && <div className="bot-capability-note" aria-label="Published signal feedback">
          <strong>{outcomeSummary.automatic_signals} published watches / {outcomeSummary.overlapping_clusters} overlapping clusters</strong>
          <p>{outcomeSummary.outcome_counts.SL_TOUCHED ?? 0} stop-first / {outcomeSummary.outcome_counts.TP1_THEN_SL ?? 0} TP1-then-stop observations in recent history. Source-backed price feedback, not automatic training or fill results. Overlapping watches are not independent tests; no strategy self-promotes.</p>
        </div>}
        <p className="bot-evaluation-time">Evaluated {pht(bot.updated_at_utc)} PHT · Source {proxy ? "MT5 tick proxy; genuine flow unavailable" : bot.source}</p>
        <p className="bot-evaluation-time">Input as of {bot.source_timestamp_utc ? `${pht(bot.source_timestamp_utc)} PHT` : "not supplied"}. {timing ? `Stage ${timing.stage.replaceAll("_", " ")}: ${timing.duration_ms.toFixed(1)}ms (shared stage, not isolated bot CPU).` : "Timing unavailable for this decision."}</p>
        {bot.dependency_ids?.length ? <p>Uses: {bot.dependency_ids.join(", ")}</p> : null}
        {bot.skills.length > 0 && <div className="bot-skills" aria-label={`${bot.label} skills`}>{bot.skills.map((skill) => <span key={skill}>{skill}</span>)}</div>}
        {bot.facts.length > 0 && <ul className="bot-facts">{[...new Set(bot.facts)].slice(0, 4).map((fact) => <li key={fact}>{fact}</li>)}</ul>}
        {bot.reason_codes.length > 0 && <p className="bot-reason-codes">{[...new Set(bot.reason_codes)].join(" · ")}</p>}
      </details>;
    })}
    {!bots.length && <div className="bot-empty">Waiting for source-backed research inputs.</div>}
  </section>;
}
