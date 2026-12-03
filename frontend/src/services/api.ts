import type { Analysis, Backtest, Candles, ConfigurableStrategyId, Connection, Events, LiveResearchWatch, LocalSettings, MarketAnalysis, Operations, Quote, Research, ResearchPipelineStatus, SettingsUpdate, SignalHistory, SignalJournal, SourceCapabilities, StrategyJournal, StrategySettings, ValidationSummary, WalkForwardValidation } from "../types/api";
import type { ArchiveReplay, ArchiveReplayJob } from "../types/intelligence";

async function responseError(response: Response): Promise<Error> {
  const payload = await response.json().catch(() => null) as { detail?: { message?: string; reason_codes?: string[] } | string } | null;
  if (typeof payload?.detail === "string") return new Error(payload.detail);
  if (payload?.detail?.message) return new Error(payload.detail.message);
  if (payload?.detail?.reason_codes?.length) return new Error(payload.detail.reason_codes.join(" / "));
  return new Error(`REQUEST_${response.status}`);
}

async function request<T>(path: string, signal?: AbortSignal): Promise<T> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(new Error("REQUEST_TIMEOUT")), 15_000);
  try {
    const response = await fetch(path, { signal: signal ? AbortSignal.any([signal, timeout.signal]) : timeout.signal, cache: "no-store", headers: { Accept: "application/json", "Cache-Control": "no-cache" } });
    if (!response.ok) throw await responseError(response);
    return await response.json() as T;
  } finally { clearTimeout(timer); }
}


async function postWithOperatorToken<T>(path: string, body: unknown, operatorToken: string, signal?: AbortSignal, timeoutMs = 15_000): Promise<T> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(new Error("REQUEST_TIMEOUT")), timeoutMs);
  try {
    const response = await fetch(path, { method: "POST", signal: signal ? AbortSignal.any([signal, timeout.signal]) : timeout.signal, cache: "no-store", headers: { "Content-Type": "application/json", Accept: "application/json", "Cache-Control": "no-cache", "X-Pyon-Operator-Token": operatorToken }, body: JSON.stringify(body) });
    if (!response.ok) throw await responseError(response);
    return await response.json() as T;
  } finally { clearTimeout(timer); }
}

async function put<T>(path: string, body: unknown, extraHeaders: Record<string, string> = {}): Promise<T> {
  const timeout = new AbortController();
  const timer = setTimeout(() => timeout.abort(new Error("REQUEST_TIMEOUT")), 15_000);
  try {
    const response = await fetch(path, { method: "PUT", signal: timeout.signal, cache: "no-store", headers: { "Content-Type": "application/json", Accept: "application/json", "Cache-Control": "no-cache", ...extraHeaders }, body: JSON.stringify(body) });
    if (!response.ok) throw await responseError(response);
    return await response.json() as T;
  } finally { clearTimeout(timer); }
}

function pollingDelay(signal?: AbortSignal): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    signal?.throwIfAborted();
    const abort = () => { clearTimeout(timer); reject(signal?.reason); };
    const timer = setTimeout(() => { signal?.removeEventListener("abort", abort); resolve(); }, 2_000);
    signal?.addEventListener("abort", abort, { once: true });
  });
}

async function runArchiveReplay(extra: number, token: string, signal?: AbortSignal, onProgress?: (job: ArchiveReplayJob) => void): Promise<ArchiveReplay> {
  let job = await postWithOperatorToken<ArchiveReplayJob>("/api/research/intelligence/archive-replay", { limit: 250, extra_cost_points: extra }, token, signal);
  const { job_id, broker_server, symbol } = job;
  if (!job_id || !broker_server || !symbol) throw new Error("ARCHIVE_JOB_RESPONSE_INVALID");
  const deadline = Date.now() + 15 * 60_000;
  if (!signal?.aborted) onProgress?.(job);
  while (job.job_state === "RUNNING") {
    if (Date.now() >= deadline) throw new Error("ARCHIVE_JOB_STILL_RUNNING_REFRESH_RESULTS");
    await pollingDelay(signal);
    job = await request<ArchiveReplayJob>(`/api/research/intelligence/archive-replay/${encodeURIComponent(job_id)}`, signal);
    if (job.job_id !== job_id || job.broker_server !== broker_server || job.symbol !== symbol) throw new Error("BROKER_SOURCE_CHANGED_REFRESH_CONNECTION");
    if (!signal?.aborted) onProgress?.(job);
  }
  signal?.throwIfAborted();
  if (job.job_state !== "COMPLETE") throw new Error(`ARCHIVE_REPLAY_${job.job_state}: ${job.error ?? "Refresh results before retrying"}`);
  if (!job.result || job.result.broker_server !== broker_server || job.result.symbol !== symbol) throw new Error("ARCHIVE_JOB_RESPONSE_INVALID");
  return job.result;
}

async function validateArchive(signal?: AbortSignal, onProgress?: (job: WalkForwardValidation) => void, operatorToken = ""): Promise<WalkForwardValidation> {
  let result = await postWithOperatorToken<WalkForwardValidation>("/api/backtests/validate", {}, operatorToken, signal);
  const { job_id, broker_server, symbol } = result;
  const deadline = Date.now()+15*60_000;
  if (!signal?.aborted) onProgress?.(result);
  while (result.job_state === "RUNNING") {
    if (!result.job_id) throw new Error("ARCHIVE_JOB_RESPONSE_INVALID");
    if (Date.now() >= deadline) throw new Error("ARCHIVE_JOB_STILL_RUNNING_REFRESH_RESULTS");
    await pollingDelay(signal);
    result = await request<WalkForwardValidation>(`/api/backtests/validate/${encodeURIComponent(result.job_id)}`, signal);
    if (result.job_id !== job_id || (broker_server && result.broker_server !== broker_server) || (symbol && result.symbol !== symbol)) throw new Error("BROKER_SOURCE_CHANGED_RETRY_VALIDATION");
    if (!signal?.aborted) onProgress?.(result);
  }
  signal?.throwIfAborted();
  if (result.job_state === "FAILED") throw new Error(result.reason_codes.join(" / ") || "ARCHIVE_VALIDATION_FAILED");
  return result;
}

export const api = {
  newsIntelligence: (signal?: AbortSignal) => request<import("../types/news").NewsIntelligence>("/api/news/intelligence", signal),
  power: (signal?: AbortSignal) => request<import("../types/api").KeepAwakeStatus>("/api/research/power", signal),
  setPowerEnabled: (enabled: boolean, token: string, signal?: AbortSignal) => postWithOperatorToken<import("../types/api").KeepAwakeStatus>("/api/research/power/control", { enabled }, token, signal),
  intelligence: (signal?: AbortSignal) => request<import("../types/intelligence").IntelligenceLab>("/api/research/intelligence", signal),
  shadowWorkbench: (signal?: AbortSignal) => request<import("../types/intelligence").ShadowWorkbench>("/api/research/intelligence/shadow-validation", signal),
  runShadowValidation: (extra: number, token: string, signal?: AbortSignal) => postWithOperatorToken<import("../types/intelligence").ShadowValidation>("/api/research/intelligence/shadow-validation", { sample_limit: 5000, extra_cost_points: extra }, token, signal, 60_000),
  runArchiveReplay,
  intelligenceReplay: (id: string, signal?: AbortSignal) => request<import("../types/intelligence").ReplayResult>(`/api/research/intelligence/replay/${encodeURIComponent(id)}`, signal),
  intelligenceHorizons: (token: string, signal?: AbortSignal) => postWithOperatorToken<import("../types/intelligence").HorizonExperiment>("/api/research/intelligence/horizons", {}, token, signal),
  intelligencePolicyAudit: (extra: number, token: string, signal?: AbortSignal) => postWithOperatorToken<import("../types/intelligence").PolicyAudit>("/api/research/intelligence/policy-audit", { extra_cost_points: extra }, token, signal),
  freezeForwardWindow: (start: string, end: string, token: string, signal?: AbortSignal) => postWithOperatorToken("/api/research/intelligence/forward-window", { start_utc: start, end_utc: end }, token, signal),
  marketScan: (signal?: AbortSignal) => request<import("../types/api").MarketScan>("/api/market/scan", signal),
  connection: () => request<Connection>("/api/connection"),
  quote: () => request<Quote>("/api/quote"),
  settings: () => request<LocalSettings>("/api/settings"),
  updateSettings: (payload: SettingsUpdate, token = "") => put<LocalSettings>("/api/settings", payload, { "X-Pyon-Operator-Token": token }),
  candles: (timeframe: string, limit = 300, signal?: AbortSignal) => request<Candles>(`/api/candles?tf=${encodeURIComponent(timeframe)}&limit=${limit}`, signal),
  analysis: () => request<Analysis>("/api/analysis"),
  events: (scope: "upcoming" | "today" = "upcoming") => request<Events>(`/api/events?scope=${scope}`),
  signals: () => request<SignalJournal>("/api/signals"),
  signalHistory: (offset = 0, signal?: AbortSignal) => request<SignalHistory>(`/api/signals/history${offset ? `?offset=${offset}` : ""}`, signal),
  signalLifetime: (id: string, signal?: AbortSignal) => request<import("../types/api").SignalLifetime>(`/api/signals/${encodeURIComponent(id)}/lifetime`, signal),
  strategyJournal: () => request<StrategyJournal>("/api/strategy-journal"),
  strategySettings: () => request<StrategySettings>("/api/research/strategies"),
  updateStrategySetting: (strategyId: ConfigurableStrategyId, enabled: boolean, operatorToken: string) => put<StrategySettings>(`/api/research/strategies/${encodeURIComponent(strategyId)}`, { enabled }, { "X-Pyon-Operator-Token": operatorToken }),
  research: () => request<Research>("/api/research"),
  liveResearchWatch: () => request<LiveResearchWatch>("/api/research/live-watch"),
  validation: () => request<ValidationSummary>("/api/research/validation"),
  operations: () => request<Operations>("/api/research/operations"),
  pipeline: (signal?: AbortSignal) => request<ResearchPipelineStatus>("/api/research/pipeline", signal),
  setPipelineEnabled: (enabled: boolean, operatorToken: string) => postWithOperatorToken<ResearchPipelineStatus>("/api/research/pipeline/control", { enabled }, operatorToken),
  sourceCapabilities: (signal?: AbortSignal) => request<SourceCapabilities>("/api/sources/capabilities", signal),
  analyzeResearch: (token = "") => postWithOperatorToken<MarketAnalysis>("/api/research/analyze", {}, token, undefined, 60_000),
  runBacktest: (token = "") => postWithOperatorToken<Backtest>("/api/backtests/run", {}, token, undefined, 120_000),
  validateArchive,
};

