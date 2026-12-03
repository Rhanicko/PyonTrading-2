import { lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ConnectionWizard } from "./components/ConnectionWizard";
import { LiveResearchWatch } from "./components/LiveResearchWatch";
import type { ChartOverlayKey, ChartOverlays } from "./components/PriceChart";
import { DeferredPanel } from "./components/DeferredPanel";
import { SignalHistoryPanel } from "./components/SignalHistoryPanel";
import { mergeSignalHistory } from "./services/signalHistoryState";
import { SignalProofAuditPanel } from "./components/SignalProofAuditPanel";
import { MonitoringPower } from "./components/MonitoringPower";
import { AnalysisPipeline } from "./components/AnalysisPipeline";
import { SourceCapabilitiesPanel } from "./components/SourceCapabilitiesPanel";
import { BacktestRiskPanel } from "./components/BacktestRiskPanel";
import { ResearchBotNetwork } from "./components/ResearchBotNetwork";
import { CalendarNews } from "./components/CalendarNews";
import { isDecisionAligned } from "./services/decisionAlignment";
import { validationSummaryExplanation } from "./services/researchExplanations";
import type { ResearchReviewEvent } from "./types/api";
import { api } from "./services/api";
import { mergeFormingCandle } from "./services/chartStream";
import { age, pht, price, utc } from "./services/format";
import { tradingSession } from "./services/tradingSession";
import { isQuoteFresh, marketFeedNotice, marketStatusLabel, receiveQuote, selectCurrentQuote, type QuoteBuffer } from "./services/liveFreshness";
import { latestAutomaticSignal, signalAlertTransition } from "./services/signalNotifications";
import type { Backtest, BarEvent, Candles, ConfigurableStrategyId, Connection, Events, LiveEvent, LiveResearchWatch as LiveResearchWatchData, LocalSettings, MarketAnalysis, Operations, Quote, Research, ResearchPipelineStatus, SignalHistory, SignalHistoryEntry, SignalJournal, SourceCapabilities, StrategyJournal, StrategySettings, ValidationSummary } from "./types/api";

const frames = ["M1", "M5", "M15", "M30", "H1", "H4", "D1"];
const PriceChart = lazy(() => import("./components/PriceChart").then((m) => ({ default: m.PriceChart })));
const IntelligenceLab = lazy(() => import("./components/IntelligenceLab").then((m) => ({ default: m.IntelligenceLab })));
const WalkForwardPanel = lazy(() => import("./components/WalkForwardPanel").then((m) => ({ default: m.WalkForwardPanel })));
const MarketScannerPanel = lazy(() => import("./components/MarketScannerPanel").then((m) => ({ default: m.MarketScannerPanel })));
const MarketReviewModal = lazy(() => import("./components/MarketReviewModal").then((m) => ({ default: m.MarketReviewModal })));
const chartWindowLimits: Record<string, number> = { M1: 1441, M5: 289, M15: 97, M30: 49, H1: 25, H4: 7, D1: 2 };
const defaultChartOverlays: ChartOverlays = { trend: true, vwap: true, bands: false, activity: true };
const chartOverlayLabels: Record<ChartOverlayKey, string> = { trend: "EMA 20 / 60", vwap: "VWAP proxy", bands: "Bands 20,2", activity: "Tick activity" };
const LIVE_RESEARCH_REFRESH_MS = 5_000;
type WorkspaceView = "desk" | "research" | "monitoring" | "validation" | "history" | "settings";
type OptionalSnapshotModule = "calendar" | "journal" | "signalHistory" | "strategyJournal" | "strategySettings" | "research" | "validation" | "operations" | "settings";
const workspaceViews: { id: WorkspaceView; label: string }[] = [
  { id: "desk", label: "Market desk" },
  { id: "research", label: "Research network" },
  { id: "monitoring", label: "Monitoring" },
  { id: "validation", label: "Validation" },
  { id: "history", label: "History" },
  { id: "settings", label: "Sources & rules" },
];

function workspaceViewFromUrl(): WorkspaceView {
  const requested = new URLSearchParams(window.location.search).get("view");
  if (requested === "automation") return "monitoring";
  return workspaceViews.find((view) => view.id === requested)?.id ?? "desk";
}

function statusTone(status?: string) { return status === "LIVE" ? "good" : status === "DELAYED" ? "watch" : "danger"; }
function requestMessage(cause: unknown, fallback: string) { return cause instanceof Error ? cause.message : fallback; }
function connectionKey(value: Connection | null) { return value ? JSON.stringify([value.terminal_path, value.broker_server, value.configured_symbol, value.account_mode, value.terminal_connected]) : ""; }
const ruleDescriptions: Record<ConfigurableStrategyId, { label: string; description: string }> = {
  STRUCTURE_ALIGNMENT: { label: "Structure alignment", description: "Compares completed-candle structure across timeframes." },
  MOMENTUM_ALIGNMENT: { label: "Momentum alignment", description: "Checks EMA trend, RSI, MACD and ADX agreement." },
  RANGE_BREAKOUT: { label: "Range breakout", description: "Checks a completed close beyond the prior 20 closes, with range context." },
};
export default function App() {
  const [connection, setConnection] = useState<Connection | null>(null);
  const [quoteBuffer, setQuoteBuffer] = useState<QuoteBuffer<Quote>>({ latest: null, previous: null });
  const [candles, setCandles] = useState<Candles | null>(null);
  const [calendar, setCalendar] = useState<Events | null>(null);
  const [journal, setJournal] = useState<SignalJournal | null>(null);
  const [signalHistory, setSignalHistory] = useState<SignalHistory | null>(null);
  const [newSignal, setNewSignal] = useState<SignalHistoryEntry | null>(null);
  const [desktopPermission, setDesktopPermission] = useState<NotificationPermission | "unsupported">(typeof Notification === "undefined" ? "unsupported" : Notification.permission);
  const [strategyJournal, setStrategyJournal] = useState<StrategyJournal | null>(null);
  const [strategySettings, setStrategySettings] = useState<StrategySettings | null>(null);
  const [operatorToken, setOperatorToken] = useState("");
  const [updatingStrategy, setUpdatingStrategy] = useState<ConfigurableStrategyId | null>(null);
  const [research, setResearch] = useState<Research | null>(null);
  const [liveWatch, setLiveWatch] = useState<LiveResearchWatchData | null>(null);
  const [validation, setValidation] = useState<ValidationSummary | null>(null);
  const [operations, setOperations] = useState<Operations | null>(null);
  const [pipelineStatus, setPipelineStatus] = useState<ResearchPipelineStatus | null>(null);
  const [pipelineStatusError, setPipelineStatusError] = useState<string | null>(null);
  const [monitoringError, setMonitoringError] = useState<string | null>(null);
  const [updatingPipeline, setUpdatingPipeline] = useState(false);
  const [modalAnalysis, setModalAnalysis] = useState<MarketAnalysis | null>(null);
  const [marketReviewView, setMarketReviewView] = useState<"open" | "minimized" | "closed">("closed");
  const [analyzingMarket, setAnalyzingMarket] = useState(false);
  const [reviewSaveError, setReviewSaveError] = useState<string | null>(null);
  const [backtest, setBacktest] = useState<Backtest | null>(null);
  const [runningBacktest, setRunningBacktest] = useState(false);
  const [sourceCapabilities, setSourceCapabilities] = useState<SourceCapabilities | null>(null);
  const [checkingSources, setCheckingSources] = useState(false);
  const [sourceCheckError, setSourceCheckError] = useState<string | null>(null);
  const [strategySaveError, setStrategySaveError] = useState<string | null>(null);
  const [contextSaveError, setContextSaveError] = useState<string | null>(null);
  const [contextSaveNotice, setContextSaveNotice] = useState<string | null>(null);
  const [localSettings, setLocalSettings] = useState<LocalSettings | null>(null);
  const [contextDraft, setContextDraft] = useState({ dxy_symbol: "", us10y_symbol: "", wti_symbol: "", volatility_symbol: "" });
  const [savingContext, setSavingContext] = useState(false);
  const [timeframe, setTimeframe] = useState("M5");
  const [chartOverlays, setChartOverlays] = useState<ChartOverlays>(defaultChartOverlays);
  const [activeView, setActiveView] = useState<WorkspaceView>(workspaceViewFromUrl);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [moduleErrors, setModuleErrors] = useState<Partial<Record<OptionalSnapshotModule, string>>>({});
  const [now, setNow] = useState(new Date());
  const quote = selectCurrentQuote(quoteBuffer, now.getTime());
  const latestSequence = useRef(0);
  const candleRequest = useRef(0);
  const candleFlight = useRef<{ frame: string; controller: AbortController } | null>(null);
  const snapshotRefreshInFlight = useRef(false);
  const snapshotRefreshPending = useRef(false);
  const snapshotRecoveryNeeded = useRef(false);
  const snapshotRecoveryAfter = useRef(0);
  const snapshotRequest = useRef(0);
  const researchRefreshInFlight = useRef(false);
  const researchReviewPending = useRef(false);
  const supportingRefreshInFlight = useRef(false);
  const researchRequest = useRef(0);
  const sourceGeneration = useRef(0);
  const currentConnection = useRef<Connection | null>(null);
  const streamConnected = useRef(false);
  const lastStreamQuoteAt = useRef(0);
  const streamSourceLive = useRef(false);
  const historyRefreshInFlight = useRef(false);
  const signalCursors = useRef<Record<string, string | null>>({});
  const currentTimeframe = useRef(timeframe);
  const contextDraftLoaded = useRef(false);
  const sourceCheckFlight = useRef<AbortController | null>(null);
  const strategyWriteInFlight = useRef(false);
  const strategyWriteVersion = useRef(0);
  const contextWriteInFlight = useRef(false);
  const refreshCandlesRef = useRef<() => Promise<void>>(async () => {});
  const refreshSnapshotRef = useRef<() => Promise<void>>(async () => {});
  const refreshResearchRef = useRef<(allowSourceRetry?: boolean) => Promise<void>>(async () => {});

  const acceptConnection = useCallback((next: Connection) => {
    const previous = currentConnection.current;
    if (previous && Date.parse(next.observed_at_utc) < Date.parse(previous.observed_at_utc)) return false;
    const changed = connectionKey(previous) !== connectionKey(next);
    if (changed) {
      sourceGeneration.current++;
      snapshotRecoveryNeeded.current = false;
      snapshotRecoveryAfter.current = 0;
      lastStreamQuoteAt.current = 0;
      streamSourceLive.current = false;
      researchReviewPending.current = false;
      candleRequest.current++;
      candleFlight.current?.controller.abort();
      candleFlight.current = null;
      setQuoteBuffer({ latest: null, previous: null }); setCandles(null); setResearch(null); setLiveWatch(null); setReviewSaveError(null);
      setBacktest(null); setSourceCapabilities(null); setModalAnalysis(null);
      sourceCheckFlight.current?.abort(); sourceCheckFlight.current = null;
      setSourceCheckError(null); setStrategySettings(null); setStrategySaveError(null);
      setUpdatingStrategy(null); setSavingContext(false); setContextSaveError(null); setContextSaveNotice(null);
      if (previous && (previous.broker_server !== next.broker_server || previous.configured_symbol !== next.configured_symbol)) {
        contextDraftLoaded.current = false;
        setLocalSettings(null);
        setContextDraft({ dxy_symbol: "", us10y_symbol: "", wti_symbol: "", volatility_symbol: "" });
      }
      setRunningBacktest(false); setAnalyzingMarket(false); setCheckingSources(false);
      setJournal(null); setStrategyJournal(null);
      setSignalHistory(null);
      setMarketReviewView("closed"); setNewSignal(null);
    }
    currentConnection.current = next;
    setConnection(next);
    return changed;
  }, []);

  const acceptQuote = useCallback((next: Quote) => {
    const symbol = currentConnection.current?.configured_symbol;
    if (next.symbol !== symbol && (next.symbol !== null || next.data_status === "LIVE")) return;
    setQuoteBuffer((previous) => receiveQuote(previous, next, Date.now()));
  }, []);

  const acceptSignalHistory = useCallback((next: SignalHistory) => {
    setSignalHistory((previous) => mergeSignalHistory(previous, next, currentConnection.current));
  }, []);

  const refreshCandles = useCallback(async () => {
    if (!currentConnection.current) return;
    if (candleFlight.current?.frame === timeframe) return;
    candleFlight.current?.controller.abort();
    const controller = new AbortController();
    candleFlight.current = { frame: timeframe, controller };
    const requestId = ++candleRequest.current;
    const generation = sourceGeneration.current;
    try {
      const nextCandles = await api.candles(timeframe, chartWindowLimits[timeframe] ?? 300, controller.signal);
      if (requestId === candleRequest.current && generation === sourceGeneration.current && nextCandles.symbol === currentConnection.current?.configured_symbol && nextCandles.timeframe === currentTimeframe.current) {
        setCandles((previous) => previous && Date.parse(previous.observed_at_utc) > Date.parse(nextCandles.observed_at_utc) ? previous : nextCandles);
      }
    } catch (cause) { if (!controller.signal.aborted && requestId === candleRequest.current && generation === sourceGeneration.current) setError(requestMessage(cause, "REQUEST_FAILED")); }
    finally { if (candleFlight.current?.controller === controller) candleFlight.current = null; }
  }, [timeframe]);

  const refreshSupportingData = useCallback(async (generation: number) => {
    if (supportingRefreshInFlight.current) return;
    supportingRefreshInFlight.current = true;
    try {
      const [calendarResult, journalResult, strategyJournalResult, operationsResult] = await Promise.allSettled([
        api.events("today"), api.signals(), api.strategyJournal(), api.operations(),
      ]);
      if (generation !== sourceGeneration.current) return;
      const nextErrors: Partial<Record<OptionalSnapshotModule, string>> = {};
      if (calendarResult.status === "fulfilled") setCalendar(calendarResult.value); else nextErrors.calendar = requestMessage(calendarResult.reason, "CALENDAR_REFRESH_FAILED");
      if (journalResult.status === "fulfilled") setJournal(journalResult.value); else nextErrors.journal = requestMessage(journalResult.reason, "JOURNAL_REFRESH_FAILED");
      if (strategyJournalResult.status === "fulfilled") setStrategyJournal(strategyJournalResult.value); else nextErrors.strategyJournal = requestMessage(strategyJournalResult.reason, "STRATEGY_JOURNAL_REFRESH_FAILED");
      if (operationsResult.status === "fulfilled") setOperations(operationsResult.value); else nextErrors.operations = requestMessage(operationsResult.reason, "OPERATIONS_REFRESH_FAILED");
      setModuleErrors((current) => {
        const next = { ...current };
        for (const module of ["calendar", "journal", "strategyJournal", "operations"] as const) {
          if (nextErrors[module]) next[module] = nextErrors[module]; else delete next[module];
        }
        return next;
      });
    } finally { supportingRefreshInFlight.current = false; }
  }, []);

  const refreshResearch = useCallback(async (allowSourceRetry = true) => {
    if (researchRefreshInFlight.current) return;
    researchRefreshInFlight.current = true;
    const requestId = ++researchRequest.current;
    let generation = sourceGeneration.current;
    let sourceChangedDuringRead = false;
    try {
      const connectionSnapshot = await api.connection();
      if (generation !== sourceGeneration.current) { sourceChangedDuringRead = true; return; }
      const changed = acceptConnection(connectionSnapshot);
      generation = sourceGeneration.current;
      void refreshSupportingData(generation);
      if (changed || !streamConnected.current || Date.now() - lastStreamQuoteAt.current > 6_000) {
        void refreshCandlesRef.current();
        const nextQuote = await api.quote();
        if (generation !== sourceGeneration.current) { sourceChangedDuringRead = true; return; }
        acceptQuote(nextQuote);
      }
      const currentResearch = await api.research();
      if (!isDecisionAligned(currentResearch)) throw new Error("BOT_DECISION_SNAPSHOT_MISMATCH");
      if (generation !== sourceGeneration.current) { sourceChangedDuringRead = true; return; }
      if (requestId !== researchRequest.current) return;
      // Verify the broker again: an MT5 session may change while its windows are read.
      const verifiedConnection = await api.connection();
      if (generation !== sourceGeneration.current) { sourceChangedDuringRead = true; return; }
      if (connectionKey(verifiedConnection) !== connectionKey(connectionSnapshot)) {
        acceptConnection(verifiedConnection);
        sourceChangedDuringRead = true;
        throw new Error("SOURCE_CHANGED_DURING_RESEARCH");
      }
      if (currentResearch.symbol !== verifiedConnection.configured_symbol || (currentResearch.live_research_watch && currentResearch.live_research_watch.symbol !== currentResearch.symbol)) {
        throw new Error("RESEARCH_SOURCE_MISMATCH");
      }
      setResearch(currentResearch);
      setLiveWatch(currentResearch.live_research_watch);
      setModuleErrors((current) => { const { research: _resolved, ...remaining } = current; return remaining; });
    } catch (cause) {
      if (generation === sourceGeneration.current || requestMessage(cause, "") === "SOURCE_CHANGED_DURING_RESEARCH") {
        setModuleErrors((current) => ({ ...current, research: requestMessage(cause, "RESEARCH_REFRESH_FAILED") }));
      }
    } finally {
      researchRefreshInFlight.current = false;
      const completedReviewPending = researchReviewPending.current;
      researchReviewPending.current = false;
      // Follow a changed source immediately, but never spin on a flapping terminal.
      if (sourceChangedDuringRead && allowSourceRetry) void refreshResearchRef.current(false);
      else if (completedReviewPending) void refreshResearchRef.current();
    }
  }, [acceptConnection, acceptQuote, refreshSupportingData]);

  const refreshSnapshot = useCallback(async () => {
    if (snapshotRefreshInFlight.current) { snapshotRefreshPending.current = true; return; }
    snapshotRefreshInFlight.current = true;
    const requestId = ++snapshotRequest.current;
    const requestedFrame = currentTimeframe.current;
    let generation = sourceGeneration.current;
    try {
      const connectionSnapshot = await api.connection();
      if (generation !== sourceGeneration.current) return;
      acceptConnection(connectionSnapshot);
      generation = sourceGeneration.current;
      void refreshSupportingData(generation);
      void refreshResearchRef.current();
      const strategyVersion = strategyWriteVersion.current;
      // Independent modules must not hold fast settings/history behind a slow
      // validation query. Apply each response within the same source/request scope.
      const currentScope = () => requestId === snapshotRequest.current && generation === sourceGeneration.current;
      function receiveOptional<T>(module: OptionalSnapshotModule, request: Promise<T>, fallback: string, apply: (value: T) => void) {
        void request.then((value) => {
          if (!currentScope()) return;
          apply(value);
          setModuleErrors((current) => { const next = { ...current }; delete next[module]; return next; });
        }).catch((cause: unknown) => {
          if (currentScope()) setModuleErrors((current) => ({ ...current, [module]: requestMessage(cause, fallback) }));
        });
      }
      receiveOptional("signalHistory", api.signalHistory(), "SIGNAL_HISTORY_REFRESH_FAILED", acceptSignalHistory);
      receiveOptional("strategySettings", api.strategySettings(), "STRATEGY_SETTINGS_REFRESH_FAILED", (value) => {
        if (strategyVersion === strategyWriteVersion.current && !strategyWriteInFlight.current) setStrategySettings(value);
      });
      receiveOptional("validation", api.validation(), "VALIDATION_REFRESH_FAILED", setValidation);
      receiveOptional("settings", api.settings(), "SETTINGS_REFRESH_FAILED", (value) => {
          setLocalSettings(value);
          if (!contextDraftLoaded.current) {
            setContextDraft({ dxy_symbol: value.dxy_symbol ?? "", us10y_symbol: value.us10y_symbol ?? "", wti_symbol: value.wti_symbol ?? "", volatility_symbol: value.volatility_symbol ?? "" });
            contextDraftLoaded.current = true;
          }
      });
      const [currentQuote, currentCandles] = await Promise.all([api.quote(), api.candles(requestedFrame, chartWindowLimits[requestedFrame] ?? 300)]);
      if (requestId !== snapshotRequest.current || generation !== sourceGeneration.current) return;
      acceptQuote(currentQuote);
      if (currentCandles.timeframe === currentTimeframe.current && currentCandles.symbol === currentConnection.current?.configured_symbol) {
        setCandles((previous) => previous && Date.parse(previous.observed_at_utc) > Date.parse(currentCandles.observed_at_utc) ? previous : currentCandles);
      }
      setError(null);
      snapshotRecoveryNeeded.current = false;
    } catch (cause) {
      if (requestId === snapshotRequest.current && generation === sourceGeneration.current) {
        snapshotRecoveryNeeded.current = true;
        setError(requestMessage(cause, "REQUEST_FAILED"));
      }
    }
    finally {
      snapshotRefreshInFlight.current = false; setLoading(false);
      if (snapshotRefreshPending.current) {
        snapshotRefreshPending.current = false;
        void refreshSnapshotRef.current();
      }
    }
  }, [acceptConnection, acceptQuote, refreshSupportingData]);

  useEffect(() => { currentTimeframe.current = timeframe; refreshCandlesRef.current = refreshCandles; refreshSnapshotRef.current = refreshSnapshot; refreshResearchRef.current = refreshResearch; }, [refreshCandles, refreshResearch, refreshSnapshot, timeframe]);
  useEffect(() => { void refreshSnapshot(); }, [refreshSnapshot]);
  useEffect(() => {
    setCandles((previous) => previous?.timeframe === timeframe ? previous : null);
    void refreshCandles();
  }, [refreshCandles, timeframe]);
  useEffect(() => { const id = window.setInterval(() => setNow(new Date()), 1_000); return () => window.clearInterval(id); }, []);
  useEffect(() => {
    const restoreView = () => setActiveView(workspaceViewFromUrl());
    window.addEventListener("popstate", restoreView);
    return () => window.removeEventListener("popstate", restoreView);
  }, []);
  const navigateView = (view: WorkspaceView) => {
    if (view === activeView) return;
    const url = new URL(window.location.href);
    if (view === "desk") url.searchParams.delete("view");
    else url.searchParams.set("view", view);
    window.history.pushState(null, "", url);
    setActiveView(view);
  };
  useEffect(() => {
    if (marketReviewView !== "open") return;
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMarketReviewView("closed");
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [marketReviewView]);
  useEffect(() => {
    let socket: WebSocket | null = null;
    let retryTimer: number | undefined;
    let retryDelay = 1_000;
    let stopped = false;
    const connect = () => {
      const activeSocket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws/live`);
      socket = activeSocket;
      activeSocket.onopen = () => {
        if (stopped || activeSocket !== socket) return;
        streamConnected.current = true;
        latestSequence.current = 0; retryDelay = 1_000;
        activeSocket.send("snapshot-ready");
        void refreshSnapshotRef.current();
      };
      activeSocket.onmessage = (event) => {
        if (stopped || activeSocket !== socket) return;
        let update: LiveEvent;
        try { update = JSON.parse(event.data) as LiveEvent; } catch { return; }
        if (!update?.payload) return;
        if (!Number.isInteger(update.sequence) || update.sequence <= latestSequence.current) return;
        latestSequence.current = update.sequence;
        if (update.type === "quote") {
          const incoming = update.payload as Quote;
          if (incoming.symbol !== currentConnection.current?.configured_symbol) return;
          const fresh = isQuoteFresh(incoming, Date.now());
          if (fresh) {
            lastStreamQuoteAt.current = Date.now();
            if (!streamSourceLive.current) snapshotRecoveryNeeded.current = true;
          }
          streamSourceLive.current = fresh;
          acceptQuote(incoming);
          if (incoming.data_status === "LIVE" && snapshotRecoveryNeeded.current && Date.now() >= snapshotRecoveryAfter.current) {
            snapshotRecoveryNeeded.current = false;
            snapshotRecoveryAfter.current = Date.now() + 10_000;
            void refreshSnapshotRef.current();
          }
          if (currentTimeframe.current !== "M5") void refreshCandlesRef.current();
        }
        if (update.type === "bar_update" && currentTimeframe.current === "M5") {
          const bar = update.payload as BarEvent;
          if (bar.symbol !== currentConnection.current?.configured_symbol || bar.timeframe !== "M5" || !bar.candle) return;
          setCandles((current) => current?.timeframe === "M5" && current.symbol === bar.symbol && Date.parse(current.observed_at_utc) <= Date.parse(update.observed_at_utc) ? { ...current, data_status: bar.data_status, reason_codes: bar.reason_codes, observed_at_utc: update.observed_at_utc, candles: mergeFormingCandle(current.candles, bar.candle) } : current);
        }
        if (update.type === "bar_closed" && (update.payload as BarEvent).symbol === currentConnection.current?.configured_symbol) {
          void refreshCandlesRef.current();
          void refreshResearchRef.current();
        }
        if (update.type === "research_reviewed") {
          const review = update.payload as ResearchReviewEvent;
          if (review.symbol === currentConnection.current?.configured_symbol && review.broker_server === currentConnection.current?.broker_server) {
            if (researchRefreshInFlight.current) researchReviewPending.current = true;
            else void refreshResearchRef.current();
          }
        }
        if (update.type === "provider_status" || (update.type === "heartbeat" && ["SOURCE_ERROR", "DISCONNECTED", "STALE", "MARKET_CLOSED"].includes(update.payload.data_status))) {
          streamSourceLive.current = false;
          const status = update.payload.data_status;
          setQuoteBuffer((previous) => ({ latest: previous.latest ? { ...previous.latest, data_status: status, reason_codes: update.payload.reason_codes } : null, previous: null }));
          void refreshSnapshotRef.current();
        }
      };
      activeSocket.onclose = () => {
        if (stopped || activeSocket !== socket) return;
        streamConnected.current = false;
        streamSourceLive.current = false;
        setQuoteBuffer((previous) => ({ latest: previous.latest?.data_status === "LIVE" ? { ...previous.latest, data_status: "STALE", reason_codes: ["LIVE_STREAM_DISCONNECTED"] } : previous.latest, previous: null }));
        setModuleErrors((current) => ({ ...current, research: "LIVE_STREAM_DISCONNECTED; reconnecting with AJAX fallback" }));
        retryTimer = window.setTimeout(connect, retryDelay);
        retryDelay = Math.min(retryDelay * 2, 15_000);
      };
    };
    connect();
    return () => { stopped = true; streamConnected.current = false; if (retryTimer) window.clearTimeout(retryTimer); socket?.close(); };
  }, [acceptQuote]);
  useEffect(() => { const id = window.setInterval(() => void refreshResearchRef.current(), LIVE_RESEARCH_REFRESH_MS); return () => window.clearInterval(id); }, []);
  useEffect(() => {
    const id = window.setInterval(async () => {
      if (historyRefreshInFlight.current) return;
      historyRefreshInFlight.current = true;
      try {
        acceptSignalHistory(await api.signalHistory());
        setModuleErrors((current) => { const { signalHistory: _resolvedHistoryError, ...remaining } = current; return remaining; });
      } catch (cause) {
        setModuleErrors((current) => ({ ...current, signalHistory: requestMessage(cause, "SIGNAL_HISTORY_REFRESH_FAILED") }));
      } finally {
        historyRefreshInFlight.current = false;
      }
    }, 5_000);
    return () => window.clearInterval(id);
  }, []);
  useEffect(() => {
    const broker = connection?.broker_server;
    const symbol = connection?.configured_symbol;
    if (!signalHistory || !broker || !symbol) return;
    const latest = latestAutomaticSignal(signalHistory.entries, broker, symbol);
    const key = `pyontrading.signal.cursor.v1.${encodeURIComponent(broker)}.${encodeURIComponent(symbol)}`;
    if (!(key in signalCursors.current)) {
      let stored: string | null = null;
      try { stored = window.localStorage.getItem(key); } catch { /* Keep an in-tab cursor. */ }
      signalCursors.current[key] = stored ?? latest?.signal_id ?? "";
      if (stored === null) {
        try { window.localStorage.setItem(key, signalCursors.current[key]!); } catch { /* Keep an in-tab cursor. */ }
      }
    }
    if (!latest) return;
    const alertTime = Date.now();
    const sourceReady = connection?.terminal_connected === true && connection.data_status === "LIVE" && isQuoteFresh(quote, alertTime);
    const { alert, nextCursor } = signalAlertTransition(signalHistory.entries, signalCursors.current[key], broker, symbol, alertTime, sourceReady);
    if (nextCursor !== null && nextCursor !== signalCursors.current[key]) {
      signalCursors.current[key] = nextCursor;
      try { window.localStorage.setItem(key, nextCursor); } catch { /* Alerts still work in this tab. */ }
    }
    if (alert) {
      setNewSignal(alert);
      if (typeof Notification !== "undefined" && Notification.permission === "granted") {
        const levels = alert.reference_levels!;
        try { new Notification(`PyonTrading ${alert.decision.replace("_", " ")}`, { body: `${alert.symbol} · Entry ${levels.entry.toFixed(2)} · Stop ${levels.stop_loss.toFixed(2)} · TP1 ${levels.take_profit_1.toFixed(2)} · TP2 ${levels.take_profit_2.toFixed(2)}. Unvalidated research only.`, tag: alert.signal_id }); }
        catch { /* The in-app alert remains available. */ }
      }
    }
  }, [signalHistory, connection, quote]);
  const enableDesktopAlerts = async () => {
    if (typeof Notification === "undefined" || Notification.permission !== "default") return;
    try { setDesktopPermission(await Notification.requestPermission()); }
    catch { setDesktopPermission("denied"); }
  };

  const saveSymbol = async (symbol: string) => {
    try {
      const saved = await api.updateSettings({ symbol, timezone: "Asia/Manila", max_risk_percent: localSettings?.max_risk_percent ?? 0.5 }, operatorToken);
      setLocalSettings(saved);
      setError(null);
      await refreshSnapshot();
    } catch (cause) { setError(requestMessage(cause, "SYMBOL_SAVE_FAILED")); }
  };
  const analyzeMarket = async () => {
    if (analyzingMarket) return;
    const generation = sourceGeneration.current;
    setAnalyzingMarket(true);
    setReviewSaveError(null);
    try {
      const result = await api.analyzeResearch(operatorToken);
      if (generation !== sourceGeneration.current) return;
      setModalAnalysis(result);
      setMarketReviewView("open");
      void api.signalHistory().then((next) => { if (generation === sourceGeneration.current) acceptSignalHistory(next); }).catch(() => undefined);
      setError(null);
    } catch (cause) { if (generation === sourceGeneration.current) setReviewSaveError(cause instanceof Error ? cause.message : "MARKET_ANALYSIS_FAILED"); }
    finally { if (generation === sourceGeneration.current) setAnalyzingMarket(false); }
  };
  const runBacktest = async () => {
    if (runningBacktest) return;
    const generation = sourceGeneration.current;
    setRunningBacktest(true);
    try {
      const result = await api.runBacktest(operatorToken);
      if (generation !== sourceGeneration.current) return;
      setBacktest(result);
      setError(null);
    } catch (cause) { if (generation === sourceGeneration.current) setError(cause instanceof Error ? cause.message : "BACKTEST_FAILED"); }
    finally { if (generation === sourceGeneration.current) setRunningBacktest(false); }
  };
  const checkSources = useCallback(async () => {
    if (sourceCheckFlight.current) return;
    const controller = new AbortController();
    sourceCheckFlight.current = controller;
    const generation = sourceGeneration.current;
    setCheckingSources(true);
    try {
      const result = await api.sourceCapabilities(controller.signal);
      if (generation !== sourceGeneration.current || controller.signal.aborted) return;
      if (result.symbol !== currentConnection.current?.configured_symbol || (result.broker_server !== currentConnection.current?.broker_server && !(result.broker_server === null && result.data_status === "SOURCE_ERROR"))) {
        setSourceCapabilities(null); setSourceCheckError("Source changed during the check. Check sources again."); return;
      }
      setSourceCapabilities(result);
      setSourceCheckError(null);
    } catch (cause) { if (generation === sourceGeneration.current && !controller.signal.aborted) setSourceCheckError(requestMessage(cause, "SOURCE_CAPABILITY_CHECK_FAILED")); }
    finally { if (sourceCheckFlight.current === controller) { sourceCheckFlight.current = null; setCheckingSources(false); } }
  }, []);
  useEffect(() => {
    if (activeView !== "settings" || !connection) return;
    void checkSources();
    const id = window.setInterval(() => { if (!document.hidden) void checkSources(); }, 30_000);
    return () => { window.clearInterval(id); sourceCheckFlight.current?.abort(); sourceCheckFlight.current = null; setCheckingSources(false); };
  }, [activeView, connection?.broker_server, connection?.configured_symbol, connection?.terminal_connected, checkSources]);
  useEffect(() => {
    if (activeView !== "monitoring" && activeView !== "research") return;
    let request: AbortController | null = null;
    const refresh = async () => {
      if (request) return;
      const current = new AbortController(); request = current;
      try {
        const status = await api.pipeline(current.signal);
        if (!current.signal.aborted) { setPipelineStatus(status); setPipelineStatusError(null); }
      } catch (cause) {
        if (!current.signal.aborted) setPipelineStatusError(requestMessage(cause, "PIPELINE_STATUS_FAILED"));
      } finally { if (request === current) request = null; }
    };
    void refresh();
    const id = window.setInterval(refresh, 5_000);
    return () => { window.clearInterval(id); request?.abort(); };
  }, [activeView]);
  const controlPipeline = async (enabled: boolean) => {
    if (!operatorToken.trim()) { setMonitoringError("OPERATOR_TOKEN_REQUIRED"); return; }
    setUpdatingPipeline(true);
    try {
      setPipelineStatus(await api.setPipelineEnabled(enabled, operatorToken));
      setMonitoringError(null);
    } catch (cause) { setMonitoringError(requestMessage(cause, "PIPELINE_CONTROL_FAILED")); }
    finally { setUpdatingPipeline(false); }
  };
  const toggleChartOverlay = (overlay: ChartOverlayKey) => setChartOverlays((current) => ({ ...current, [overlay]: !current[overlay] }));
  const saveCrossMarketContext = async () => {
    if (contextWriteInFlight.current || !localSettings || moduleErrors.settings) return;
    contextWriteInFlight.current = true;
    const generation = sourceGeneration.current;
    setSavingContext(true);
    setContextSaveError(null); setContextSaveNotice(null);
    try {
      const saved = await api.updateSettings({
        timezone: "Asia/Manila",
        max_risk_percent: localSettings?.max_risk_percent ?? 0.5,
        dxy_symbol: contextDraft.dxy_symbol.trim() || null,
        us10y_symbol: contextDraft.us10y_symbol.trim() || null,
        wti_symbol: contextDraft.wti_symbol.trim() || null,
        volatility_symbol: contextDraft.volatility_symbol.trim() || null,
      }, operatorToken);
      if (generation !== sourceGeneration.current) return;
      setLocalSettings(saved);
      setContextDraft({ dxy_symbol: saved.dxy_symbol ?? "", us10y_symbol: saved.us10y_symbol ?? "", wti_symbol: saved.wti_symbol ?? "", volatility_symbol: saved.volatility_symbol ?? "" });
      contextDraftLoaded.current = true;
      setContextSaveNotice("Context settings saved. Usability still depends on fresh quotes and completed history.");
      await Promise.all([refreshSnapshot(), checkSources()]);
    } catch (cause) { if (generation === sourceGeneration.current) setContextSaveError(requestMessage(cause, "CONTEXT_SYMBOL_SAVE_FAILED")); }
    finally { contextWriteInFlight.current = false; if (generation === sourceGeneration.current) setSavingContext(false); }
  };
  const toggleStrategy = async (strategyId: ConfigurableStrategyId, enabled: boolean) => {
    if (strategyWriteInFlight.current) return;
    if (!operatorToken.trim()) { setStrategySaveError("Enter the local operator token to change a rule. It is not your broker password."); return; }
    const generation = sourceGeneration.current;
    strategyWriteInFlight.current = true;
    strategyWriteVersion.current++;
    setUpdatingStrategy(strategyId);
    try {
      const saved = await api.updateStrategySetting(strategyId, enabled, operatorToken);
      if (generation !== sourceGeneration.current) return;
      setStrategySettings(saved);
      setStrategySaveError(null);
      await refreshSnapshot();
    } catch (cause) { if (generation === sourceGeneration.current) setStrategySaveError(requestMessage(cause, "STRATEGY_SETTING_SAVE_FAILED")); }
    finally { strategyWriteInFlight.current = false; if (generation === sourceGeneration.current) setUpdatingStrategy(null); }
  };
  const forming = candles?.candles.find((candle) => !candle.completed);
  const completedCandleCount = candles?.candles.filter((candle) => candle.completed).length ?? 0;
  const formingCandleCount = candles?.candles.filter((candle) => !candle.completed).length ?? 0;
  const chartContext = candles?.candles.length
    ? `${timeframe} broker-candle data · ${completedCandleCount} completed${formingCandleCount ? ` · ${formingCandleCount} forming` : ""}`
    : `${timeframe} broker-candle data · ${candles?.data_status ?? "AWAITING"}`;
  const latestEvaluation = journal?.evaluations[0];
  const latestStrategyEvent = strategyJournal?.events[0];
  const latestObservationIsDataOnly = latestEvaluation?.evaluation_type === "DATA_OBSERVATION";
  const latestObservationTitle = latestObservationIsDataOnly ? "M5 CANDLE RECORDED" : latestEvaluation?.market_state ?? "Awaiting M5 close";
  const latestObservationCode = latestObservationIsDataOnly
    ? "DATA OBSERVATION ONLY / NO ORDER EXECUTION"
    : latestEvaluation?.reason_codes[0] ?? journal?.reason_codes[0] ?? "AWAITING_COMPLETED_CANDLE";
  const bots = research?.bots ?? [];
  const botCoordination = useMemo(() => {
    const liveBots = bots.filter((bot) => bot.data_status === "LIVE").length;
    const blockedBots = bots.filter((bot) => bot.state === "BLOCKED").length;
    const notConfiguredBots = bots.filter((bot) => bot.state !== "BLOCKED" && bot.data_status === "NOT_CONFIGURED").length;
    const degradedBots = bots.filter((bot) => bot.state !== "BLOCKED" && bot.data_status !== "LIVE" && bot.data_status !== "NOT_CONFIGURED").length;
    const ensemble = research?.strategy_ensemble;
    return {
      totalBots: bots.length,
      liveBots,
      blockedBots,
      notConfiguredBots,
      degradedBots,
      agreementCount: ensemble?.agreement_count ?? null,
      requiredAgreementCount: ensemble?.required_agreement_count ?? null,
      ensembleDecision: ensemble?.decision ?? null,
    };
  }, [bots, research]);
  const professional = research?.professional_analysis;
  const displayTime = useMemo(() => new Intl.DateTimeFormat("en-PH", { hour: "2-digit", minute: "2-digit", second: "2-digit", timeZone: "Asia/Manila", hour12: true }).format(now), [now]);
  const setupRequired = connection && (!connection.terminal_connected || !connection.configured_symbol);
  const fittedDesk = activeView === "desk" && !setupRequired && !loading && !!candles?.candles.length;
  const currentSession = tradingSession(now);
  const activeOverlayCount = Object.values(chartOverlays).filter(Boolean).length;
  const quoteFresh = isQuoteFresh(quote, now.getTime());
  const quoteStatus = quote?.data_status === "LIVE" && !quoteFresh ? "STALE" : quote?.data_status ?? connection?.data_status ?? "CONNECTING";
  const feedLabel = marketStatusLabel(quoteStatus, quote?.reason_codes);
  const feedNotice = marketFeedNotice(quote, now.getTime());
  const recordedChart = candles?.source.startsWith("MT5_LOCAL_ARCHIVE") ?? false;
  const quoteAgeSeconds = quote?.observed_at_utc ? (now.getTime() - Date.parse(quote.observed_at_utc)) / 1_000 : null;
  const researchCoverage = pipelineStatus?.coverage;
  const researchCoverageLabel = !researchCoverage ? "Research unverified"
    : researchCoverage.state === "SOURCE_UNAVAILABLE" && quoteStatus === "MARKET_CLOSED" ? "Awaiting market"
    : researchCoverage.state === "CURRENT" || researchCoverage.state === "CURRENT_WITH_GAPS" ? "Research current"
      : researchCoverage.state === "NO_ARCHIVE" || researchCoverage.state === "SOURCE_IDENTITY_UNAVAILABLE" || researchCoverage.state === "NO_RESEARCH_HISTORY" ? "Research unavailable" : "Research stale";

  return <main className={`workstation${fittedDesk ? " market-desk-page" : ""}`}>
    <a className="skip-link" href="#workspace-content">Skip to workspace</a>
    <header className="topbar">
      <div className="brand"><div className="brand-mark">P2</div><div><strong>PyonTrading</strong><span>MARKET DATA & SIGNAL RESEARCH</span></div></div>
      <div className="instrument"><span>INSTRUMENT</span><strong>{connection?.configured_symbol ?? "SYMBOL NOT SELECTED"}</strong><small>{connection?.broker_server ?? "MT5 connection required"}</small></div>
      <div className="quotes"><div><span>BID</span><strong>{price(quoteFresh ? quote?.bid ?? null : null)}</strong></div><div><span>ASK</span><strong>{price(quoteFresh ? quote?.ask ?? null : null)}</strong></div><div><span>SPREAD</span><strong>{quoteFresh && quote?.spread_points != null ? `${quote.spread_points.toFixed(1)} pt` : "—"}</strong></div></div>
      <div className="status-block" role="status"><span className={`status-dot ${statusTone(quoteStatus)}`} /><div><strong>{feedLabel}</strong><small>Observed: {pht(quote?.observed_at_utc ?? null)} PHT · {age(quoteAgeSeconds !== null && Number.isFinite(quoteAgeSeconds) ? Math.max(0, quoteAgeSeconds) : null)}{quote?.timestamp_normalized ? ` · Broker clock +${(quote.broker_clock_offset_seconds ?? 0) / 3600}h normalized` : ""}</small></div></div>
      <div className="clock">
        <div className="session-clock" role="status" aria-label="Current trading session" title="Indicative FX sessions, calculated from city-local business hours and daylight saving. Not broker symbol availability or a holiday calendar."><span>{currentSession.overlap ? "SESSION OVERLAP" : "TRADING SESSION"}</span><strong>{currentSession.label}</strong></div>
        <div className="local-clock"><span>PHILIPPINES TIME</span><strong>{displayTime}</strong></div>
      </div>
    </header>

    {error && !fittedDesk && <div className="error-strip" role="alert">Unable to refresh broker data: {error}. No price has been substituted.</div>}
    {loading && <div className="loading-strip">Checking local MT5 terminal…</div>}
    {setupRequired && <ConnectionWizard connection={connection} onRetry={() => void refreshSnapshot()} onSave={saveSymbol} operatorToken={operatorToken} onTokenChange={setOperatorToken} />}
    <nav className="desk-navigation" aria-label="Workstation sections">
      <div className="desk-navigation-links">
        {workspaceViews.map((view) => <button key={view.id} type="button" className={activeView === view.id ? "active" : ""} aria-current={activeView === view.id ? "page" : undefined} onClick={() => navigateView(view.id)}>{view.label}</button>)}
      </div>
      <span className="desk-boundary">Research only · no order execution</span>
    </nav>

    <div id="workspace-content" tabIndex={-1} className={`workspace-content${activeView === "desk" ? " market-layout" : ""}`}>
    <section id="market-desk" className={`workspace-grid ${activeView === "research" ? "research-workspace" : "desk-workspace"}`} hidden={activeView !== "desk" && activeView !== "research"}>
      <section className="chart-panel panel" hidden={activeView !== "desk"}>
        <div className="chart-command-bar">
        <div className="panel-heading"><div className="chart-title" title={chartContext}><h1>{connection?.configured_symbol ?? "XAUUSD"} <small>· {timeframe}</small></h1></div><div className="source-chip">{recordedChart ? candles?.source === "MT5_LOCAL_ARCHIVE_M5_AGGREGATE" ? "MT5 · RECORDED M5 → M30" : "MT5 · RECORDED HISTORY" : `MT5 · ${quoteStatus === "LIVE" ? candles?.data_status ?? "AWAITING" : feedLabel}`}</div></div>
        <div className="chart-toolbar">
          <nav className="timeframes" aria-label="Chart timeframe">{frames.map((frame) => <button key={frame} className={frame === timeframe ? "selected" : ""} onClick={() => setTimeframe(frame)}>{frame}</button>)}</nav>
          <details className="chart-options"><summary>Indicators <span>{activeOverlayCount} active</span></summary><div className="chart-tools" aria-label="Chart overlay controls"><div>{(Object.keys(chartOverlayLabels) as ChartOverlayKey[]).map((overlay) => <button key={overlay} type="button" aria-pressed={chartOverlays[overlay]} onClick={() => toggleChartOverlay(overlay)}>{chartOverlayLabels[overlay]}</button>)}</div><small>Descriptive research context from completed broker candles.</small></div></details>
        </div>
        </div>
        {candles?.candles.length ? <><div className="chart-stage">
          {(feedNotice || (error && fittedDesk)) && <div className="market-feed-notice"><p role={error && fittedDesk ? "alert" : "status"} aria-label="Market feed status">{error && fittedDesk ? `Unable to refresh broker data: ${error}. No price has been substituted.` : feedNotice}</p><details className="source-recovery"><summary>Source help &amp; retry</summary><p>Keep MT5 open and check its connection indicator. Confirm the exact symbol in Market Watch. During a closed market, wait for ticks to resume; do not change the clock offset.</p><p>For a local diagnosis, open <code>Check-Market-Source.bat</code> in your project folder. It does not change settings or place orders.</p><button type="button" className="quiet-button" onClick={() => void refreshSnapshot()} disabled={loading}>Check source</button></details></div>}
          {activeView === "desk" && <DeferredPanel label="broker chart"><PriceChart candles={candles.candles} timeframe={timeframe} overlays={chartOverlays} brokerServer={connection?.broker_server ?? null} symbol={candles.symbol ?? connection?.configured_symbol ?? null} /></DeferredPanel>}
        </div><div className="chart-footer"><span>Completed candles: {completedCandleCount}</span><span className="forming">{recordedChart ? `RECORDED ${timeframe} · ${candles.source_timestamp_utc ? new Date(candles.source_timestamp_utc).toLocaleString("en-PH", { timeZone: "Asia/Manila", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : "Unknown time"} PHT` : forming ? `${quoteStatus === "LIVE" ? `FORMING ${timeframe}` : `LAST ${timeframe} BAR`} · ${utc(forming.open_time_utc)} UTC` : `NO FORMING ${timeframe} BAR`}</span><a href="https://www.tradingview.com/" target="_blank" rel="noreferrer">Charting by TradingView</a></div></> : <div className="chart-empty"><div className="empty-icon">×</div><h2>{quote?.reason_codes.includes("BROKER_CLOCK_CALIBRATION_PENDING") ? "Waiting for broker clock verification" : "No broker candles available"}</h2><p>{feedNotice ?? candles?.reason_codes[0] ?? "Connect MT5 and select your exact broker symbol to request real candles."}</p><p>No verified same-broker archive is available for this timeframe. Keep MT5 open; source checks retry automatically.</p><button type="button" className="quiet-button" onClick={() => void refreshSnapshot()} disabled={loading}>Check source</button><p>Need help? Open <code>Check-Market-Source.bat</code> in the project folder.</p></div>}
      </section>

      <aside className={`research-panel panel ${activeView === "research" ? "research-view" : "desk-view"}`}>
        <LiveResearchWatch watch={liveWatch} quote={quote} quoteFresh={quoteFresh} nowMs={now.getTime()} moduleError={moduleErrors.research} calendarReport={research?.bots.find((bot) => bot.bot_id === "calendar")} coordination={botCoordination} onSaveReview={() => void analyzeMarket()} savingReview={analyzingMarket} reviewError={reviewSaveError} onOpenNetwork={activeView === "desk" ? () => navigateView("research") : undefined} />
        {activeView === "research" && <ResearchBotNetwork bots={bots} professional={research?.professional_analysis ?? null} research={research}
          outcomeSummary={signalHistory?.broker_server === connection?.broker_server && !moduleErrors.signalHistory ? signalHistory?.outcome_summary : null}
          pipeline={pipelineStatus} error={pipelineStatusError} nowMs={now.getTime()}
          onSources={() => navigateView("settings")} onMonitoring={() => navigateView("monitoring")} />}
      </aside>
    </section>

    {activeView !== "desk" && activeView !== "research" && <header className="view-heading">{activeView !== "history" && <span className="eyebrow">WORKSTATION AREA</span>}<h2>{workspaceViews.find((view) => view.id === activeView)?.label}</h2><p>{activeView === "monitoring" ? "Collection, analyst coordination, signal publication and outcome monitoring. No account trading." : activeView === "validation" ? "Chronological research, paper evidence, and source-labelled limitations." : activeView === "history" ? "Published signals, price outcomes and saved reviews." : "Local source, context, and rule configuration."}</p></header>}
    {activeView === "research" && <DeferredPanel label="market scanner"><MarketScannerPanel key={connectionKey(connection)} /></DeferredPanel>}
    <section className={`lower-grid ${activeView}-grid`} hidden={activeView === "research"}>
      <article className="panel lower-card monitoring-controller-card" aria-label="Research monitoring controller" hidden={activeView !== "monitoring"}>
        <span className="eyebrow">BACKGROUND RESEARCH</span>
        <h2>{pipelineStatus?.state === "RUNNING" ? "Research running" : pipelineStatus?.state === "PAUSED" ? "Research paused" : pipelineStatus?.state === "PAUSING" ? "Pausing research" : pipelineStatus?.state === "STOPPED" ? "Worker stopped" : "Checking worker"}</h2>
        <p>Completed-candle collection, research jobs, and outcome labels run in the background. Pausing takes effect after any active cycle finishes.</p>
        <dl className="monitoring-facts"><div><dt>Symbol</dt><dd>{pipelineStatus?.symbol ?? "Not selected"}</dd></div><div><dt>Last cycle</dt><dd>{pipelineStatus?.last_cycle_at_utc ? `${pht(pipelineStatus.last_cycle_at_utc)} PHT` : "Not yet run"}</dd></div><div><dt>Worker error</dt><dd>{pipelineStatus?.last_error ?? "None reported"}</dd></div></dl>
        <form className="monitoring-controls" onSubmit={(event) => { event.preventDefault(); if (pipelineStatus && !updatingPipeline && pipelineStatus.state !== "PAUSING" && pipelineStatus.state !== "STOPPED") void controlPipeline(!pipelineStatus.enabled); }}>
          <label className="operator-token-field">Local operator token<input type="password" value={operatorToken} onChange={(event) => setOperatorToken(event.target.value)} autoComplete="off" placeholder="Required to change worker state" /></label>
          <button type="submit" className="analyze-button" disabled={!pipelineStatus || updatingPipeline || pipelineStatus.state === "PAUSING" || pipelineStatus.state === "STOPPED"}>{updatingPipeline ? "Updating…" : pipelineStatus?.state === "STOPPED" ? "Restart app to recover worker" : pipelineStatus?.enabled ? "Pause research" : "Resume research"}</button>
          <small>Local operator token required for changes. Kept in memory only; never saved by this browser.</small>
          {(pipelineStatusError || monitoringError) && <p className="module-error" role="alert">{monitoringError ?? pipelineStatusError}</p>}
        </form>
        <section className="research-coverage" aria-label="Research coverage">
          <div className="research-coverage-heading"><strong>Research health</strong><div className="research-coverage-states"><span>{quoteStatus === "LIVE" ? "Quote live" : `Quote ${quoteStatus.toLowerCase().replaceAll("_", " ")}`}</span>{researchCoverage?.worker_health && <span className={researchCoverage.worker_health === "RUNNING" ? "" : "attention"}>Worker {researchCoverage.worker_health.toLowerCase()}</span>}</div></div>
          <div className="research-coverage-summary"><strong>{researchCoverageLabel}</strong><span>{researchCoverage?.publication_state === "BLOCKED" ? "Publication blocked" : researchCoverage ? "Signal proof still required" : "Publication status unavailable"}</span></div>
          {researchCoverage ? <details className="monitoring-archive-details"><summary>Archive timestamps &amp; historical gaps</summary><dl className="monitoring-facts"><div><dt>Last archived M5 open</dt><dd>{researchCoverage.latest_completed_m5_open_utc ? `${pht(researchCoverage.latest_completed_m5_open_utc)} PHT` : "Unavailable"}</dd></div><div><dt>Last decision M5 open</dt><dd>{researchCoverage.latest_decision_m5_open_utc ? `${pht(researchCoverage.latest_decision_m5_open_utc)} PHT` : "None"}</dd></div><div><dt>Historical coverage</dt><dd>{researchCoverage.unprocessed_archived_bars} archived bars without decisions</dd></div></dl><small>Legacy runs did not retain broker identity. Backfilled bars are historical evidence, not live signals.</small></details> : <p>Coverage details are not available from this worker version.</p>}
        </section>
        <MonitoringPower active={activeView === "monitoring"} operatorToken={operatorToken} />
        <dl className="monitoring-facts"><div><dt>Cost evidence</dt><dd>{validation?.cost_status.replaceAll("_", " ") ?? "Unavailable"}</dd></div><div><dt>Calibration</dt><dd>{validation?.calibration_state.replaceAll("_", " ") ?? "Unavailable"}</dd></div></dl>
      </article>
      {activeView === "monitoring" && <AnalysisPipeline quoteStatus={quoteStatus} pipeline={pipelineStatus}
        research={moduleErrors.research ? null : research} nowMs={now.getTime()}
        history={!moduleErrors.signalHistory && signalHistory?.broker_server === connection?.broker_server && signalHistory?.symbol === connection?.configured_symbol ? signalHistory : null} />}
      <CalendarNews calendar={calendar} error={moduleErrors.calendar} active={activeView === "desk"} symbol={connection?.configured_symbol ?? null} brokerServer={connection?.broker_server ?? null} />
      <article className="panel lower-card journal-card" hidden={activeView !== "desk"}><span className="eyebrow">LATEST OBSERVATION</span><h2>{latestObservationTitle}</h2><p>{latestEvaluation ? <>Completed M5 candle recorded {pht(latestEvaluation.candle_open_utc)} PHT. This is evidence, not a signal.</> : "Completed M5 observations are retained locally when the broker supplies them."}</p><code>{latestObservationCode}</code></article>
      <SignalProofAuditPanel summary={validation} hidden={activeView !== "validation"} />
      {activeView === "validation" && <DeferredPanel label="research intelligence"><IntelligenceLab key={`${connection?.broker_server}|${connection?.configured_symbol}`} active broker={connection?.broker_server ?? null} symbol={connection?.configured_symbol ?? null} operatorToken={operatorToken} onTokenChange={setOperatorToken} referenceContext={research?.published_macro?.context_validation} fundingContext={research?.published_macro?.funding_context} currentSources={research?.published_macro?.reference_sources} /></DeferredPanel>}
      <article className="panel lower-card backtest-card" hidden={activeView !== "validation"}><span className="eyebrow">BACKTESTING LAB</span><div className="backtest-heading"><h2>Historical M5 research</h2><button type="button" className="analyze-button" onClick={() => void runBacktest()} disabled={runningBacktest}>{runningBacktest ? "Running…" : "Run backtest"}</button></div>{backtest ? <><p>{backtest.completed_candles} completed broker candles examined. {backtest.limitation}</p><ul className="backtest-results">{backtest.results.map((result) => <li key={result.strategy_id}><strong>{result.strategy_id.replaceAll("_", " ")}</strong><span>{result.completed_trials} trials · {result.observed_signals} observed</span></li>)}</ul><code>{backtest.reason_codes.join(" / ")}</code>{backtest.risk_analysis && <BacktestRiskPanel report={backtest.risk_analysis} />}</> : <p>Runs completed-candle research only. Results remain unavailable when broker history or execution-cost inputs are incomplete.</p>}</article>
      {activeView === "validation" && <DeferredPanel label="archive validation"><WalkForwardPanel hidden={false} broker={connection?.broker_server ?? null} symbol={connection?.configured_symbol ?? null} operatorToken={operatorToken} /></DeferredPanel>}
      <article className="panel lower-card" hidden={activeView !== "validation"}><span className="eyebrow">VOLUME & ORDER FLOW</span><h2>{professional?.volume_source_category.replaceAll("_", " ") ?? "CHECKING"}</h2><p>{professional ? `VWAP: ${professional.volume_momentum.vwap_basis.replaceAll("_", " ").toLowerCase()}. Profile: ${professional.volume_profile.state.replaceAll("_", " ")}. Genuine footprint/COMEX delta: ${professional.market_depth.source_category === "UNAVAILABLE" ? "unavailable" : "source retained"}.` : "Waiting for completed broker candles."}</p><code>{professional?.market_depth.reason_codes[0] ?? "SOURCE_CLASSIFICATION_PENDING"}</code></article>
      <article className="panel lower-card" hidden={activeView !== "validation"}><span className="eyebrow">STRATEGY JOURNAL</span><h2>{latestStrategyEvent?.state.replaceAll("_", " ") ?? "AWAITING M5 CLOSE"}</h2><p>{latestStrategyEvent ? `${latestStrategyEvent.strategy_id.replaceAll("_", " ")} · ${latestStrategyEvent.direction.replaceAll("_", " ")} · ${latestStrategyEvent.disposition.replaceAll("_", " ")}. This is an immutable research event, not a trade.` : "Completed-M5 strategy module observations will be journaled locally."}</p><code>{latestStrategyEvent?.reason_codes[0] ?? "APPEND_ONLY_RESEARCH_EVENTS"}</code></article>
      <article className="panel lower-card" hidden={activeView !== "validation"}><span className="eyebrow">PAPER VALIDATION</span><h2>{validation?.calibration_state ?? "CHECKING"}</h2><p>{validation ? validationSummaryExplanation(validation) : "Awaiting frozen completed-candle decisions."}</p><code>{validation?.reason_codes[0] ?? "CHRONOLOGICAL_LABELS_ONLY"}</code></article>
      <article className="panel lower-card" hidden={activeView !== "validation"}><span className="eyebrow">RESEARCH CONTROLS</span><h2>{operations?.kill_switch_enabled ? "PAPER STOPPED" : "PAPER RECORDING"}</h2><p>Manual promotion only. {operations?.daily_research_failure_count ?? 0} research job failures today. No real-money order execution exists in this application.</p><code>{operations?.alerts[0] ?? "NO_ORDER_EXECUTION"}</code></article>
      <SourceCapabilitiesPanel snapshot={sourceCapabilities} checking={checkingSources} error={sourceCheckError} onCheck={() => void checkSources()} hidden={activeView !== "settings"} />
      <article className="panel lower-card strategy-controls-card" hidden={activeView !== "settings"}>
        <span className="eyebrow">ANALYSIS RULES</span><h2>Local rule enablement</h2>
        <p>Three completed-candle votes feed the same analyst pipeline. At least two enabled rules must agree; disabling rules cannot improve validation or bypass risk checks.</p>
        <form onSubmit={(event) => event.preventDefault()}>
          <label className="operator-token-field">Local operator token<input type="password" value={operatorToken} onChange={(event) => setOperatorToken(event.target.value)} autoComplete="off" placeholder="Required for settings, saved reviews and experiments" aria-describedby="rule-control-help" /></label>
          <small id="rule-control-help">{strategySettings?.controls_available === false ? <>Controls are locked. Run <code>.venv\Scripts\python.exe scripts/configure-research-access.py</code> locally, read the private file it identifies, and restart the server. Existing analysis continues.</> : "Not your broker password. Used for settings, saved reviews, controls and backtests; kept in memory, not browser storage."}</small>
          {(strategySaveError || moduleErrors.strategySettings) && <p className="settings-feedback error" role="alert">{strategySaveError ?? moduleErrors.strategySettings}</p>}
          <ul className="strategy-settings-list">{strategySettings?.settings.map((setting) => <li key={setting.strategy_id}>
            <div><strong>{ruleDescriptions[setting.strategy_id].label}</strong><p>{ruleDescriptions[setting.strategy_id].description}</p><small>{setting.enabled ? "Enabled" : "Disabled"} · {setting.updated_at_utc ? `saved ${pht(setting.updated_at_utc)} PHT` : "default"}</small></div>
            <button type="button" aria-pressed={setting.enabled} onClick={() => void toggleStrategy(setting.strategy_id, !setting.enabled)} disabled={Boolean(updatingStrategy) || !strategySettings.controls_available || Boolean(moduleErrors.strategySettings)}>{updatingStrategy === setting.strategy_id ? "Saving…" : setting.enabled ? "Disable" : "Enable"}</button>
          </li>) ?? <li className="strategy-settings-empty">{moduleErrors.strategySettings ? "Rule state could not be verified." : "Loading rule controls for the selected symbol…"}</li>}</ul>
          {strategySettings && strategySettings.settings.filter((item) => item.enabled).length < 2 && <p className="settings-feedback" role="status">Fewer than two rules are enabled. Directional publication will remain withheld.</p>}
        </form>
      </article>
      <article className="panel lower-card context-setup-card" hidden={activeView !== "settings"}><details><summary><span className="eyebrow">OPTIONAL BROKER CONTEXT</span><h2>Configure exact MT5 context symbols</h2></summary><p>Only needed for cross-market comparisons. Use exact symbols supplied by this broker. Saving validates each symbol and adds valid symbols to Market Watch. Blank fields clear the feature; aliases are never guessed. This does not connect a trading account.</p><form className="context-form" onSubmit={(event) => { event.preventDefault(); void saveCrossMarketContext(); }}>
        <div className="context-symbol-grid">
          <label>Dollar index <input name="dxy_symbol" value={contextDraft.dxy_symbol} onChange={(event) => setContextDraft((current) => ({ ...current, dxy_symbol: event.target.value }))} placeholder="Exact MT5 DXY symbol" autoComplete="off" /></label>
          <label>US Treasury yield <input name="us10y_symbol" value={contextDraft.us10y_symbol} onChange={(event) => setContextDraft((current) => ({ ...current, us10y_symbol: event.target.value }))} placeholder="Exact MT5 10Y-yield symbol" autoComplete="off" /></label>
          <label>Oil context <input name="wti_symbol" value={contextDraft.wti_symbol} onChange={(event) => setContextDraft((current) => ({ ...current, wti_symbol: event.target.value }))} placeholder="Exact MT5 oil symbol" autoComplete="off" /></label>
          <label>Volatility index or proxy <input name="volatility_symbol" value={contextDraft.volatility_symbol} onChange={(event) => setContextDraft((current) => ({ ...current, volatility_symbol: event.target.value }))} placeholder="Exact MT5 volatility symbol" autoComplete="off" /></label>
        </div>
        {(contextSaveError || moduleErrors.settings) && <p className="settings-feedback error" role="alert">{contextSaveError ?? moduleErrors.settings}</p>}
        {contextSaveNotice && <p className="settings-feedback success" role="status">{contextSaveNotice}</p>}
        <div className="context-form-footer"><small>{!connection?.terminal_connected ? "Reconnect the market-data terminal before saving symbols." : "Context is supporting evidence, not proof that gold must move in a particular direction."}</small><button type="submit" className="analyze-button" disabled={savingContext || !localSettings || Boolean(moduleErrors.settings) || !connection?.terminal_connected}>{savingContext ? "Saving…" : "Save context"}</button></div>
      </form></details></article>
      <SignalHistoryPanel history={signalHistory} activeBroker={connection?.broker_server} activeSymbol={connection?.configured_symbol} error={moduleErrors.signalHistory ?? null} nowMs={now.getTime()} desktopPermission={desktopPermission} onEnableDesktopAlerts={() => void enableDesktopAlerts()} hidden={activeView !== "history"} />
    </section>
    </div>
    {newSignal && quoteFresh && connection?.terminal_connected && connection.data_status === "LIVE" && Date.parse(newSignal.expires_at_utc ?? "") > now.getTime() && <aside className="signal-alert" aria-label="New research signal" role="status">
      <span className="eyebrow">NEW SOURCE-CHECKED RESEARCH SIGNAL</span>
      <strong>{newSignal.decision.replace("_", " ")} · {newSignal.symbol}</strong>
      <p>Entry {newSignal.reference_levels ? newSignal.reference_levels.entry.toFixed(2) : "—"} · Stop {newSignal.reference_levels ? newSignal.reference_levels.stop_loss.toFixed(2) : "—"} · TP1 {newSignal.reference_levels ? newSignal.reference_levels.take_profit_1.toFixed(2) : "—"} · TP2 {newSignal.reference_levels ? newSignal.reference_levels.take_profit_2.toFixed(2) : "—"}</p>
      <small>Unvalidated research, not a win probability or order.</small>
      <div><button type="button" onClick={() => { navigateView("history"); setNewSignal(null); }}>View history</button><button type="button" onClick={() => setNewSignal(null)}>Dismiss</button></div>
    </aside>}
    {modalAnalysis && marketReviewView === "open" && <DeferredPanel label="market review"><MarketReviewModal analysis={modalAnalysis} onClose={() => setMarketReviewView("closed")} onMinimize={() => setMarketReviewView("minimized")} /></DeferredPanel>}
    {modalAnalysis && marketReviewView === "minimized" && <aside className="minimized-review" aria-label="Minimized market analysis">
      <div><span className="eyebrow">ANALYSIS READY</span><strong>{modalAnalysis.decision.replace("_", " ")}</strong></div>
      <button type="button" onClick={() => setMarketReviewView("open")}>Open</button>
      <button type="button" className="minimized-review-close" onClick={() => setMarketReviewView("closed")} aria-label="Close minimized market analysis">Close</button>
    </aside>}
  </main>;
}

