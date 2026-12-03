import type { Research, ResearchPipelineStatus, SignalHistory } from "../types/api";
import { pht } from "../services/format";

interface Props {
  quoteStatus: string;
  pipeline: ResearchPipelineStatus | null;
  research: Research | null;
  history: SignalHistory | null;
  nowMs: number;
}

export function AnalysisPipeline({ quoteStatus, pipeline, research, history, nowMs }: Props) {
  const watch = research?.live_research_watch;
  const decisionId = watch?.decision_id;
  const reviewAge = research ? nowMs - Date.parse(research.observed_at_utc) : Infinity;
  const aligned = Boolean(decisionId && research?.bots.length && research.bots.every((bot) => bot.decision_id === decisionId));
  const current = aligned && reviewAge >= -2_000 && reviewAge <= 45_000 && quoteStatus === "LIVE";
  const workerCurrent = pipeline?.state === "RUNNING" && pipeline.enabled && !pipeline.last_error
    && pipeline.symbol === research?.symbol && pipeline.coverage?.worker_health === "RUNNING"
    && pipeline.coverage.publication_state === "CHECK_PROOF"
    && pipeline.last_cycle_at_utc && nowMs - Date.parse(pipeline.last_cycle_at_utc) <= 90_000
    && nowMs - Date.parse(pipeline.last_cycle_at_utc) >= -2_000;
  const proof = watch?.signal_proof;
  const eligible = current && workerCurrent && watch?.lifecycle === "ACTIVE_RESEARCH_WATCH"
    && Date.parse(watch.expires_at_utc ?? "") > nowMs && proof?.publication_state === "ELIGIBLE"
    && proof.checks.length > 0 && proof.checks.every((check) => check.passed);
  const summary = history?.outcome_summary;
  const gaps = summary?.outcome_counts.DATA_GAP ?? 0;
  const stages = [
    { title: "Market source", value: quoteStatus.replaceAll("_", " "), detail: "MT5 quotes and completed broker candles. A connected terminal is not proof of a fresh quote.", tone: quoteStatus === "LIVE" ? "ready" : "attention" },
    { title: "Candle archive", value: pipeline?.coverage?.latest_completed_m5_open_utc ? `M5 open ${pht(pipeline.coverage.latest_completed_m5_open_utc)} PHT` : "Archive unverified", detail: "Source-scoped history feeds research and later signal outcome checks. Backfilled bars never become new live signals.", tone: "neutral" },
    { title: "Coordinated analysts", value: current ? `${research!.bots.length} analysts aligned` : "Alignment unverified", detail: "Price, momentum, calendar and risk share one decision snapshot. Agreement is not independent prediction accuracy.", tone: current ? "ready" : "attention" },
    { title: "Signal publication", value: eligible ? "Publication gates passed" : "Publication withheld", detail: eligible ? "Current evidence is eligible for publication; this is not a fill or profitability claim." : "Fresh pricing, completed-bar confirmation, risk checks and an active worker are required.", tone: eligible ? "ready" : "attention" },
    { title: "Outcome feedback", value: !summary ? "History unavailable" : gaps ? `${gaps} incomplete price ${gaps === 1 ? "path" : "paths"}` : `${summary.automatic_signals} published watches`, detail: "Loaded history page only. TP/SL touches, missing bars and ambiguous paths remain separate from executed results.", tone: gaps ? "attention" : "neutral" },
    { title: "Evidence validation", value: "Profitability not established", detail: "Replay, chronological hold-out checks and independent outcomes test the logic. No automatic model promotion or invented confidence score.", tone: "neutral" },
  ];
  return <article className="panel lower-card analysis-pipeline" aria-label="Signal analysis workflow">
    <header><span className="eyebrow">CONNECTED SIGNAL WORKFLOW</span><h2>From source to evidence</h2><p>Automatic analysis only. No trading accounts, balances, broker orders or position management.</p></header>
    <ol>{stages.map((stage, index) => <li key={stage.title} data-state={stage.tone}>
      <span className="pipeline-step">{String(index + 1).padStart(2, "0")}</span>
      <div><h3>{stage.title}</h3><strong>{stage.value}</strong><p>{stage.detail}</p></div>
    </li>)}</ol>
  </article>;
}
