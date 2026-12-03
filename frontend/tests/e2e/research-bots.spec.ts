import { expect, test, type Page } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import { join, resolve } from "node:path";

const observed = "2026-10-22T11:00:00Z";

async function capturePhaseZeroBaseline(page: Page, projectName: string, name: string) {
  const capturePhase = process.env.CAPTURE_AFTER_REMEDIATION === "1"
    ? "after-remediation"
    : process.env.CAPTURE_PHASE0_BASELINE === "1"
      ? "phase0-baseline"
      : null;
  if (!capturePhase) return;
  const directory = resolve(process.cwd(), "..", "output", "playwright", capturePhase, projectName);
  await mkdir(directory, { recursive: true });
  await page.screenshot({ path: join(directory, `${name}.png`), fullPage: true });
}

const disconnected = {
  api_version: "v1", source: "MT5", source_timestamp_utc: null, observed_at_utc: observed,
  data_status: "DISCONNECTED", reason_codes: ["MT5_TERMINAL_NOT_AVAILABLE"], terminal_connected: false,
  terminal_path: null, broker_server: null, account_mode: "UNKNOWN", configured_symbol: null, gold_symbols: [],
};

const unavailableQuote = {
  api_version: "v1", source: "MT5", source_timestamp_utc: null, observed_at_utc: observed,
  data_status: "NOT_CONFIGURED", reason_codes: ["SYMBOL_NOT_SELECTED"], symbol: null, bid: null, ask: null,
  spread_price: null, spread_points: null, tick_age_seconds: null, digits: null,
};

const unavailableAnalysis = {
  api_version: "v1", source: "MT5", source_timestamp_utc: null, observed_at_utc: observed,
  data_status: "NOT_CONFIGURED", reason_codes: ["QUOTE_NOT_LIVE"], symbol: null, market_state: "DATA UNAVAILABLE",
  direction_context: "No verified quote or completed candle set is available.",
  execution_gate: [{ label: "Broker quote", state: "BLOCK", reason: "NOT_CONFIGURED" }],
};

const unavailableCandles = {
  api_version: "v1", source: "MT5", source_timestamp_utc: null, observed_at_utc: observed,
  data_status: "NOT_CONFIGURED", reason_codes: ["SYMBOL_NOT_SELECTED"], symbol: null, timeframe: "M5", candles: [],
};

const unavailableResearch = {
  api_version: "v1", source: "PYONTRADING2_RESEARCH_COORDINATOR", source_timestamp_utc: null, observed_at_utc: observed,
  data_status: "NOT_CONFIGURED", reason_codes: ["QUOTE_NOT_LIVE"], symbol: null, research_window_hours: 12,
  market_state: "DATA UNAVAILABLE", validation_state: "NOT_VALIDATED", analysis_timeframes: [], bots: [], evidence_observations: 0,
  data_quality: null, session_regime: null, cross_market: [], official_macro_sources: [], event_risk_state: "UNVERIFIED", strategy_ensemble: null, operations: null,
};

const validation = {
  symbol: "XAUUSD", total_frozen_decisions: 0, paper_candidates: 0, labelled_candidates: 0,
  directional_matches: 0, accuracy_percent: null, calibration_state: "INSUFFICIENT_LABELS",
  walk_forward: {}, regime_counts: {}, maximum_drawdown_points: null, cost_status: "COSTS_INCOMPLETE",
  reason_codes: ["NO_ORDER_EXECUTION"],
};

const operations = {
  kill_switch_enabled: false, research_pipeline_enabled: true, model_promotion_state: "REVIEW_REQUIRED", daily_research_failure_count: 0,
  alerts: [], latest_audit_at_utc: null, reason_codes: ["NO_ORDER_EXECUTION"],
};

const professional = {
  volume_source_category: "BROKER_TICK_PROXY",
  liquidity_sweep: { source_category: "BROKER_TICK_PROXY", data_status: "LIVE", state: "OBSERVING", direction: null, swept_level: null, absorption_state: "UNAVAILABLE_NO_EXECUTED_FLOW", reason_codes: ["NO_COMPLETED_CANDLE_SWEEP"] },
  volume_momentum: { source_category: "BROKER_TICK_PROXY", data_status: "LIVE", vwap: 4075.1, vwap_basis: "TYPICAL_PRICE_WEIGHTED_BY_BROKER_TICK_ACTIVITY", relative_activity_ratio: 1.2, relative_activity_basis: "SAME_UTC_TIME_OF_DAY_MEDIAN", adx_14: 27.6, state: "ARMED", direction: "BEARISH", reason_codes: ["BROKER_TICK_ACTIVITY_NOT_EXECUTED_VOLUME"] },
  estimated_order_flow: { source_category: "ESTIMATED_DELTA", data_status: "LIVE", estimated_bar_delta: -12, session_cvd: -102, session_reset_basis: "UTC_DAY", divergence: "NONE", reason_codes: ["NOT_GENUINE_FUTURES_ORDER_FLOW"] },
  volume_profile: { source_category: "BROKER_TICK_PROXY", data_status: "LIVE", profile_basis: "COMPLETED_BAR_CLOSE_BUCKETED_BROKER_TICK_ACTIVITY", point_of_control: 4075, value_area_high: 4079, value_area_low: 4071, high_volume_nodes: [4075], low_volume_nodes: [4071], state: "DEVELOPING_PROXY", reason_codes: ["CLOSE_BUCKET_PROXY_NOT_VOLUME_AT_PRICE"] },
  opening_range: { data_status: "LIVE", session: "NEW_YORK", range_high: 4080, range_low: 4070, state: "OBSERVING", direction: null, reason_codes: ["COMPLETED_CANDLES_ONLY"] },
  market_depth: { source_category: "UNAVAILABLE", data_status: "NOT_CONFIGURED", broker_depth_available: false, level_count: 0, summary: "No licensed futures depth source.", reason_codes: ["NOT_CONSOLIDATED_FUTURES_DEPTH"] },
  strategy_modules: [
    { strategy_id: "LIQUIDITY_SWEEP_REVERSAL", strategy_version: "liquidity-sweep-reversal-v1", state: "OBSERVING", direction: "ABSTAIN", data_sources: ["BROKER_TICK_PROXY"], summary: "Sweep research.", reason_codes: [] },
    { strategy_id: "VWAP_VOLUME_MOMENTUM", strategy_version: "vwap-tick-proxy-momentum-v1", state: "ARMED", direction: "WATCH_SHORT", data_sources: ["BROKER_TICK_PROXY"], summary: "Tick activity proxy.", reason_codes: [] },
    { strategy_id: "ESTIMATED_ORDER_FLOW", strategy_version: "estimated-delta-proxy-v1", state: "OBSERVING", direction: "ABSTAIN", data_sources: ["ESTIMATED_DELTA"], summary: "Not genuine flow.", reason_codes: [] },
    { strategy_id: "OPENING_RANGE_BREAKOUT", strategy_version: "session-opening-range-v1", state: "OBSERVING", direction: "ABSTAIN", data_sources: ["BROKER_TICK_PROXY"], summary: "Opening range.", reason_codes: [] },
    { strategy_id: "VOLUME_PROFILE_AUCTION", strategy_version: "close-bucket-tick-proxy-profile-v1", state: "OBSERVING", direction: "ABSTAIN", data_sources: ["BROKER_TICK_PROXY"], summary: "Profile proxy.", reason_codes: [] },
    { strategy_id: "MARKET_DEPTH", strategy_version: "broker-depth-provenance-v1", state: "UNAVAILABLE", direction: "ABSTAIN", data_sources: ["UNAVAILABLE"], summary: "Depth unavailable.", reason_codes: [] },
    { strategy_id: "CROSS_MARKET_CONTEXT", strategy_version: "configured-context-v1", state: "UNAVAILABLE", direction: "ABSTAIN", data_sources: [], summary: "Context unavailable.", reason_codes: [] },
  ],
  risk_engine: { state: "REVIEW_REQUIRED", lifecycle_state: "OBSERVING", contract_specifications_available: true, quote_freshness_available: true, spread_available: true, event_risk_clear: true, costs_complete: false, reason_codes: ["COMMISSION_UNAVAILABLE", "NO_ORDER_EXECUTION"] },
  coordinator_state: "NO_TRADE", reason_codes: ["NO_EXECUTED_FUTURES_FLOW", "NO_ORDER_EXECUTION"],
};

const liveConnection = {
  ...disconnected, data_status: "LIVE", reason_codes: [], terminal_connected: true, account_mode: "DEMO",
  broker_server: "MetaQuotes-Demo", configured_symbol: "XAUUSD", gold_symbols: [{ name: "XAUUSD", visible: true }],
};

const liveQuote = {
  ...unavailableQuote, source_timestamp_utc: observed, data_status: "LIVE", reason_codes: ["MT5_QUOTE_CURRENT"],
  symbol: "XAUUSD", bid: 4077.75, ask: 4078.15, spread_price: 0.4, spread_points: 40, tick_age_seconds: 0.2, digits: 2,
};

const liveAnalysis = {
  ...unavailableAnalysis, source_timestamp_utc: observed, data_status: "LIVE", reason_codes: ["NO_ORDER_EXECUTION"],
  symbol: "XAUUSD", market_state: "NO TRADE", direction_context: "Completed broker candles are available; no execution logic is enabled.",
  execution_gate: [{ label: "Broker quote", state: "PASS", reason: "LIVE" }],
};

const liveCandles = {
  ...unavailableCandles, source_timestamp_utc: observed, data_status: "LIVE", reason_codes: ["COMPLETED_CANDLES_ONLY"], symbol: "XAUUSD",
  candles: [{ open_time_utc: "2026-10-22T10:55:00Z", open: 4076.5, high: 4078.5, low: 4076.2, close: 4077.75, tick_volume: 12, completed: false }],
};

const liveResearch = {
  ...unavailableResearch, source_timestamp_utc: observed, data_status: "LIVE", reason_codes: ["NO_ORDER_EXECUTION"], symbol: "XAUUSD",
  market_state: "NO TRADE", evidence_observations: 56,
  analysis_timeframes: [
    { timeframe: "M5", window_label: "12h", required_completed_candles: 144, completed_candles: 144, data_status: "LIVE", source_timestamp_utc: observed, structure: "DOWNWARD_STRUCTURE", indicators: { ema_20: 4078.3, ema_60: 4085.61, rsi_14: 23.4, atr_14: 4.87, macd_histogram: -2.626, adx_14: 27.6, range_position_percent: 5.4, latest_structure_event: "BEARISH CHOCH", active_fair_value_gaps: 9 }, reason_codes: ["COMPLETED_CANDLES_ONLY"] },
    { timeframe: "M15", window_label: "24h", required_completed_candles: 96, completed_candles: 96, data_status: "LIVE", source_timestamp_utc: observed, structure: "DOWNWARD_STRUCTURE", reason_codes: ["COMPLETED_CANDLES_ONLY"] },
    { timeframe: "H1", window_label: "3d", required_completed_candles: 72, completed_candles: 72, data_status: "LIVE", source_timestamp_utc: observed, structure: "DOWNWARD_STRUCTURE", reason_codes: ["COMPLETED_CANDLES_ONLY"] },
    { timeframe: "H4", window_label: "10d", required_completed_candles: 60, completed_candles: 60, data_status: "LIVE", source_timestamp_utc: observed, structure: "DOWNWARD_STRUCTURE", reason_codes: ["COMPLETED_CANDLES_ONLY"] },
  ],
  bots: [
    { bot_id: "quality", label: "Data quality sentinel", source: "MT5", source_url: null, data_status: "LIVE", state: "OBSERVING", source_timestamp_utc: observed, updated_at_utc: observed, summary: "Integrity clear.", skills: [], facts: ["No candle gaps"], reason_codes: [], evidence_count: 0 },
    { bot_id: "chart", label: "Chart analyst", source: "MT5", source_url: null, data_status: "LIVE", state: "OBSERVING", source_timestamp_utc: observed, updated_at_utc: observed, summary: "Completed multi-timeframe broker candles available.", skills: [], facts: ["M5: 144/144 completed"], reason_codes: [], evidence_count: 56 },
    { bot_id: "momentum", label: "Momentum analyst", source: "MT5", source_url: null, data_status: "LIVE", state: "OBSERVING", source_timestamp_utc: observed, updated_at_utc: observed, summary: "Momentum measured.", skills: [], facts: ["ADX 27"], reason_codes: [], evidence_count: 0 },
    { bot_id: "calendar", label: "Macro & event watcher", source: "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", source_url: "https://www.forexfactory.com/calendar", data_status: "LIVE", state: "WATCHING", source_timestamp_utc: observed, updated_at_utc: observed, summary: "USD calendar is current.", skills: [], facts: ["Event-risk horizon clear"], reason_codes: [], evidence_count: 0 },
    { bot_id: "context", label: "Cross-market context", source: "MT5_CONFIGURED_CONTEXT", source_url: null, data_status: "NOT_CONFIGURED", state: "OBSERVING", source_timestamp_utc: null, updated_at_utc: observed, summary: "Context not configured.", skills: [], facts: ["No symbols"], reason_codes: [], evidence_count: 0 },
    { bot_id: "strategy", label: "Strategy ensemble & abstention", source: "PYONTRADING2", source_url: null, data_status: "LIVE", state: "COLLECTING_EVIDENCE", source_timestamp_utc: observed, updated_at_utc: observed, summary: "Validation remains required.", skills: [], facts: ["No execution"], reason_codes: ["NO_ORDER_EXECUTION"], evidence_count: 56 },
  ],
  data_quality: { status: "CLEAR", quote_status: "LIVE", tick_age_seconds: 0.2, spread_points: 40, spread_baseline_points: 35, spread_state: "NORMAL", candle_gap_count: 0, timestamp_normalized: false, broker_clock_offset_seconds: 0, broker_session_state: "LIVE_QUOTE", checked_at_utc: observed, reason_codes: [] },
  session_regime: { session_label: "NEW_YORK", session_timezone_basis: "IANA_MARKET_SESSION_TIMEZONES", volatility_regime: "NORMAL", market_regime: "TREND", spread_state: "NORMAL", observed_at_utc: observed, reason_codes: [] },
  cross_market: [], official_macro_sources: [], event_risk_state: "CLEAR",
  strategy_ensemble: { decision: "NO_TRADE", confidence_state: "WITHHELD", agreement_count: 1, required_agreement_count: 2, model_promotion_state: "REVIEW_REQUIRED", votes: [], reason_codes: ["NO_ORDER_EXECUTION"] },
  professional_analysis: professional,
  operations,
};

const marketReview = {
  api_version: "v1", source: "PYONTRADING2_RESEARCH_SCREEN", source_timestamp_utc: observed, observed_at_utc: observed,
  data_status: "LIVE", reason_codes: ["RESEARCH_SCREEN_V4_PROFESSIONAL_MODULES", "NO_ORDER_EXECUTION"], symbol: "XAUUSD",
  analysis_mode: "RESEARCH_SCREEN_V4_PROFESSIONAL_MODULES", decision: "NO_TRADE", market_context: "DOWNWARD_STRUCTURE",
  summary: "No trade: evidence is research-only.", gates: [{ label: "Broker quote", state: "PASS", reason: "LIVE" }],
  analysis_timeframes: liveResearch.analysis_timeframes, supporting_facts: ["Completed candles only."],
  data_quality: liveResearch.data_quality, session_regime: liveResearch.session_regime, cross_market: [], official_macro_sources: [], event_risk_state: "CLEAR",
  strategy_ensemble: { ...liveResearch.strategy_ensemble, votes: [{ strategy_id: "STRUCTURE_ALIGNMENT", strategy_version: "structure-alignment-v1", decision: "WATCH_SHORT", reason_codes: [] }, { strategy_id: "MOMENTUM_ALIGNMENT", strategy_version: "momentum-alignment-v1", decision: "ABSTAIN", reason_codes: [] }, { strategy_id: "RANGE_BREAKOUT", strategy_version: "range-breakout-v2", decision: "ABSTAIN", reason_codes: [] }] },
  professional_analysis: professional,
  paper_trading: { status: "NOT_CREATED", candidate_id: null, expected_spread_points: 40, commission_points: null, slippage_points: null, fill_quality_state: "NOT_APPLICABLE", reason_codes: ["NO_ORDER_EXECUTION"] },
};

const liveWatch = {
  api_version: "v1", source: "PYONTRADING2_LIVE_RESEARCH_WATCH", source_timestamp_utc: observed, observed_at_utc: observed,
  data_status: "LIVE", reason_codes: ["AUTOMATIC_LIVE_RESEARCH_WATCH", "EVIDENCE_SCORE_NOT_PROBABILITY", "NO_ORDER_EXECUTION"], symbol: "XAUUSD",
  lifecycle: "WITHHELD", direction: "NONE", evidence_score: 75, evidence_score_basis: "EVIDENCE_COVERAGE_NOT_PROBABILITY",
  research_horizon: "UNAVAILABLE", horizon_basis: "NO_ACTIVE_DIRECTIONAL_RESEARCH_WATCH", horizon_review_at_utc: null,
  horizon_reason_codes: ["NO_ACTIVE_DIRECTIONAL_RESEARCH_WATCH"],
  active_from_utc: observed, scheduled_review_at_utc: "2026-10-22T01:05:00Z", expires_at_utc: "2026-10-22T01:05:00Z",
  summary: "Automatic research watch is withheld because the deterministic readers or safety gates do not currently support a directional research watch.",
  invalidation_conditions: ["Independent completed-candle rules must reach the required agreement.", "A newer completed M5 candle triggers the next deterministic review."],
  gates: [{ label: "Broker quote", state: "PASS", reason: "LIVE" }, { label: "Event-risk horizon", state: "PASS", reason: "CLEAR" }],
  analysis_timeframes: liveResearch.analysis_timeframes, data_quality: liveResearch.data_quality, event_risk_state: "CLEAR", strategy_ensemble: liveResearch.strategy_ensemble,
};

const unavailableLiveWatch = {
  ...liveWatch, source_timestamp_utc: null, data_status: "NOT_CONFIGURED", reason_codes: ["SYMBOL_NOT_SELECTED", "AUTOMATIC_LIVE_RESEARCH_WATCH", "NO_ORDER_EXECUTION"], symbol: null,
  lifecycle: "UNAVAILABLE", direction: "NONE", evidence_score: 0, active_from_utc: null, scheduled_review_at_utc: null, expires_at_utc: null,
  summary: "Automatic research watch is unavailable because a required source or completed M5 evidence window is unavailable.",
  invalidation_conditions: ["Broker quote: NOT_CONFIGURED", "Completed M5 / M15 / H1 / H4 evidence: NOT_CONFIGURED"],
  gates: [{ label: "Broker quote", state: "BLOCK", reason: "NOT_CONFIGURED" }], analysis_timeframes: [], data_quality: null, event_risk_state: "UNVERIFIED", strategy_ensemble: null,
};

const events = { api_version: "v1", source: "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", source_timestamp_utc: observed, observed_at_utc: observed, data_status: "LIVE", reason_codes: [], source_url: "https://www.forexfactory.com/calendar", events: [] };
const journal = { api_version: "v1", source: "PYONTRADING2", source_timestamp_utc: observed, observed_at_utc: observed, data_status: "LIVE", reason_codes: [], evaluations: [] };
const strategyJournal = { api_version: "v1", source: "PYONTRADING2_STRATEGY_JOURNAL", source_timestamp_utc: observed, observed_at_utc: observed, data_status: "LIVE", reason_codes: ["NO_ORDER_EXECUTION"], events: [] };
const strategySettings = {
  api_version: "v1", source: "PYONTRADING2_LOCAL_STRATEGY_SETTINGS", source_timestamp_utc: observed, observed_at_utc: observed,
  data_status: "LIVE", reason_codes: ["LOCAL_OWNER_CONFIGURATION", "NO_ORDER_EXECUTION"], symbol: "XAUUSD", controls_available: true,
  settings: [
    { strategy_id: "STRUCTURE_ALIGNMENT", enabled: true, updated_at_utc: null },
    { strategy_id: "MOMENTUM_ALIGNMENT", enabled: true, updated_at_utc: null },
    { strategy_id: "RANGE_BREAKOUT", enabled: true, updated_at_utc: null },
  ],
};
const signalHistory = {
  broker_server: "MetaQuotes-Demo", symbol: "XAUUSD",
  api_version: "v1", source: "PYONTRADING2_SIGNAL_HISTORY", source_timestamp_utc: observed, observed_at_utc: observed, data_status: "LIVE", reason_codes: ["USER_REQUESTED_RESEARCH_HISTORY", "NO_ORDER_EXECUTION"],
  entries: [{ signal_id: "signal-history-1", provided_at_utc: observed, symbol: "XAUUSD", source: "PYONTRADING2_RESEARCH_SCREEN", source_timestamp_utc: observed, data_status: "LIVE", analysis_mode: "RESEARCH_SCREEN_V4_PROFESSIONAL_MODULES", decision: "NO_TRADE", market_context: "DOWNWARD_STRUCTURE", summary: "History keeps this source-labelled research result.", event_risk_state: "CLEAR", paper_status: "NOT_CREATED", input_fingerprint: "history-fingerprint", reason_codes: ["NO_ORDER_EXECUTION"] }],
};
const localSettings = {
  symbol: "XAUUSD", timezone: "Asia/Manila", max_risk_percent: 0.5,
  dxy_symbol: null, us10y_symbol: null, wti_symbol: null, volatility_symbol: null,
};
const sourceCapabilities = {
  api_version: "v1", source: "PYONTRADING2_SOURCE_SETUP", source_timestamp_utc: observed, observed_at_utc: observed, data_status: "LIVE", symbol: "XAUUSD", broker_server: "MetaQuotes-Demo", reason_codes: ["CAPABILITY_CHECK_ON_DEMAND", "NO_CREDENTIAL_STORAGE", "NO_ORDER_EXECUTION"],
  archives: [{ source: "MT5", broker_server: "MetaQuotes-Demo", symbol: "XAUUSD", timeframe: "M5", completed_candles: 240, first_open_utc: "2026-10-21T15:00:00Z", latest_open_utc: observed, observed_span_days: 1, readiness: "COLLECTING", reason_codes: ["ARCHIVE_WINDOW_COLLECTING"] }],
  capabilities: [
    { source_id: "MT5_TERMINAL", label: "MT5 terminal", data_status: "LIVE", state: "READY", source_category: "UNAVAILABLE", provider: "LOCAL_META_TRADER_5", summary: "Terminal available.", setup_hint: "Keep it open.", reason_codes: [] },
    { source_id: "BROKER_QUOTE", label: "Live broker quote", data_status: "LIVE", state: "READY", source_category: "UNAVAILABLE", provider: "MT5_BROKER_TERMINAL", summary: "Fresh broker quote.", setup_hint: "Check freshness.", reason_codes: [] },
    { source_id: "BROKER_CANDLES", label: "Broker candles", data_status: "LIVE", state: "READY", source_category: "UNAVAILABLE", provider: "MT5_BROKER_TERMINAL", summary: "Candles available.", setup_hint: "Wait for completed bars.", reason_codes: [] },
    { source_id: "BROKER_TICK_ACTIVITY", label: "Broker tick activity", data_status: "LIVE", state: "READY", source_category: "BROKER_TICK_PROXY", provider: "MT5_BROKER_TERMINAL", summary: "Tick proxy only.", setup_hint: "No executed volume.", reason_codes: [] },
    { source_id: "BROKER_DEPTH", label: "Broker depth", data_status: "NOT_CONFIGURED", state: "UNAVAILABLE", source_category: "UNAVAILABLE", provider: "MT5_BROKER_TERMINAL", summary: "Depth unavailable.", setup_hint: "Broker-specific.", reason_codes: [] },
    { source_id: "USD_CALENDAR", label: "USD calendar", data_status: "LIVE", state: "READY", source_category: "UNAVAILABLE", provider: "FOREX_FACTORY_PUBLIC_WEEKLY_EXPORT", summary: "Calendar available.", setup_hint: "Informational.", reason_codes: [] },
    { source_id: "CROSS_MARKET_CONTEXT", label: "Cross-market context", data_status: "NOT_CONFIGURED", state: "ACTION_REQUIRED", source_category: "UNAVAILABLE", provider: "MT5_CONFIGURED_CONTEXT", summary: "No context symbols.", setup_hint: "Configure exact broker symbols.", reason_codes: [] },
    { source_id: "LICENSED_FUTURES_FLOW", label: "Licensed futures order flow", data_status: "NOT_CONFIGURED", state: "ACTION_REQUIRED", source_category: "UNAVAILABLE", provider: "NO_PROVIDER_CONFIGURED", summary: "No licensed futures provider is configured.", setup_hint: "Choose a provider.", reason_codes: ["NO_SYNTHETIC_ORDER_FLOW"] },
  ].map((item) => ({ ...item, requirement: ["MT5_TERMINAL", "BROKER_QUOTE", "BROKER_CANDLES", "USD_CALENDAR"].includes(item.source_id) ? "REQUIRED" : item.source_id === "BROKER_TICK_ACTIVITY" ? "SUPPORTING" : "OPTIONAL" })),
};

async function mockSnapshot(page: Page, values: { connection: object; quote: object; analysis: object; candles: object; research: object; liveWatch?: object; }) {
  let settings = { ...localSettings };
  await page.route("**/api/connection", (route) => route.fulfill({ json: values.connection }));
  await page.route("**/api/quote", (route) => route.fulfill({ json: values.quote }));
  await page.route("**/api/analysis", (route) => route.fulfill({ json: values.analysis }));
  await page.route("**/api/candles**", (route) => route.fulfill({ json: values.candles }));
  await page.route("**/api/events?scope=today", (route) => route.fulfill({ json: events }));
  await page.route("**/api/news/intelligence", (route) => route.fulfill({ json: {
    ...events, source: "CALENDAR_SCENARIO_RESEARCH", calendar_source: events.source,
    source_timestamp_utc: new Date().toISOString(), observed_at_utc: new Date().toISOString(),
    symbol: (values.connection as typeof liveConnection).configured_symbol ?? null,
    rule_version: "news-scenarios-v1", signal_authority: false, events: [],
    summary: "Conditional research only", limitations: [],
  } }));
  await page.route("**/api/signals", (route) => route.fulfill({ json: journal }));
  await page.route("**/api/signals/history", (route) => route.fulfill({ json: signalHistory }));
  await page.route("**/api/strategy-journal", (route) => route.fulfill({ json: strategyJournal }));
  await page.route("**/api/research/strategies", (route) => route.fulfill({ json: strategySettings }));
  await page.route("**/api/research", (route) => route.fulfill({ json: { ...values.research, live_research_watch: { ...(values.liveWatch ?? liveWatch), observed_at_utc: new Date().toISOString() } } }));
  await page.route("**/api/research/validation", (route) => route.fulfill({ json: validation }));
  await page.route("**/api/research/intelligence", (route) => route.fulfill({ json: {
    broker_server: (values.connection as typeof liveConnection).broker_server ?? null, symbol: (values.connection as typeof liveConnection).configured_symbol ?? null,
    policy_version: "fixture-policy", observed_at_utc: observed, decision_as_of_utc: null, latest_record_id: null, latest_decision_id: null, sample_limit: 500,
    funnel: { evaluated: 0, candidates: 0, confirmed: 0, eligible: 0, published: 0, blockers: [], vote_dependence: [] }, probability: { state: "NOT_ESTABLISHED", value: null, basis: "INDEPENDENT_LABELS_REQUIRED" }, source_contracts: [], forward_windows: [],
  } }));
  await page.route("**/api/research/intelligence/shadow-validation", (route) => route.fulfill({ json: {
    broker_server: (values.connection as typeof liveConnection).broker_server ?? null,
    symbol: (values.connection as typeof liveConnection).configured_symbol ?? null, running: false, operator_configured: false,
    registry: { runs: 0, failed_runs: 0, registered_trials: 0, legacy_search_count: "UNKNOWN" }, latest_experiment: null,
    shadow_status: { state: "NO_SHADOW_MODEL", prospective_forecasts: 0, latest_forecast: null },
  } }));
  await page.route("**/api/research/power", (route) => route.fulfill({ json: {
    enabled: false, active: false, supported: true, power_ac: true, monitoring_active: true, state: "OFF", error: null, observed_at_utc: new Date().toISOString(),
  } }));
  await page.route("**/api/research/operations", (route) => route.fulfill({ json: operations }));
  await page.route("**/api/sources/capabilities", (route) => route.fulfill({ json: sourceCapabilities }));
  await page.route("**/api/market/scan", (route) => route.fulfill({ json: { data_status: "HISTORY_INSUFFICIENT", observed_at_utc: observed, instruments: [], currency_strength: [], correlations: [], reason_codes: [] } }));
  await page.route("**/api/settings", async (route) => {
    if (route.request().method() === "PUT") settings = { ...settings, ...JSON.parse(route.request().postData() ?? "{}") };
    await route.fulfill({ json: settings });
  });
}

test("intelligence lab refreshes scoped evidence and verifies recorded replay", async ({ page }) => {
  const validationModuleRequests: string[] = [];
  page.on("request", (request) => { if (request.url().includes("/src/components/IntelligenceLab.tsx")) validationModuleRequests.push(request.url()); });
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: unavailableAnalysis, candles: liveCandles, research: liveResearch });
  let count = 1;
  let anomalies = 0;
  await page.route("**/api/research/intelligence", (route) => route.fulfill({ json: {
    broker_server: liveConnection.broker_server, symbol: "XAUUSD", policy_version: "test-policy", observed_at_utc: new Date().toISOString(), decision_as_of_utc: observed,
    latest_record_id: "a".repeat(64), latest_decision_id: "decision-test", sample_limit: 500,
    monitoring: { state: "REVIEW_GAPS", latest_review_age_seconds: 30, longest_gap_seconds: 33600, cause: "NOT_INFERRED", gaps: [{ after_review_utc: "2026-11-16T14:20:00Z", before_review_utc: "2026-11-16T23:40:00Z", seconds: 33600 }] },
    funnel: { evaluated: count, candidates: 1, confirmed: 0, eligible: 0, published: 0, publication_anomalies: anomalies, blockers: [{ code: "QUALITY", failed: 1, sole_blocker: 1 }], vote_dependence: [], ablation_mode: "OFFLINE_AVAILABILITY_ONLY", probability: null, probability_state: "NOT_ESTABLISHED", costs_state: "INCOMPLETE", limitations: [] },
    probability: { state: "NOT_ESTABLISHED", value: null, basis: "INDEPENDENT_FORECAST_LABELS_REQUIRED" }, source_contracts: [
      { source: "US_TREASURY_REAL_YIELDS", kind: "DAILY_REAL_YIELD_NOT_BROKER_PRICE", cadence: "DAILY_BUSINESS_DAYS", state: "READY", purpose: "SHADOW_CONTEXT_ONLY_NO_VOTES_OR_CONFIDENCE", retrieved_at_utc: observed,
        latest_observations: [{ series_id: "TC_10YEAR", label: "10-year real yield", period: "2026-11-13", value: 1.91, units: "PERCENT_PER_ANNUM", known_at_utc: observed }] },
      { source: "CFTC_COT", kind: "FUTURES_POSITIONING_NOT_LIVE_FLOW", cadence: "WEEKLY_LAGGED", state: "DELAYED", purpose: "SHADOW_CONTEXT_ONLY_NO_VOTES_OR_CONFIDENCE", period_age_days: 13, reason_codes: ["LATEST_PUBLISHED_PERIOD_OLD"],
        latest_observations: [{ series_id: "GOLD_MANAGED_MONEY_NET", label: "Managed money net (long minus short)", period: "2026-11-03", value: 100000, units: "FUTURES_CONTRACTS" }] },
      { source: "CME_GC", kind: "FUTURES_NOT_BROKER_XAUUSD", cadence: "ENTITLEMENT_DEPENDENT", state: "NOT_CONNECTED", purpose: "LICENSED_FEED_REQUIRED" },
    ], forward_windows: [],
  } }));
  await page.route("**/api/research/intelligence/replay/*", (route) => route.fulfill({ json: { state: "MATCH", different_fields: [], scope: "FULL_RECORDED_POLICY_SNAPSHOT_NOT_FILLS" } }));
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Validation", exact: true })).toBeVisible();
  expect(validationModuleRequests).toEqual([]);
  await page.getByRole("button", { name: "Validation", exact: true }).click();
  const lab = page.getByRole("region", { name: "Research intelligence lab" });
  await expect(lab).toBeVisible();
  await expect(lab).toContainText("1 evaluated");
  await expect(lab).toContainText("Probability not established");
  await expect(lab.getByLabel("Monitoring coverage warning")).toContainText("9h 20m");
  await lab.locator("summary").filter({ hasText: "Source contracts and limitations" }).click();
  await expect(lab.getByText("10-year real yield", { exact: true })).toBeVisible();
  await expect(lab).toContainText("1.91% p.a.");
  await expect(lab).toContainText("100,000 contracts");
  await expect(lab).toContainText("2026-11-03");
  await expect(lab).toContainText("13 days old");
  await expect(lab).toContainText("Recorded context, not live prices");
  await lab.getByRole("button", { name: "Verify latest replay" }).click();
  await expect(lab).toContainText("MATCH");
  count = 2;
  anomalies = 1;
  await lab.getByRole("button", { name: "Refresh lab" }).click();
  await expect(lab).toContainText("2 evaluated");
  await expect(lab.getByRole("alert")).toContainText("Publication consistency requires investigation");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("a deferred validation module failure leaves navigation usable and offers recovery", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/src/components/IntelligenceLab.tsx", (route) => route.abort("failed"));
  await page.goto("/");
  await page.getByRole("button", { name: "Validation", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Unable to load research intelligence" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Reload interface", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Market desk", exact: true }).click();
  await expect(page.getByRole("navigation", { name: "Chart timeframe" })).toBeVisible();
});

test("historical coordinator control uses the operator token and keeps partial evidence explicit", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let report: object | null = null;
  let writes = 0;
  let polls = 0;
  await page.route("**/api/research/intelligence/shadow-validation", (route) => route.fulfill({ json: {
    broker_server: "MetaQuotes-Demo", symbol: "XAUUSD", running: false, operator_configured: true,
    registry: { runs: 0, registered_trials: 0, legacy_search_count: "UNKNOWN" }, latest_experiment: null,
    latest_archive_replay: report, shadow_status: { state: "NO_SHADOW_MODEL", prospective_forecasts: 0, latest_forecast: null },
  } }));
  await page.route("**/api/research/intelligence/archive-replay", (route) => {
    if (route.request().headers()["x-pyon-operator-token"] !== "test-owner") return route.fulfill({ status: 403 });
    writes += 1;
    report = { broker_server: "MetaQuotes-Demo", symbol: "XAUUSD", evaluated: 250, technical_candidates: 80, full_policy_eligible: 0,
      historical_quote_missing: 250, historical_calendar_missing: 250, frozen_replays: { matched: 12, mismatched: 0, unreplayable: 0 }, cohorts: [], partitions: [] };
    return route.fulfill({ status: 202, json: { broker_server: "MetaQuotes-Demo", symbol: "XAUUSD", job_id: "test-job", job_state: "RUNNING", progress: { stage: "HISTORICAL_COORDINATOR", completed: 1, total: 250 } } });
  });
  await page.route("**/api/research/intelligence/archive-replay/test-job", (route) => {
    polls += 1;
    return route.fulfill({ json: { broker_server: "MetaQuotes-Demo", symbol: "XAUUSD", job_id: "test-job", job_state: "COMPLETE", result: report } });
  });
  await page.goto("/?view=validation");
  const workbench = page.getByRole("region", { name: "Shadow research workbench" });
  await expect(workbench.getByRole("button", { name: "Replay historical coordinator" })).toBeDisabled();
  await workbench.getByLabel("Research operator token").fill("test-owner");
  await workbench.getByRole("button", { name: "Replay historical coordinator" }).click();
  await expect(workbench).toContainText("historical coordinator 1 / 250");
  await expect(workbench.getByLabel("Historical coordinator replay results")).toContainText("80 price-only candidates");
  await expect(workbench).toContainText("0 complete-policy eligible");
  expect(writes).toBe(1);
  expect(polls).toBe(1);
});

test("keep-awake is opt-in, token-protected and shows battery suspension without claiming protection", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: unavailableAnalysis, candles: liveCandles, research: liveResearch });
  let enabled = false;
  let onBattery = false;
  let rejectControl = false;
  const status = () => ({ enabled, active: enabled && !onBattery, supported: true, power_ac: !onBattery, monitoring_active: true, state: !enabled ? "OFF" : onBattery ? "ON_BATTERY" : "ACTIVE", error: null, observed_at_utc: new Date().toISOString() });
  await page.route("**/api/research/power", (route) => route.fulfill({ json: status() }));
  await page.route("**/api/research/power/control", async (route) => {
    if (rejectControl) return route.fulfill({ status: 503, json: { detail: "POWER_CONTROL_FAILED" } });
    if (route.request().headers()["x-pyon-operator-token"] !== "test-owner") return route.fulfill({ status: 403, json: { detail: "OPERATOR_TOKEN_REQUIRED" } });
    enabled = route.request().postDataJSON().enabled;
    await route.fulfill({ json: status() });
  });
  await page.goto("/?view=automation");
  const panel = page.getByRole("region", { name: "Monitoring power protection" });
  const checkbox = panel.getByRole("checkbox", { name: "Keep PC awake while monitoring" });
  await expect(checkbox).not.toBeChecked();
  await expect(checkbox).toBeDisabled();
  await page.getByRole("article", { name: "Research monitoring controller" }).getByLabel("Local operator token", { exact: true }).fill("test-owner");
  await checkbox.check();
  await expect(panel).toContainText("Idle sleep protection active");
  onBattery = true;
  await expect(panel).toContainText("Suspended on battery", { timeout: 9_000 });
  await expect(checkbox).toBeChecked();
  await expect(panel).not.toContainText("Idle sleep protection active");
  await checkbox.uncheck();
  await expect(panel).toContainText("Protection off");
  rejectControl = true;
  await checkbox.click(); // A rejected mutation must roll back, not remain checked.
  await expect(panel.getByRole("alert")).toContainText("POWER_CONTROL_FAILED");
  await expect(checkbox).not.toBeChecked();
  await expect(panel).toContainText("lid");
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("intelligence lab failure is explicit and can recover", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: unavailableAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research/intelligence", (route) => route.fulfill({ status: 503, json: { detail: "INTELLIGENCE_TEMPORARILY_UNAVAILABLE" } }));
  await page.goto("/");
  await page.getByRole("button", { name: "Validation", exact: true }).click();
  const lab = page.getByRole("region", { name: "Research intelligence lab" });
  await expect(lab.getByRole("alert")).toContainText("INTELLIGENCE_TEMPORARILY_UNAVAILABLE");
  await expect(lab.getByRole("button", { name: "Refresh lab" })).toBeEnabled();
});

test("desktop market desk fits the chart, setup and support cards in the viewport", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  const pendingWatch = { ...liveWatch, lifecycle: "ACTIVE_RESEARCH_WATCH", direction: "SHORT_CONTEXT", reference_levels: null,
    expires_at_utc: new Date(Date.now() + 300_000).toISOString(), scheduled_review_at_utc: new Date(Date.now() + 300_000).toISOString(),
    reference_levels_reason: "TOP_DOWN_CONFIRMATION_REQUIRED", research_horizon: "MULTI_SESSION_CONTEXT",
    data_quality: { ...liveWatch.data_quality, status: "WATCH", candle_gap_count: 1 },
    top_down: { state: "REJECTED", observed_at_utc: new Date().toISOString(), stages: [
      { stage: "TRIGGER", required: true, state: "REJECTED", timeframes: ["M5"], evidence_timestamps: {}, reason_codes: [] },
      { stage: "RISK", required: true, state: "REJECTED", timeframes: [], evidence_timestamps: {}, reason_codes: [] },
    ] },
    signal_proof: { publication_state: "WITHHELD", performance_state: "UNVALIDATED", checks: [
      { code: "DATA_QUALITY_CLEAR", passed: false, detail: "Integrity clear and spread within observed range" },
    ] },
  };
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch: pendingWatch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString() } }));
  await page.route("**/api/research", (route) => route.fulfill({ json: { ...liveResearch, live_research_watch: {
    ...pendingWatch, observed_at_utc: new Date().toISOString(), top_down: { ...pendingWatch.top_down, observed_at_utc: new Date().toISOString() },
  } } }));
  for (const viewport of [{ width: 1280, height: 720 }, { width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "SHORT SETUP PENDING", exact: true })).toBeVisible({ timeout: 10_000 });
    const main = await page.locator(".workstation").boundingBox();
    const chart = await page.locator(".chart-canvas").boundingBox();
    const panel = await page.locator(".desk-workspace .desk-view").boundingBox();
    const save = await page.getByRole("button", { name: "Save review snapshot" }).boundingBox();
    expect(main!.x).toBeLessThanOrEqual(16);
    expect(main!.x + main!.width).toBeGreaterThanOrEqual(viewport.width - 16);
    expect(chart!.height).toBeGreaterThanOrEqual(viewport.height * 0.40);
    expect(panel!.y + panel!.height).toBeLessThanOrEqual(viewport.height - 4);
    expect(save!.y + save!.height).toBeLessThanOrEqual(viewport.height - 8);
    await expect(page.getByRole("button", { name: "Save review snapshot" })).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("button", { name: "View research network", exact: false })).toBeInViewport({ ratio: 1 });
    await expect(page.getByRole("group", { name: "Detailed research review" }).locator("summary").first()).toBeInViewport({ ratio: 1 });
    await expect(page.locator(".today-events-card")).toBeInViewport({ ratio: 1 });
    await expect(page.locator(".journal-card")).toBeInViewport({ ratio: 1 });
    const chartPanel = await page.locator(".chart-panel").boundingBox();
    const calendarCard = await page.locator(".today-events-card").boundingBox();
    const observation = await page.locator(".journal-card").boundingBox();
    const review = await page.locator(".watch-review").boundingBox();
    expect(Math.abs(calendarCard!.x - chartPanel!.x)).toBeLessThan(1);
    expect(Math.abs(calendarCard!.width - chartPanel!.width)).toBeLessThan(1);
    expect(Math.abs(observation!.x - panel!.x)).toBeLessThan(1);
    expect(save!.y - (review!.y + review!.height)).toBeLessThan(35);
    expect(await page.locator(".live-research-watch").evaluate((element) => element.scrollHeight - element.clientHeight)).toBeLessThanOrEqual(1);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(viewport.width);
  }
});

test("the clock updates the active session and overlap without a reload", async ({ page }) => {
  await page.clock.install({ time: new Date("2026-11-16T07:59:59Z") });
  await page.clock.pauseAt(new Date("2026-11-16T07:59:59Z"));
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/");
  const session = page.getByRole("status", { name: "Current trading session" });
  await expect(session).toContainText("Tokyo");
  await expect(session).not.toContainText("London");
  await page.clock.fastForward(2_000);
  await expect(session).toContainText("Tokyo + London");
  await expect(session).toContainText("OVERLAP");
  await page.clock.setSystemTime(new Date("2026-11-21T12:00:00Z"));
  await page.clock.runFor(1_000);
  await expect(session).toContainText("Weekend");
  await expect(session).toBeInViewport({ ratio: 1 });
});

test("the desk keeps validation detail out of the default decision view but accessible on demand", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/");
  const review = page.getByRole("group", { name: "Detailed research review" });
  await expect(review).toBeVisible();
  await expect(review).not.toHaveAttribute("open");
  await expect(page.locator(".watch-bot-line")).not.toBeVisible();
  await expect(page.getByRole("button", { name: "Save review snapshot" })).toBeVisible();
  await review.locator("summary").first().click();
  await expect(review.getByRole("region", { name: "Research across timeframes" })).toBeVisible();
  await expect(page.locator(".watch-bot-line")).toBeVisible();
  await expect(page.getByLabel("Research conditions")).toBeVisible();
  await review.locator("summary").first().focus();
  await page.keyboard.press("Enter");
  await expect(review).not.toHaveAttribute("open");
});

test("research scanner shows comparative context and handles a refresh failure", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/market/scan", (route) => route.fulfill({ json: {
    data_status: "LIVE", observed_at_utc: observed, source_timestamp_utc: observed,
    instruments: [{ symbol: "EURUSD.x", base_currency: "EUR", quote_currency: "USD", data_status: "LIVE", comparison_rank: 1, return_20_bars_percent: 0.25, atr_percent: 0.08, spread_atr_ratio: 0.1, structure: "EMA_BULLISH", market_regime: "TREND", signal_authority: false }],
    currency_strength: [{ currency: "EUR", return_score_percent: 0.25, pair_count: 1 }], correlations: [], reason_codes: [],
  } }));
  await page.goto("/?view=research");
  const scanner = page.getByRole("region", { name: "Comparative market scanner" });
  await expect(scanner.getByText("EURUSD.x", { exact: true })).toBeVisible();
  await expect(scanner.getByText("Context ranking", { exact: false })).toBeVisible();
  await page.route("**/api/market/scan", (route) => route.fulfill({ status: 503, json: { detail: "Source unavailable" } }));
  await scanner.getByRole("button", { name: "Refresh scan" }).click();
  await expect(scanner.getByRole("alert")).toContainText("Source unavailable");
  await expect(scanner.getByRole("table")).toHaveCount(0);
});

test("top-down confirmation exposes a daily conflict without calling M1 approval", async ({ page }) => {
  const watch = { ...liveWatch, top_down: {
    version: "top-down-v1", state: "REJECTED", direction: "LONG_CONTEXT", observed_at_utc: observed, timeframes: [],
    stages: [
      { stage: "BIAS", state: "REJECTED", required: true, timeframes: ["D1", "H4"], evidence_timestamps: { D1: observed, H4: observed }, invalidation_price: null, reason_codes: ["DIRECTION_CONFLICT"] },
      { stage: "TIMING", state: "CONFIRMED", required: false, timeframes: ["M1"], evidence_timestamps: { M1: observed }, invalidation_price: null, reason_codes: ["OPTIONAL_TIMING_CANNOT_OVERRIDE_HIGHER_TIMEFRAMES"] },
    ],
  } };
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch: watch });
  await page.goto("/");
  await page.getByRole("group", { name: "Detailed research review" }).locator("summary").first().click();
  const panel = page.locator(".top-down-panel");
  await panel.locator("summary").click();
  await expect(panel.getByText("D1 / H4", { exact: true })).toBeVisible();
  await expect(panel.getByText("direction conflict", { exact: true })).toBeVisible();
  await expect(panel.getByText("M1 cannot replace higher-timeframe confirmation.", { exact: false })).toBeVisible();
});

test("live updates ignore quote and bar packets for another symbol", async ({ page }) => {
  let stream: import("@playwright/test").WebSocketRoute | undefined;
  await page.routeWebSocket("**/ws/live", (socket) => { stream = socket; });
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/");
  await expect(page.locator(".quotes")).toContainText("4077.75");
  stream!.send(JSON.stringify({ type: "quote", sequence: 100, observed_at_utc: new Date().toISOString(), payload: { ...liveQuote, symbol: "EURUSD", bid: 1.12, ask: 1.13, observed_at_utc: new Date().toISOString() } }));
  await expect(page.locator(".quotes")).not.toContainText("1.12");
  await expect(page.locator(".quotes")).toContainText("4077.75");
});

test("completed review events queue behind an in-flight research refresh", async ({ page }) => {
  let stream: import("@playwright/test").WebSocketRoute | undefined;
  await page.routeWebSocket("**/ws/live", (socket) => { stream = socket; });
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let requests = 0;
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/research", async (route) => {
    requests++;
    if (requests === 1) await pending;
    await route.fulfill({ json: { ...liveResearch, live_research_watch: { ...liveWatch, observed_at_utc: new Date().toISOString() } } }).catch(() => {});
  });
  try {
    await page.goto("/");
    await expect.poll(() => requests).toBe(1);
    stream!.send(JSON.stringify({ type: "research_reviewed", sequence: 100, observed_at_utc: new Date().toISOString(), payload: { symbol: "XAUUSD", broker_server: liveConnection.broker_server, decision_id: "new-recorded-review" } }));
    await page.waitForTimeout(150);
    release();
    await expect.poll(() => requests, { timeout: 2000 }).toBe(2);
  } finally { release(); }
});

test("initial and periodic research refreshes share one in-flight request", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let requests = 0;
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/research", async (route) => {
    requests++;
    await pending;
    await route.fulfill({ json: { ...liveResearch, live_research_watch: liveWatch } }).catch(() => {});
  });
  try {
    await page.goto("/");
    await expect.poll(() => requests).toBe(1);
    await page.waitForTimeout(5_500);
    expect(requests).toBe(1);
  } finally { release(); }
  await expect(page.locator(".live-research-watch")).toContainText("WITHHELD");
});

test("research and scanner automatically follow the active broker connection", async ({ page }) => {
  const timeline: object[] = [];
  page.on("response", async (response) => {
    const path = new URL(response.url()).pathname;
    if (path === "/api/connection" || path === "/api/research") {
      const body = await response.json().catch(() => null);
      timeline.push({ at: Date.now(), path, broker: body?.broker_server, symbol: body?.configured_symbol ?? body?.symbol, watch_symbol: body?.live_research_watch?.symbol, score: body?.live_research_watch?.evidence_score });
    }
  });
  await page.routeWebSocket("**/ws/live", () => {});
  const values = { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch };
  await mockSnapshot(page, values);
  let scans = 0;
  await page.route("**/api/market/scan", (route) => {
    scans++;
    return route.fulfill({ json: { data_status: "LIVE", observed_at_utc: new Date().toISOString(), instruments: [], currency_strength: [], correlations: [], reason_codes: [] } });
  });
  await page.goto("/?view=research");
  await expect(page.locator(".instrument")).toContainText("MetaQuotes-Demo");
  await expect.poll(() => scans).toBeGreaterThan(0);
  const initialScans = scans;
  values.connection = { ...liveConnection, broker_server: "Other-Demo", configured_symbol: "XAUUSD.a" };
  values.quote = { ...liveQuote, symbol: "XAUUSD.a", observed_at_utc: new Date().toISOString() };
  values.candles = { ...liveCandles, symbol: "XAUUSD.a" };
  values.research = { ...liveResearch, symbol: "XAUUSD.a" };
  values.liveWatch = { ...liveWatch, symbol: "XAUUSD.a", evidence_score: 63 };
  await expect(page.locator(".instrument")).toContainText("Other-Demo", { timeout: 10_000 });
  await expect.poll(() => scans, { timeout: 5_000 }).toBeGreaterThan(initialScans);
  try { await expect(page.locator(".live-research-watch")).toContainText("63/100"); }
  catch (cause) { console.log(JSON.stringify(timeline)); throw cause; }
});

test("top-down stages update through AJAX without closing the panel or reloading", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let stage = "REJECTED";
  await page.route("**/api/research", (route) => route.fulfill({ json: { ...liveResearch, live_research_watch: { ...liveWatch, top_down: {
    version: "top-down-v1", state: stage, direction: "LONG_CONTEXT", observed_at_utc: new Date().toISOString(), timeframes: [], reason_codes: [],
    stages: [{ stage: "INTRADAY", required: true, state: stage, direction: "LONG_CONTEXT", timeframes: ["H1"], evidence_timestamps: { H1: observed }, reason_codes: [] }],
  } } } }));
  let navigations = 0;
  page.on("framenavigated", (frame) => { if (frame === page.mainFrame()) navigations++; });
  await page.goto("/");
  const review = page.getByRole("group", { name: "Detailed research review" });
  await review.locator("summary").first().click();
  const panel = page.locator(".top-down-panel");
  await panel.locator("summary").click();
  await expect(panel.locator("li b")).toHaveText("rejected");
  stage = "CONFIRMED";
  await expect(panel.locator("li b")).toHaveText("confirmed", { timeout: 9_000 });
  await expect(panel).toHaveAttribute("open", "");
  await expect(review).toHaveAttribute("open", "");
  expect(navigations).toBe(1);
});

test("a frozen top-down snapshot is labelled historical even with fresh quotes", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research", (route) => route.fulfill({ json: { ...liveResearch, live_research_watch: { ...liveWatch, top_down: {
    version: "top-down-v1", state: "CONFIRMED", direction: "LONG_CONTEXT", observed_at_utc: observed, stages: [], timeframes: [], reason_codes: [],
  } } } }));
  await page.goto("/");
  await page.getByRole("group", { name: "Detailed research review" }).locator("summary").first().click();
  await page.locator(".top-down-panel summary").click();
  await expect(page.locator(".live-watch-pulse")).toHaveText("VERIFY SOURCE");
  await expect(page.locator(".top-down-panel")).toContainText("Last review only");
});

test("a slow chart request cannot swallow a newer timeframe selection", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let h1Started = false;
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/candles**", async (route) => {
    const frame = new URL(route.request().url()).searchParams.get("tf");
    if (frame === "H1") { h1Started = true; await pending; }
    const candles = frame === "M15" ? [
      { ...liveCandles.candles[0], open_time_utc: "2026-10-22T10:15:00Z", completed: true },
      { ...liveCandles.candles[0], open_time_utc: "2026-10-22T10:30:00Z", completed: true },
      { ...liveCandles.candles[0], open_time_utc: "2026-10-22T10:45:00Z" },
    ] : liveCandles.candles;
    await route.fulfill({ json: { ...liveCandles, timeframe: frame, candles } }).catch(() => {});
  });
  try {
    await page.goto("/");
    await expect(page.locator(".chart-footer")).toContainText("Completed candles: 0");
    await page.getByRole("navigation", { name: "Chart timeframe" }).getByRole("button", { name: "H1", exact: true }).click();
    await expect.poll(() => h1Started).toBe(true);
    await page.getByRole("navigation", { name: "Chart timeframe" }).getByRole("button", { name: "M15", exact: true }).click();
    await expect(page.locator(".chart-footer")).toContainText("Completed candles: 2", { timeout: 4_000 });
    release();
    await expect(page.getByRole("button", { name: "M15", exact: true })).toHaveClass("selected");
    await expect(page.locator(".chart-footer")).toContainText("Completed candles: 2");
  } finally { release(); }
});

test("an open but silent stream recovers quotes through AJAX without a reload", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let bid = 4077.75;
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, bid, ask: bid + 0.4, observed_at_utc: new Date().toISOString() } }));
  await page.goto("/");
  await expect(page.locator(".quotes")).toContainText("4077.75");
  await page.waitForTimeout(1_500); // Let the initial/open-handshake snapshots finish first.
  bid = 4080.5;
  await expect(page.locator(".quotes")).toContainText("4080.50", { timeout: 12_000 });
});

test("calendar and recorded observations stay live alongside the research panel", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let updated = false;
  await page.route("**/api/events?scope=today", (route) => route.fulfill({ json: { ...events, events: updated ? [{ title: "Updated USD schedule", currency: "USD", impact: "High", event_time_utc: observed, event_time_manila: "2026-10-22T19:00:00+08:00", forecast: null, previous: null, actual: null, source: events.source, source_url: events.source_url }] : [] } }));
  await page.route("**/api/signals", (route) => route.fulfill({ json: { ...journal, evaluations: updated ? [{
    id: 2, evaluation_at_utc: observed, symbol: "XAUUSD", timeframe: "M5", candle_open_utc: observed,
    quote_source_timestamp_utc: observed, quote_bid: 4077.75, quote_ask: 4078.15, quote_status: "LIVE",
    market_state: "NO TRADE", evaluation_type: "DATA_OBSERVATION", strategy_version: "phase1-data-only-v1", reason_codes: ["NO_ORDER_EXECUTION"],
  }] : [] } }));
  await page.goto("/");
  await expect(page.locator(".news-calendar-status")).toHaveText("LIVE");
  await page.waitForTimeout(1_000);
  updated = true;
  await expect(page.locator(".today-events-card")).toContainText("Updated USD schedule", { timeout: 8_000 });
  await expect(page.locator(".journal-card")).toContainText("M5 CANDLE RECORDED");
});

async function mockReadableCalendar(page: Page, count = 3) {
  const titles = ["FOMC Member Waller Speaks", "Revised UoM Consumer Sentiment", "Revised UoM Inflation Expectations"];
  const scheduled = Array.from({ length: count }, (_, index) => ({
    title: titles[index] ?? `Additional scheduled USD release ${index + 1}`, currency: "USD", impact: index ? "Medium" : "Low",
    event_time_utc: new Date(Date.UTC(2026, 10, 20, 13, 25 + index * 10)).toISOString(),
    event_time_manila: new Date(Date.UTC(2026, 10, 20, 13, 25 + index * 10)).toISOString(),
    forecast: null, previous: null, actual: null, source: events.source, source_url: events.source_url,
  }));
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/events?scope=today", (route) => route.fulfill({ json: { ...events, events: scheduled } }));
  await page.route("**/api/news/intelligence", (route) => route.fulfill({ json: {
    ...events, source: "CALENDAR_SCENARIO_RESEARCH", calendar_source: events.source, symbol: "XAUUSD",
    source_timestamp_utc: new Date().toISOString(), observed_at_utc: new Date().toISOString(),
    signal_authority: false, rule_version: "news-scenarios-v1", summary: "Conditional scenarios, not a signal.", limitations: ["Public calendar, not independently verified"],
    events: scheduled.map((event) => ({ ...event, family: "FED", phase: "UPCOMING", direction: "UNCONFIRMED", reported_surprise: "UNAVAILABLE", volatility_watch: "POSSIBLE",
      scenarios: [
        { condition: "More hawkish than markets expected", gold_bias: "DOWN", mechanism: "Higher real-rate expectations can pressure gold.", confirmation: "Check the release and observed reaction." },
        { condition: "More dovish than markets expected", gold_bias: "UP", mechanism: "Lower real-rate expectations can support gold.", confirmation: "Check the release and observed reaction." },
        { condition: "Unchanged, mixed or already priced in", gold_bias: "MIXED", mechanism: "Direction remains unknown.", confirmation: "Check observed reaction." },
      ],
      reaction: { state: "UNAVAILABLE", source: "MT5_COMPLETED_M5", data_status: "NOT_CONFIGURED", direction: null, change_percent: null, baseline_price: null, baseline_time_utc: null, through_utc: null, completed_bars: 0, max_bar_range_ratio: null, volatility: "UNAVAILABLE", reason_codes: [] },
      overlapping_events: [], missing_evidence: ["Actual value not reported"], references: [], reason_codes: [],
    })),
  } }));
}

test("calendar support panel has readable rows and fits its analysis without outer scrolling", async ({ page }) => {
  await mockReadableCalendar(page);
  for (const viewport of [{ width: 1280, height: 720 }, { width: 1366, height: 768 }, { width: 1920, height: 1080 }]) {
    await page.setViewportSize(viewport);
    await page.goto("/");
    const panel = page.locator(".today-events-card");
    const eventList = panel.getByRole("list", { name: "Recent and upcoming USD events" });
    await expect(eventList.getByRole("button").first()).toContainText("FOMC Member Waller Speaks");
    await expect(panel.getByRole("region", { name: "Inline news analysis" })).toContainText("Conditional research, not a signal");
    const measurements = await panel.evaluate((element) => {
      const row = element.querySelector(".calendar-event")!;
      const preview = element.querySelector(".news-inline-preview")!;
      return { outerOverflow: element.scrollHeight - element.clientHeight,
        rowHeight: row.getBoundingClientRect().height,
        titleFont: parseFloat(getComputedStyle(row.querySelector("strong")!).fontSize),
        scenarioFont: parseFloat(getComputedStyle(preview.querySelector(".news-inline-scenarios li")!).fontSize),
        previewOverflow: preview.scrollHeight - preview.clientHeight };
    });
    expect(measurements.titleFont).toBeGreaterThanOrEqual(13);
    expect(measurements.scenarioFont).toBeGreaterThanOrEqual(12);
    expect(measurements.rowHeight).toBeGreaterThanOrEqual(30);
    expect(measurements.outerOverflow).toBeLessThanOrEqual(1);
    expect(measurements.previewOverflow).toBeLessThanOrEqual(1);
    await expect(panel).toBeInViewport({ ratio: 1 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(viewport.width);
  }
});

test("calendar selection and full analysis stay usable with many events and narrow screens", async ({ page }) => {
  await mockReadableCalendar(page, 8);
  await page.goto("/");
  const list = page.getByRole("list", { name: "Recent and upcoming USD events" });
  await expect(list.getByRole("button")).toHaveCount(8);
  const last = list.getByRole("button").last();
  await last.scrollIntoViewIfNeeded();
  await last.click();
  await expect(page.getByRole("region", { name: "Inline news analysis" })).toContainText("Additional scheduled USD release 8");
  await expect(last).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "News intelligence" }).click();
  const dialog = page.getByRole("dialog", { name: "News intelligence" });
  await expect(dialog).toContainText("Additional scheduled USD release 8");
  await expect(dialog).toContainText("Scenarios, not a signal");
  await page.getByRole("button", { name: "Close news intelligence" }).click();
  await expect(dialog).toHaveCount(0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(page.viewportSize()!.width);
});

async function mockNewsConfirmation(page: Page) {
  await mockReadableCalendar(page);
  const at = new Date(Date.now() - 3 * 60_000).toISOString();
  const selected = {
    title: "Building Permits", currency: "USD", impact: "Medium", event_time_utc: at, event_time_manila: at,
    forecast: "1.5M", previous: "1.4M", actual: null, source: events.source, source_url: events.source_url,
    family: "HOUSING", phase: "AWAITING_ACTUAL", direction: "UNCONFIRMED", reported_surprise: "UNAVAILABLE", volatility_watch: "POSSIBLE",
    scenarios: [], overlapping_events: [], missing_evidence: ["Official actual unavailable"], references: [], reason_codes: [],
    reaction: { state: "UNAVAILABLE", source: "MT5_COMPLETED_M5", data_status: "LIVE", direction: null, change_percent: null,
      baseline_price: null, baseline_time_utc: null, through_utc: null, completed_bars: 0, max_bar_range_ratio: null,
      mean_pre_range: null, move_in_pre_ranges: null, directional_closes: 0, volatility: "UNAVAILABLE", reason_codes: [] },
    early_reaction: { state: "OBSERVED", source: "MT5_COMPLETED_M1", data_status: "LIVE", direction: "DOWN", change_percent: -0.12,
      baseline_price: 4000, baseline_time_utc: at, through_utc: new Date().toISOString(), completed_bars: 3,
      max_bar_range_ratio: 2, mean_pre_range: 4, move_in_pre_ranges: 1.2, directional_closes: 3, volatility: "ELEVATED", reason_codes: ["NOT_CAUSAL_ATTRIBUTION"] },
    surprise_calculation: { actual: null, forecast: null, delta: null, units: null },
    confirmation: { stage: "EARLY_REACTION", evidence_level: "PARTIAL", price_direction: "DOWN", source_agreement: "UNAVAILABLE",
      scenario_alignment: "UNAVAILABLE", next_check_at_utc: null, summary: "Early completed-M1 observation; noisy and reversible.", reason_codes: [],
      checks: [{ key: "official", label: "Official published cross-check", state: "UNAVAILABLE", detail: "No verified official actual.", source: "NO_OFFICIAL_RELEASE_FEED", source_url: null }] },
  };
  const payload = { ...events, data_status: "LIVE", source: "CALENDAR_SCENARIO_RESEARCH", calendar_source: events.source,
    symbol: "XAUUSD", broker_server: liveConnection.broker_server, signal_authority: false, rule_version: "news-scenarios-v2",
    summary: "Observations, not a probability.", limitations: ["Not a signal"], events: [selected] };
  await page.route("**/api/events?scope=today", (route) => route.fulfill({ json: { ...events, events: [selected] } }));
  await page.route("**/api/news/intelligence", (route) => route.fulfill({ json: {
    ...payload, observed_at_utc: new Date().toISOString(), source_timestamp_utc: new Date().toISOString(),
  } }));
  return payload;
}

test("news early results and source conflicts refresh together in the panel and full analysis", async ({ page }) => {
  const payload = await mockNewsConfirmation(page);
  await page.goto("/");
  const preview = page.getByRole("region", { name: "Inline news analysis" });
  await expect(preview).toContainText("Early reaction");
  await expect(preview).toContainText("M1 DOWN -0.120%");
  await expect(preview).toContainText("M5 pending");
  await page.getByRole("button", { name: "News intelligence" }).click();
  const dialog = page.getByRole("dialog", { name: "News intelligence" });
  await expect(dialog).toContainText("No verified official actual");
  await expect(dialog).toContainText("not independent");
  payload.events[0].confirmation.stage = "MIXED_EVIDENCE";
  payload.events[0].confirmation.source_agreement = "CONFLICT";
  payload.events[0].confirmation.summary = "Public and official values differ. Revision or source conflict.";
  await page.getByRole("button", { name: "Refresh evidence" }).click();
  await expect(dialog).toContainText("Mixed evidence");
  await expect(dialog).toContainText("Revision or source conflict");
  await page.getByRole("button", { name: "Close news intelligence" }).click();
  await expect(preview).toContainText("Official/public value conflict");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(page.viewportSize()!.width);
});

test("news calculations are hidden when a refreshed response belongs to another broker", async ({ page }) => {
  const payload = await mockNewsConfirmation(page);
  await page.goto("/");
  const preview = page.getByRole("region", { name: "Inline news analysis" });
  await expect(preview).toContainText("Early reaction");
  await page.getByRole("button", { name: "News intelligence" }).click();
  payload.broker_server = "Different-Demo";
  await page.getByRole("button", { name: "Refresh evidence" }).click();
  const dialog = page.getByRole("dialog", { name: "News intelligence" });
  await expect(dialog).toContainText("Analysis unverified");
  await expect(dialog).not.toContainText("M1 DOWN -0.120%");
  await page.getByRole("button", { name: "Close news intelligence" }).click();
  await expect(preview).toContainText("Analysis unverified");
});

test("released news stays selected and visible when the upcoming calendar advances", async ({ page }) => {
  const payload = await mockNewsConfirmation(page);
  const recent = payload.events[0];
  await page.goto("/");
  const preview = page.getByRole("region", { name: "Inline news analysis" });
  await expect(preview).toContainText("Building Permits");
  const upcoming = { ...recent, title: "Next scheduled USD release", phase: "UPCOMING", event_time_utc: new Date(Date.now() + 3_600_000).toISOString(),
    confirmation: { ...recent.confirmation, stage: "BEFORE_RELEASE" } };
  payload.events.push(upcoming);
  await page.route("**/api/events?scope=today", (route) => route.fulfill({ json: { ...events, events: [upcoming] } }));
  await page.getByRole("button", { name: "News intelligence" }).click();
  await page.getByRole("button", { name: "Refresh evidence" }).click();
  await page.getByRole("button", { name: "Close news intelligence" }).click();
  await expect(page.locator(".calendar-event-list")).toContainText("Next scheduled USD release", { timeout: 12_000 });
  await expect(page.locator(".calendar-event-list")).toContainText("Building Permits");
  await expect(preview).toContainText("Building Permits");
  await expect(preview).toContainText("Early reaction");
});

test("a connection change retries immediately after discarding an in-flight old review", async ({ page }) => {
  let stream: import("@playwright/test").WebSocketRoute | undefined;
  await page.routeWebSocket("**/ws/live", (socket) => { stream = socket; });
  const values = { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch };
  await mockSnapshot(page, values);
  let first = true, started = false;
  let release!: () => void;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route("**/api/research", async (route) => {
    const body = { ...values.research, live_research_watch: values.liveWatch };
    if (first) { first = false; started = true; await pending; }
    await route.fulfill({ json: body }).catch(() => {});
  });
  try {
    await page.goto("/");
    await expect.poll(() => started).toBe(true);
    values.connection = { ...liveConnection, broker_server: "Other-Demo", configured_symbol: "XAUUSD.a" };
    values.quote = { ...liveQuote, symbol: "XAUUSD.a", observed_at_utc: new Date().toISOString() };
    values.candles = { ...liveCandles, symbol: "XAUUSD.a" };
    values.research = { ...liveResearch, symbol: "XAUUSD.a" };
    values.liveWatch = { ...liveWatch, symbol: "XAUUSD.a", evidence_score: 63 };
    stream!.send(JSON.stringify({ type: "provider_status", sequence: 100, observed_at_utc: new Date().toISOString(), payload: { data_status: "SOURCE_ERROR", reason_codes: ["SESSION_CHANGED"] } }));
    await expect(page.locator(".instrument")).toContainText("Other-Demo");
    release();
    await expect(page.locator(".live-research-watch")).toContainText("63/100", { timeout: 2_500 });
  } finally { release(); }
});

test("clearly blocks market analysis when MT5 is disconnected", async ({ page }, testInfo) => {
  await mockSnapshot(page, { connection: disconnected, quote: unavailableQuote, analysis: unavailableAnalysis, candles: unavailableCandles, research: unavailableResearch, liveWatch: unavailableLiveWatch });

  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Connect the terminal already signed in to your broker." })).toBeVisible();
  await expect(page.getByText("If you close MT5 later, PyonTrading disconnects and does not relaunch it.")).toBeVisible();
  await expect(page.getByText("No broker candles available")).toBeVisible();
  await expect(page.getByText("No price has been substituted.")).toHaveCount(0);
  await expect(page.getByLabel("Automatic live research watch")).toBeVisible();
  await expect(page.getByRole("heading", { name: "UNAVAILABLE" })).toBeVisible();
  await expect(page.getByLabel("Automatic live research watch").getByText("Research only · no order execution")).toBeVisible();
  await page.getByRole("group", { name: "Detailed research review" }).locator("summary").first().click();
  await expect(page.getByText("What changes this", { exact: true })).toBeVisible();
  await expect(page.getByText("Broker quote: NOT_CONFIGURED")).toBeVisible();
  await capturePhaseZeroBaseline(page, testInfo.project.name, "disconnected-market-desk");
});

test("signal-only pages never request broker-account data and retain analyst monitoring", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  const accountRequests: string[] = [];
  page.on("request", (request) => { if (request.url().includes("/api/hfm/")) accountRequests.push(request.url()); });
  await page.goto("/");
  const navigation = page.getByRole("navigation", { name: "Workstation sections" });
  await expect(navigation.getByRole("button", { name: "Monitoring", exact: true })).toBeVisible();
  await expect(navigation.getByRole("button", { name: "Automation", exact: true })).toHaveCount(0);
  for (const label of ["Monitoring", "Sources & rules", "Research network", "History", "Validation"]) {
    await navigation.getByRole("button", { name: label, exact: true }).click();
    await expect(page.getByLabel("HFM account connection")).toHaveCount(0);
    await expect(page.getByLabel("HFM account funds")).toHaveCount(0);
    await expect(page.getByLabel("Account type to use")).toHaveCount(0);
  }
  await page.goto("/?view=automation");
  await expect(navigation.getByRole("button", { name: "Monitoring", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(page.getByLabel("Research monitoring controller")).toBeVisible();
  expect(accountRequests).toEqual([]);
});

test("every workspace uses the viewport width with reachable content and no horizontal page overflow", async ({ page }) => {
  const viewportWidth = test.info().project.name === "mobile-chrome" ? 375 : 1920;
  await page.setViewportSize({ width: viewportWidth, height: 1080 });
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/");
  for (const label of ["Market desk", "Research network", "Monitoring", "Validation", "History", "Sources & rules"]) {
    await page.getByRole("navigation", { name: "Workstation sections" }).getByRole("button", { name: label, exact: true }).click();
    if (label === "Validation") await expect(page.getByRole("heading", { name: "BROKER TICK PROXY", exact: true })).toBeVisible();
    const layout = await page.locator(".workspace-content").evaluate((element) => {
      const box = element.getBoundingClientRect();
      const panels = [...element.querySelectorAll<HTMLElement>(".panel")].filter((panel) => panel.getBoundingClientRect().width > 0);
      return { width: box.width, right: Math.max(...panels.map((panel) => panel.getBoundingClientRect().right)), overflow: document.documentElement.scrollWidth > innerWidth, viewport: innerWidth };
    });
    expect(layout.width).toBeGreaterThan(viewportWidth - 70);
    expect(layout.right).toBeGreaterThan(viewportWidth - 70);
    expect(layout.viewport).toBe(viewportWidth);
    expect(layout.overflow).toBe(false);
  }
});

test("monitoring controls stay above the fold and support keyboard submission on a standard PC", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let enabled = true;
  const status = () => ({ state: enabled ? "RUNNING" : "PAUSED", enabled, symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(), last_error: null });
  await page.route("**/api/research/pipeline", (route) => route.fulfill({ json: status() }));
  await page.route("**/api/research/pipeline/control", (route) => {
    if (route.request().headers()["x-pyon-operator-token"] !== "test-owner") return route.fulfill({ status: 403 });
    enabled = route.request().postDataJSON().enabled;
    return route.fulfill({ json: status() });
  });
  await page.goto("/?view=monitoring");
  const controller = page.getByLabel("Research monitoring controller");
  await expect(controller).toContainText("Research running");
  const token = controller.getByLabel("Local operator token");
  const box = await token.boundingBox();
  expect(box!.y + box!.height).toBeLessThan(768);
  await token.fill("test-owner");
  await token.press("Enter");
  await expect(controller).toContainText("Research paused");
});

test("research monitoring controller pauses and resumes the background worker", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/hfm/account/status", (route) => route.fulfill({ json: {
    api_version: "v1", source: "MT5_HFM_ACCOUNT", source_timestamp_utc: null, observed_at_utc: observed,
    data_status: "LIVE", reason_codes: ["HFM_BROKER_NOT_VERIFIED"], connected: false,
    account_mode: "DEMO", broker_server: "MetaQuotes-Demo", account_id_suffix: null, configured_symbol: "XAUUSD",
  } }));
  let enabled = true;
  let statusRequests = 0;
  await page.route("**/api/research/pipeline", (route) => {
    statusRequests += 1;
    return route.fulfill({ json: { state: enabled ? "RUNNING" : "PAUSED", enabled, last_cycle_at_utc: observed, last_error: null, symbol: "XAUUSD" } });
  });
  await page.route("**/api/research/pipeline/control", async (route) => {
    if (route.request().headers()["x-pyon-operator-token"] !== "owner-token") {
      await route.fulfill({ status: 403, json: { detail: { reason_codes: ["OPERATOR_TOKEN_REQUIRED"] } } });
      return;
    }
    enabled = Boolean(JSON.parse(route.request().postData() ?? "{}").enabled);
    await route.fulfill({ json: { state: enabled ? "RUNNING" : "PAUSED", enabled, last_cycle_at_utc: observed, last_error: null, symbol: "XAUUSD" } });
  });

  await page.goto("/");
  await page.getByRole("button", { name: "Monitoring" }).click();
  const controller = page.getByLabel("Research monitoring controller");
  await expect(controller).toContainText("Research running");
  await controller.getByRole("button", { name: "Pause research" }).click();
  await expect(controller.getByRole("alert")).toContainText("OPERATOR_TOKEN_REQUIRED");
  await expect.poll(() => statusRequests, { timeout: 8_000 }).toBeGreaterThan(1);
  await expect(controller.getByRole("alert")).toContainText("OPERATOR_TOKEN_REQUIRED");
  await expect(controller).toContainText("Research running");
  await controller.getByLabel("Local operator token").fill("owner-token");
  await controller.getByRole("button", { name: "Pause research" }).click();
  await expect(controller).toContainText("Research paused");
  await controller.getByRole("button", { name: "Resume research" }).click();
  await expect(controller).toContainText("Research running");
  await expect(page.getByLabel("Signal analysis workflow")).toBeVisible();
  await expect(page.getByLabel("Signal analysis workflow")).toContainText("No trading accounts");
});

test("research network distinguishes optional limitations from worker health and updates without reloading", async ({ page }) => {
  const botTime = new Date().toISOString();
  const bots = [...liveResearch.bots.map((bot) => ({ ...bot, updated_at_utc: botTime })),
    { ...liveResearch.bots[0], bot_id: "order_flow", label: "Order-flow analyst", state: "BLOCKED", source: "LICENSED_FUTURES_PROVIDER_REQUIRED", updated_at_utc: botTime }];
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: { ...liveResearch, bots } });
  let state = "RUNNING";
  await page.route("**/api/research/pipeline", (route) => route.fulfill({ json: {
    state, enabled: state === "RUNNING", symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(), last_error: null,
  } }));
  await page.goto("/?view=research");
  const health = page.getByRole("status", { name: "Research worker health" });
  await expect(health).toContainText("Background research running");
  const network = page.getByLabel("Connected research bots");
  await expect(network.getByText("Proxy only", { exact: true })).toBeVisible();
  await expect(network.getByText("Setup needed", { exact: true })).toBeVisible();
  await network.locator("details").filter({ hasText: "Order-flow analyst" }).locator("summary").click();
  await expect(network).toContainText("Genuine executed flow is unavailable");
  state = "PAUSED";
  await expect(health).toContainText("Research paused", { timeout: 9_000 });
  await expect(network.getByText("Last evaluation", { exact: true }).first()).toBeVisible();
  await network.locator("details").filter({ hasText: "Cross-market context" }).locator("summary").click();
  await network.getByRole("button", { name: "Configure context sources" }).click();
  await expect(page.getByRole("heading", { name: "Sources & rules", exact: true })).toBeVisible();
});

test("research health separates a live quote from lagging completed-bar decisions", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString() } }));
  await page.route("**/api/research/pipeline", (route) => route.fulfill({ json: {
    state: "RUNNING", enabled: true, symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(),
    last_error: null, last_market_data_status: "LIVE",
    coverage: {
      state: "BAR_LAGGING", worker_health: "ERROR", publication_state: "BLOCKED", broker_server: "MetaQuotes-Demo",
      identity_scope: "SYMBOL_ONLY_LEGACY_RUNS", latest_completed_m5_open_utc: "2026-10-22T10:55:00+00:00",
      latest_decision_m5_open_utc: "2026-10-22T10:45:00+00:00",
      unprocessed_archived_bars: 2, first_unprocessed_m5_open_utc: "2026-10-22T10:50:00+00:00",
    },
  } }));

  await page.goto("/");
  await page.getByRole("button", { name: "Monitoring" }).click();
  const health = page.getByLabel("Research coverage");
  await expect(health).toContainText("Quote live");
  await expect(health).toContainText("Worker error");
  await expect(health).toContainText("Research stale");
  await expect(health).toContainText("Publication blocked");
  await expect(health).toContainText("2 archived bars without decisions");
});

test("closed market does not present an old research snapshot as a live quote or future review", async ({ page }) => {
  await mockSnapshot(page, {
    connection: liveConnection,
    quote: { ...liveQuote, data_status: "MARKET_CLOSED", observed_at_utc: new Date().toISOString(), tick_age_seconds: null, bid: null, ask: null },
    analysis: liveAnalysis, candles: liveCandles, research: liveResearch,
    liveWatch: { ...liveWatch, lifecycle: "EXPIRED", data_quality: { ...liveResearch.data_quality, status: "BLOCK", quote_status: "LIVE" } },
  });
  await page.route("**/api/research/pipeline", (route) => route.fulfill({ json: {
    state: "RUNNING", enabled: true, symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(),
    last_error: null, last_market_data_status: "MARKET_CLOSED",
    coverage: {
      state: "SOURCE_UNAVAILABLE", worker_health: "RUNNING", publication_state: "BLOCKED",
      broker_server: "MetaQuotes-Demo", identity_scope: "SYMBOL_ONLY_LEGACY_RUNS",
      latest_completed_m5_open_utc: observed, latest_decision_m5_open_utc: observed,
      unprocessed_archived_bars: 0, first_unprocessed_m5_open_utc: null,
    },
  } }));

  await page.goto("/");
  await expect(page.locator(".source-chip")).toContainText("MARKET CLOSED");
  await expect(page.locator(".chart-footer .forming")).toContainText("LAST M5 BAR");
  const watch = page.getByLabel("Automatic live research watch");
  await expect(watch.locator(".live-watch-metrics article").filter({ hasText: "Data quality" })).toContainText("BLOCK");
  await expect(page.locator(".status-block")).toContainText("MARKET CLOSED");
  await watch.getByRole("group", { name: "Detailed research review" }).locator("summary").first().click();
  await expect(watch.locator(".watch-bot-line")).toContainText("Quote MARKET CLOSED");
  await expect(watch.locator(".live-watch-metrics article").filter({ hasText: "Next review" })).toContainText("Awaiting market");
  await page.getByRole("button", { name: "Monitoring" }).click();
  await expect(page.getByLabel("Research coverage")).toContainText("Awaiting market");
});

test("validation explains withheld automatic signals from frozen proof checks", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research/validation", (route) => route.fulfill({ json: {
    ...validation,
    labelled_candidates: 27,
    walk_forward: { training_labels: 16, validation_labels: 5, held_out_labels: 6, held_out_directional_matches: 1 },
    proof_audit: {
      source: "LOCAL_FROZEN_RESEARCH_RUNS", sample_limit: 500, sampled_runs: 50,
      proof_evaluated_runs: 41, eligible_runs: 0, published_signals: 0,
      latest_proof_anchor_utc: observed,
      failed_checks: [{ code: "COMPLETED_MTF_ALIGNMENT", runs: 41 }, { code: "CALENDAR_RISK_CHECKED", runs: 24 }],
      reason_codes: ["SYMBOL_ONLY_LEGACY_RUNS", "NOT_PERFORMANCE_VALIDATION", "NO_ELIGIBLE_PROOFS_IN_SAMPLE"],
    },
  } }));

  await page.goto("/");
  await page.getByRole("button", { name: "Validation" }).click();
  const audit = page.getByLabel("Signal proof audit");
  await expect(audit).toContainText("41 proof-checked runs");
  await expect(audit).toContainText("0 automatically published");
  await expect(audit).toContainText("Completed MTF alignment");
  await expect(audit).toContainText("1 of 6 held-out directional matches");
  await expect(audit).toContainText("Not a performance validation");
});

test("full archive validation keeps chronological results separate from profit claims", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/backtests/validate", (route) => route.fulfill({ json: {
    api_version: "v1", source: "PYONTRADING2_FULL_ARCHIVE_WALK_FORWARD",
    observed_at_utc: observed, source_timestamp_utc: observed, data_status: "MARKET_CLOSED",
    reason_codes: ["CHRONOLOGICAL_60_20_20_SPLIT", "COMMISSION_UNAVAILABLE", "NO_MODEL_PROMOTION"],
    symbol: "XAUUSD", broker_server: "MetaQuotes-Demo", timeframe: "M5",
    dataset_start_utc: "2026-05-17T23:35:00Z", dataset_end_utc: observed, completed_candles: 31509, cache_hit: true,
    results: [{
      strategy_id: "M5_TREND_PULLBACK", strategy_version: "m5-trend-pullback-v1", selected_hold_bars: 3,
      training: { trials: 1000, wins: 550, losses: 450, gross_points: 2000, net_points: 1000 },
      validation: { trials: 367, wins: 180, losses: 187, gross_points: 200, net_points: -1255 },
      held_out: { trials: 368, wins: 200, losses: 168, gross_points: 15000, net_points: 13847 },
      state: "REVIEW_REQUIRED", reason_codes: ["COMMISSION_UNAVAILABLE", "NO_MODEL_PROMOTION"],
    }],
    limitation: "Standalone M5 strategy calibration only; recorded spread is not complete cost or live-signal profitability. No model promotion or order execution.",
  } }));

  await page.goto("/");
  await page.getByRole("button", { name: "Validation" }).click();
  await page.getByRole("button", { name: "Validate full archive" }).click();
  const panel = page.getByLabel("Full archive hold-out validation");
  await expect(panel).toContainText("31,509 completed M5 bars");
  await expect(panel).toContainText("Reused unchanged archive result");
  const row = panel.getByRole("row", { name: /M5 trend pullback/i });
  await expect(row).toContainText("−1,255");
  await expect(row).toContainText("+13,847");
  await expect(panel).toContainText("not net profit");
});


test("stopped research worker cannot be falsely resumed by a toggle", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research/pipeline", (route) => route.fulfill({ json: { state: "STOPPED", enabled: true, last_cycle_at_utc: null, last_error: "WORKER_FAILED", symbol: "XAUUSD" } }));

  await page.goto("/");
  await page.getByRole("button", { name: "Monitoring" }).click();
  const controller = page.getByLabel("Research monitoring controller");
  await expect(controller).toContainText("Worker stopped");
  await expect(controller.getByRole("button", { name: "Restart app to recover worker" })).toBeDisabled();
});

test("monitoring cost status remains readable at a 1024px viewport", async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 768 });
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research/pipeline", (route) => route.fulfill({ json: { state: "RUNNING", enabled: true, last_cycle_at_utc: observed, last_error: null, symbol: "XAUUSD" } }));

  await page.goto("/");
  await page.getByRole("button", { name: "Monitoring" }).click();
  const costs = page.getByText("COSTS INCOMPLETE", { exact: true });
  await expect(costs).toBeVisible();
  expect(await costs.evaluate((element) => element.getBoundingClientRect().height)).toBeLessThanOrEqual(36);
});

test("keeps critical market data visible when the calendar refresh fails", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  // This case needs a continuously fresh broker feed, not a fixture that ages
  // while the browser starts. Freshness/expiry behavior has separate coverage.
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString() } }));
  await page.route("**/api/events?scope=today", (route) => route.fulfill({ status: 503, json: { detail: "CALENDAR_UPSTREAM_UNAVAILABLE" } }));

  await page.goto("/");

  await expect(page.getByText("4077.75", { exact: true })).toBeVisible();
  await expect(page.locator(".chart-title")).toHaveAttribute("title", "M5 broker-candle data · 0 completed · 1 forming");
  await expect(page.getByText("Calendar refresh issue: CALENDAR_UPSTREAM_UNAVAILABLE")).toBeVisible();
  await expect(page.getByText("Unable to refresh broker data", { exact: false })).toHaveCount(0);
});

test("keeps broker data visible and identifies a research refresh failure", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research", (route) => route.fulfill({ status: 503, json: { detail: "RESEARCH_COORDINATOR_UNAVAILABLE" } }));

  await page.goto("/");

  await expect(page.getByText("4077.75", { exact: true })).toBeVisible();
  await expect(page.getByText("Research refresh issue: RESEARCH_COORDINATOR_UNAVAILABLE")).toBeVisible();
  await expect(page.getByText("Unable to refresh broker data", { exact: false })).toHaveCount(0);
});

test("renders live research bots and a no-execution market review", async ({ page }, testInfo) => {
  // This end-to-end flow visits every workspace and opens/minimizes/restores a modal.
  test.setTimeout(60_000);
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  // This scenario tests a continuously live source, not the separate stale-quote behavior.
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString() } }));
  await page.route("**/api/research/analyze", (route) => route.fulfill({ json: marketReview }));

  await page.goto("/");

  await capturePhaseZeroBaseline(page, testInfo.project.name, "market-desk");

  await expect(page.locator(".chart-title")).toHaveAttribute("title", "M5 broker-candle data · 0 completed · 1 forming");
  await expect(page.getByText("FORMING M5 · 10:55:00 UTC")).toBeVisible();

  await expect(page.getByLabel("Automatic live research watch")).toBeVisible();
  await expect(page.getByText("WITHHELD", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Automatic live research watch").getByText("No entry / stop / targets", { exact: true })).toBeVisible();
  await expect(page.getByText("USD event risk", { exact: true })).toBeVisible();
  await expect(page.locator(".watch-bot-line")).toContainText("coverage, not probability");
  await expect(page.getByText("Data quality", { exact: true })).toBeVisible();
  await expect(page.getByText("Research horizon", { exact: true })).toBeVisible();
  await expect(page.getByText("Not established", { exact: true })).toBeVisible();
  await expect(page.locator(".watch-bot-line")).toContainText("Bots:");
  await expect(page.locator(".watch-bot-line")).toContainText("aligned");
  await expect(page.getByLabel("Automatic live research watch").getByText("Direction", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("Automatic live research watch").getByText("Research boundary", { exact: true })).toHaveCount(0);
  await expect(page.getByText("DATA HEALTH", { exact: true })).toHaveCount(0);
  await expect(page.locator(".chart-title")).not.toHaveAttribute("title", /Research:/);
  await expect(page.getByRole("button", { name: "Save review snapshot" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Reset chart view" })).toBeVisible();
  await page.getByRole("button", { name: "Reset chart view" }).click();
  await expect(page.getByRole("button", { name: "View research network", exact: false })).toBeVisible();
  await page.locator(".chart-options summary").click();
  await expect(page.getByRole("button", { name: "EMA 20 / 60" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Tick activity" })).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Bands 20,2" }).click();
  await expect(page.getByRole("button", { name: "Bands 20,2" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByLabel("Chart overlays")).toContainText("BOLLINGER 20,2");

  await page.getByRole("button", { name: "Research network", exact: true }).click();
  await expect(page.getByText("Chart analyst")).toBeVisible();
  await expect(page.getByText("Data quality sentinel")).toBeVisible();
  await expect(page.getByText("Macro & event watcher")).toBeVisible();
  await expect(page.getByText("Strategy ensemble & abstention")).toBeVisible();
  await capturePhaseZeroBaseline(page, testInfo.project.name, "research-network");

  if (testInfo.project.name === "mobile-chrome") {
    await page.getByRole("button", { name: "Save review snapshot" }).click();
    await expect(page.getByRole("dialog").getByRole("heading", { name: "NO TRADE" })).toBeVisible();
    await capturePhaseZeroBaseline(page, testInfo.project.name, "market-review-modal");
    await page.getByRole("button", { name: "Close" }).click();
    await expect(page.getByRole("dialog")).toHaveCount(0);
    await page.getByRole("button", { name: "Sources & rules" }).click();
    await expect(page.getByRole("heading", { name: "Required & optional sources" })).toBeVisible();
    await capturePhaseZeroBaseline(page, testInfo.project.name, "sources-rules");
    await page.getByRole("button", { name: "History" }).click();
    await expect(page.getByRole("heading", { name: "History", exact: true })).toBeVisible();
    await expect(page.getByText("On-demand research reviews (1)")).toBeVisible();
    await capturePhaseZeroBaseline(page, testInfo.project.name, "history");
    await page.getByRole("button", { name: "Validation" }).click();
    await capturePhaseZeroBaseline(page, testInfo.project.name, "validation");
    await expect(page.getByText("Historical M5 research")).toBeVisible();
    return;
  }

  await page.getByRole("button", { name: "Sources & rules" }).click();
  await expect(page.getByRole("heading", { name: "Required & optional sources" })).toBeVisible();
  await expect(page.getByText("Local rule enablement")).toBeVisible();
  await page.getByRole("button", { name: "Check sources" }).click();
  await page.locator(".optional-sources > summary").click();
  await expect(page.getByText("Licensed futures order flow")).toBeVisible();
  await expect(page.getByText("NO PROVIDER CONFIGURED")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Configure exact MT5 context symbols" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Disable" }).first()).toBeVisible();
  await page.locator(".context-setup-card summary").click();
  await page.getByLabel("Volatility index or proxy").fill("VIXY");
  await page.getByRole("button", { name: "Save context" }).click();
  await expect(page.getByLabel("Volatility index or proxy")).toHaveValue("VIXY");
  await capturePhaseZeroBaseline(page, testInfo.project.name, "sources-rules");

  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByText("No automatic signals yet")).toBeVisible();
  await page.getByText("On-demand research reviews (1)").click();
  await expect(page.getByText("History keeps this source-labelled research result.")).toBeVisible();
  await capturePhaseZeroBaseline(page, testInfo.project.name, "history");

  await page.getByRole("button", { name: "Research network", exact: true }).click();
  await page.getByRole("button", { name: "Save review snapshot" }).click();
  await expect(page.getByRole("dialog").getByRole("heading", { name: "NO TRADE" })).toBeVisible();
  await expect(page.getByText("M5 technical readings")).toBeVisible();
  await expect(page.getByText("Integrity & regime")).toBeVisible();
  await expect(page.getByText("Professional research modules")).toBeVisible();
  await expect(page.getByText("Estimated CVD")).toBeVisible();
  await expect(page.getByText("Deterministic rule ensemble")).toBeVisible();
  await expect(page.getByText("4078.30 / 4085.61")).toBeVisible();
  await expect(page.getByLabel("Multi-timeframe broker-candle evidence")).toContainText("M5");
  await expect(page.getByText("NO ORDER EXECUTION", { exact: false }).last()).toBeVisible();
  await capturePhaseZeroBaseline(page, testInfo.project.name, "market-review-modal");
  await page.getByRole("button", { name: "Minimize" }).click();
  await expect(page.getByRole("complementary", { name: "Minimized market analysis" })).toBeVisible();
  await page.getByRole("button", { name: "Open" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Close" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await page.getByRole("button", { name: "Validation" }).click();
  await capturePhaseZeroBaseline(page, testInfo.project.name, "validation");
  await expect(page.getByText("Historical M5 research")).toBeVisible();
});

test("labels ready source capabilities without an unavailable data category", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });

  await page.goto("/");
  await page.getByRole("button", { name: "Sources & rules" }).click();
  await page.getByRole("button", { name: "Check sources" }).click();

  const terminalCapability = page.locator(".source-capability-list li").filter({ hasText: "MT5 terminal" });
  const candleCapability = page.locator(".source-capability-list li").filter({ hasText: "Broker candles" });
  const tickCapability = page.locator(".source-capability-list li").filter({ hasText: "Broker tick activity" });
  await expect(terminalCapability).toContainText("LOCAL META TRADER 5");
  await expect(terminalCapability).not.toContainText("UNAVAILABLE");
  await expect(candleCapability).not.toContainText("UNAVAILABLE");
  await expect(tickCapability).toContainText("BROKER TICK PROXY");
});

test("source settings separate required checks from optional feeds without implying signal approval", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/?view=settings");
  const required = page.getByRole("region", { name: "Required sources" });
  await expect(required.locator("li")).toHaveCount(4);
  await expect(required).toContainText("Live broker quote");
  await expect(page.locator(".source-setup-card")).toContainText("not signal approval");
  await expect(page.getByText("Licensed futures order flow", { exact: true })).toBeHidden();
  await page.getByText("Optional research sources", { exact: false }).first().click();
  const optional = page.getByRole("region", { name: "Optional source diagnostics" });
  await expect(optional).toContainText("Licensed futures order flow");
  await expect(optional).not.toContainText("ACTION REQUIRED");
  await expect(page.locator(".strategy-controls-card")).toContainText("At least two enabled rules");
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  expect(overflow).toBe(false);
  if ((page.viewportSize()?.width ?? 0) >= 768) {
    const rules = await page.locator(".strategy-controls-card").boundingBox();
    const context = await page.locator(".context-setup-card").boundingBox();
    expect(context!.y - rules!.y - rules!.height).toBeLessThanOrEqual(20);
  }
});

test("source-check failures stay in the source card and recover on retry", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let failing = true;
  await page.route("**/api/sources/capabilities", (route) => failing
    ? route.fulfill({ status: 503, json: { detail: "Source check unavailable" } })
    : route.fulfill({ json: sourceCapabilities }));
  await page.goto("/?view=settings");
  const panel = page.locator(".source-setup-card");
  await expect(panel.getByRole("alert")).toContainText("Source check unavailable");
  await expect(page.locator(".error-strip")).toHaveCount(0);
  failing = false;
  await panel.getByRole("button", { name: "Check sources" }).click();
  await expect(panel.getByRole("alert")).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Required sources" }).locator("li")).toHaveCount(4);
});

test("source checks refresh on the settings page without erasing an unsaved context draft", async ({ page }) => {
  await page.clock.install();
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let reads = 0;
  await page.route("**/api/sources/capabilities", (route) => { reads++; return route.fulfill({ json: sourceCapabilities }); });
  await page.goto("/?view=settings");
  await expect(page.getByRole("region", { name: "Required sources" }).locator("li")).toHaveCount(4);
  const before = reads;
  await page.locator(".context-setup-card summary").click();
  await page.getByLabel("Dollar index").fill("unsaved.exact");
  await page.clock.fastForward(30_001);
  await expect.poll(() => reads).toBeGreaterThan(before);
  await expect(page.getByLabel("Dollar index")).toHaveValue("unsaved.exact");
  await page.getByRole("button", { name: "Market desk", exact: true }).click();
  const after = reads;
  await page.clock.fastForward(30_001);
  expect(reads).toBe(after);
});

test("unconfigured operator controls are explained and unavailable settings cannot be overwritten", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/research/strategies", (route) => route.fulfill({ json: { ...strategySettings, controls_available: false } }));
  await page.route("**/api/settings", (route) => route.fulfill({ status: 503, json: { detail: "Settings read unavailable" } }));
  await page.goto("/?view=settings");
  const rules = page.locator(".strategy-controls-card");
  await expect(rules).toContainText("configure-research-access.py");
  await expect(rules.getByRole("button", { name: "Disable", exact: true }).first()).toBeDisabled();
  await page.locator(".context-setup-card summary").click();
  await expect(page.locator(".context-setup-card").getByRole("alert")).toContainText("Settings read unavailable");
  await expect(page.getByRole("button", { name: "Save context" })).toBeDisabled();
});

test("slow validation cannot hold rule controls or context settings in a loading state", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let release: (() => void) | undefined;
  await page.route("**/api/research/validation", async (route) => {
    await new Promise<void>((resolve) => { release = resolve; });
    await route.fulfill({ json: validation });
  });
  try {
    await page.goto("/?view=settings");
    await expect(page.locator(".strategy-controls-card").getByRole("button", { name: "Disable", exact: true })).toHaveCount(3);
    await page.locator(".context-setup-card summary").click();
    await expect(page.getByRole("button", { name: "Save context" })).toBeEnabled();
  } finally { release?.(); }
});

test("rule changes need a token, persist the returned choice, and serialize pending changes", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let persisted = strategySettings;
  let finish: (() => void) | undefined;
  await page.route("**/api/research/strategies", (route) => route.fulfill({ json: persisted }));
  await page.route("**/api/research/strategies/STRUCTURE_ALIGNMENT", async (route) => {
    expect(route.request().headers()["x-pyon-operator-token"]).toBe("test-owner");
    expect(route.request().postDataJSON()).toEqual({ enabled: false });
    await new Promise<void>((resolve) => { finish = resolve; });
    persisted = { ...strategySettings, settings: strategySettings.settings.map((item) => ({ ...item, enabled: item.strategy_id !== "STRUCTURE_ALIGNMENT" })) };
    await route.fulfill({ json: persisted });
  });
  await page.goto("/?view=settings");
  const rules = page.locator(".strategy-controls-card");
  await rules.getByRole("button", { name: "Disable", exact: true }).first().click();
  await expect(rules.getByRole("alert")).toContainText("operator token");
  await expect(page.locator(".error-strip")).toHaveCount(0);
  await rules.getByLabel("Local operator token").fill("test-owner");
  await rules.getByRole("button", { name: "Disable", exact: true }).first().click();
  await expect(rules.getByRole("button", { name: "Disable", exact: true }).last()).toBeDisabled();
  await expect.poll(() => Boolean(finish)).toBe(true);
  finish!();
  await expect(rules.getByRole("button", { name: "Enable", exact: true })).toBeEnabled();
  await expect(rules.getByRole("alert")).toHaveCount(0);
});

test("invalid context keeps its draft and local error, then confirms a successful save", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let failing = true;
  let saved = { ...localSettings };
  await page.route("**/api/settings", async (route) => {
    if (route.request().method() === "PUT") {
      if (failing) { await route.fulfill({ status: 422, json: { detail: { message: "Exact broker symbol is unavailable" } } }); return; }
      saved = { ...saved, ...route.request().postDataJSON() };
    }
    await route.fulfill({ json: saved });
  });
  await page.goto("/?view=settings");
  const panel = page.locator(".context-setup-card");
  await panel.locator("summary").click();
  await panel.getByLabel("Dollar index").fill("DXY.exact");
  await panel.getByRole("button", { name: "Save context" }).click();
  await expect(panel.getByRole("alert")).toContainText("Exact broker symbol is unavailable");
  await expect(panel.getByLabel("Dollar index")).toHaveValue("DXY.exact");
  await expect(page.locator(".error-strip")).toHaveCount(0);
  failing = false;
  await panel.getByRole("button", { name: "Save context" }).click();
  await expect(panel.getByRole("status")).toContainText("Context settings saved");
  await expect(panel.getByRole("alert")).toHaveCount(0);
});

test("first-run setup requests only a market-data source and exact instrument", async ({ page }) => {
  await mockSnapshot(page, { connection: disconnected, quote: unavailableQuote, analysis: unavailableAnalysis, candles: unavailableCandles, research: unavailableResearch });
  await page.goto("/");
  const wizard = page.getByRole("heading", { name: "Connect the terminal already signed in to your broker." }).locator("..");
  await expect(wizard).toContainText("market-data access");
  await expect(wizard).toContainText("Trading permissions are not required");
  await expect(wizard.getByRole("combobox", { name: "Account type to use" })).toHaveCount(0);
  await expect(wizard.locator('input[type="password"]')).toHaveCount(0);
  await expect(wizard.getByRole("link", { name: "Open HFM account portal" })).toHaveCount(0);
});

test("identifies observers that are not configured instead of calling them pending", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });

  await page.goto("/");

  const coordination = page.locator(".watch-bot-line");
  await expect(coordination).toContainText("5/6 source-current");
  await expect(coordination).toContainText("1 not configured");
  await expect(coordination).not.toContainText("1 pending");
});

test("distinguishes a data-only journal observation from a strategy result", async ({ page }) => {
  const dataOnlyJournal = {
    ...journal,
    evaluations: [{
      id: 1, evaluation_at_utc: observed, symbol: "XAUUSD", timeframe: "M5", candle_open_utc: observed,
      quote_source_timestamp_utc: observed, quote_bid: 4077.75, quote_ask: 4078.15, quote_status: "LIVE",
      market_state: "NO TRADE", evaluation_type: "DATA_OBSERVATION", strategy_version: "phase1-data-only-v1",
      reason_codes: ["PHASE_2_STRATEGY_NOT_IMPLEMENTED", "NO_ORDER_EXECUTION"],
    }],
  };
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/signals", (route) => route.fulfill({ json: dataOnlyJournal }));

  await page.goto("/");

  const latestObservation = page.locator(".journal-card");
  await expect(latestObservation).toContainText("M5 CANDLE RECORDED");
  await expect(latestObservation).toContainText("DATA OBSERVATION ONLY");
  await expect(latestObservation).not.toContainText("PHASE 2 STRATEGY NOT IMPLEMENTED");
});

test("keeps context-source fields named and visibly focused", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });

  await page.goto("/");
  await page.getByRole("button", { name: "Sources & rules" }).click();
  await page.locator(".context-setup-card summary").click();

  const dollarIndex = page.getByLabel("Dollar index");
  await expect(dollarIndex).toHaveAttribute("name", "dxy_symbol");
  await dollarIndex.focus();
  await expect(dollarIndex).toHaveCSS("outline-color", "rgb(231, 191, 83)");
});

test("shows an aligned research watch without turning it into an order instruction", async ({ page }, testInfo) => {
  const watchResearch = {
    ...liveResearch,
    market_state: "WATCH SHORT",
    data_quality: { ...liveResearch.data_quality, status: "WATCH", candle_gap_count: 1 },
    strategy_ensemble: { ...liveResearch.strategy_ensemble, decision: "WATCH_SHORT", agreement_count: 2, reason_codes: ["DATA_QUALITY_WATCH_NON_BLOCKING", "NO_ORDER_EXECUTION"] },
  };
  const watchAnalysis = {
    ...liveAnalysis,
    market_state: "WATCH SHORT",
    direction_context: "Watch-short research condition: completed-candle rules agree. This is not an order instruction.",
    execution_gate: [{ label: "Tick / candle integrity", state: "WATCH", reason: "WATCH" }],
  };
  const watchReview = {
    ...marketReview,
    decision: "WATCH_SHORT",
    summary: "Watch-short research condition: completed-candle rules agree. This is not an execution instruction.",
    gates: [{ label: "Tick / candle integrity", state: "WATCH", reason: "WATCH" }],
    data_quality: watchResearch.data_quality,
    strategy_ensemble: watchResearch.strategy_ensemble,
  };
  const activeWatch = {
    ...liveWatch,
    expires_at_utc: new Date(Date.now() + 5 * 60_000).toISOString(),
    lifecycle: "ACTIVE_RESEARCH_WATCH",
    direction: "SHORT_CONTEXT",
    evidence_score: 100,
    research_horizon: "MULTI_SESSION_CONTEXT",
    horizon_basis: "M5_M15_H1_H4_COMPLETED_CANDLES_ALIGNED",
    horizon_review_at_utc: "2026-10-22T04:00:00Z",
    horizon_reason_codes: ["M5_M15_H1_H4_COMPLETED_CANDLES_ALIGNED", "H4_CONTEXT_CONFIRMED"],
    summary: "Watch short is active as a completed-candle research watch until the next review. It is not a trade instruction, probability, or performance claim.",
    invalidation_conditions: ["A newer completed M5 candle triggers the next review.", "The watch is withdrawn if broker data becomes stale or rules disagree.", "The watch is withdrawn if verified USD-event risk becomes elevated."],
    strategy_ensemble: watchResearch.strategy_ensemble,
    reference_levels: { entry: 4077.75, stop_loss: 4082.62, take_profit_1: 4072.88, take_profit_2: 4068.01, source_candle_close_utc: observed, quote_observed_at_utc: observed, basis: "M5_ATR14_1R_2R_UNVALIDATED" },
    reference_levels_reason: "UNVALIDATED_REFERENCE_ONLY",
    signal_proof: { publication_state: "WITHHELD", performance_state: "UNVALIDATED", checks: [
      { code: "FRESH_BROKER_QUOTE", passed: true, detail: "Fresh broker quote" },
      { code: "DATA_QUALITY_CLEAR", passed: false, detail: "Spread baseline is incomplete" },
    ], rule_versions: ["structure-alignment-v1"], reason_codes: ["DATA_QUALITY_CLEAR", "PERFORMANCE_UNVALIDATED"] },
  };
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: watchAnalysis, candles: liveCandles, research: watchResearch, liveWatch: activeWatch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString() } }));
  await page.route("**/api/research/analyze", (route) => route.fulfill({ json: watchReview }));

  await page.goto("/");

  await expect(page.getByRole("heading", { name: "WATCH SHORT" })).toBeVisible();
  await expect(page.locator(".watch-primary-blocker")).toContainText("Unmet requirement");
  await expect(page.locator(".watch-primary-blocker")).toContainText("Data-quality proof is not satisfied despite a CLEAR summary");
  const levels = page.getByLabel("Research reference levels");
  await expect(levels.getByText("Entry", { exact: true })).toBeVisible();
  await expect(levels.getByText("4,077.75", { exact: true })).toBeVisible();
  await expect(levels.getByText("Stop", { exact: true })).toBeVisible();
  await expect(levels.getByText("TP1", { exact: true })).toBeVisible();
  await expect(levels.getByText("TP2", { exact: true })).toBeVisible();
  await capturePhaseZeroBaseline(page, testInfo.project.name, "active-research-watch");
  await expect(page.locator(".live-watch-summary")).toHaveCount(0);
  await expect(page.getByRole("status", { name: "Research eligibility" })).toContainText("Indicative scenario · not publication qualified");
  await expect(levels).toContainText("Unvalidated references · no order execution.");
  await page.getByRole("group", { name: "Detailed research review" }).locator("summary").first().click();
  await expect(page.getByText("100/100")).toBeVisible();
  await expect(page.getByText("Multi-session context", { exact: true })).toBeVisible();
  await expect(page.getByText("M5 / M15 / H1 / H4 aligned", { exact: false })).toBeVisible();
  await expect(page.getByLabel("Signal publication proof")).toContainText("Signal publication withheld");
  await expect(page.getByLabel("Signal publication proof")).toContainText("1/2 checks passed");
  await expect(page.getByLabel("Signal publication proof")).toContainText("First blocker: DATA_QUALITY_CLEAR");
  await expect(page.getByLabel("Signal publication proof")).toContainText("Data-quality proof is not satisfied despite a CLEAR summary");
  await page.getByRole("button", { name: "Save review snapshot" }).click();
  await expect(page.getByRole("dialog").getByRole("heading", { name: "WATCH SHORT" })).toBeVisible();
  await expect(page.locator(".modal-gates .gate-watch")).toHaveText("WATCH");
  await expect(page.getByRole("dialog").getByText("No order execution", { exact: true })).toBeVisible();
});

test("a short context without confirmed risk is pending, then live levels appear after confirmation", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString() } }));
  let confirmed = false;
  let documents = 0;
  page.on("request", (request) => { if (request.resourceType() === "document") documents++; });
  await page.route("**/api/research", (route) => route.fulfill({ json: { ...liveResearch, live_research_watch: {
    ...liveWatch, observed_at_utc: new Date().toISOString(), lifecycle: "ACTIVE_RESEARCH_WATCH", direction: "SHORT_CONTEXT",
    expires_at_utc: new Date(Date.now() + 300_000).toISOString(),
    data_quality: { ...liveResearch.data_quality, status: confirmed ? "CLEAR" : "WATCH", candle_gap_count: confirmed ? 0 : 1 },
    reference_levels_reason: confirmed ? "UNVALIDATED_REFERENCE_ONLY" : "TOP_DOWN_CONFIRMATION_REQUIRED",
    reference_levels: confirmed ? { entry: 4077.75, stop_loss: 4082.62, take_profit_1: 4072.88, take_profit_2: 4068.01, source_candle_close_utc: observed, quote_observed_at_utc: new Date().toISOString(), basis: "M5_ATR14_1R_2R_UNVALIDATED" } : null,
    top_down: { version: "top-down-v1", state: confirmed ? "CONFIRMED" : "REJECTED", direction: "SHORT_CONTEXT", observed_at_utc: new Date().toISOString(), timeframes: [], reason_codes: [], stages: [
      { stage: "RISK", required: true, state: confirmed ? "CONFIRMED" : "REJECTED", timeframes: [], evidence_timestamps: {}, reason_codes: ["EXISTING_SOURCE_AND_RISK_GATES"] },
      { stage: "TIMING", required: false, state: "REJECTED", timeframes: ["M1"], evidence_timestamps: {}, reason_codes: ["OPTIONAL_TIMING_CANNOT_OVERRIDE_HIGHER_TIMEFRAMES"] },
    ] },
    signal_proof: { publication_state: confirmed ? "ELIGIBLE" : "WITHHELD", performance_state: "UNVALIDATED", rule_versions: [], reason_codes: [], checks: [
      { code: "DATA_QUALITY_CLEAR", passed: confirmed, detail: "Integrity clear and spread within observed range" },
    ] },
  } } }));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "SHORT SETUP PENDING", exact: true })).toBeVisible();
  const levels = page.getByLabel("Research reference levels");
  await expect(levels).toContainText("Waiting for: Risk checks");
  await expect(levels.getByText("Entry", { exact: true })).toHaveCount(0);
  await expect(page.getByLabel("Signal publication proof")).toContainText("1 gap in completed M5 candles");
  confirmed = true;
  await expect(page.getByRole("heading", { name: "WATCH SHORT", exact: true })).toBeVisible({ timeout: 9_000 });
  await expect(levels.getByText("4,077.75", { exact: true })).toBeVisible();
  await expect(levels.getByText("TP1", { exact: true })).toBeVisible();
  await expect(levels.getByText("TP2", { exact: true })).toBeVisible();
  expect(documents).toBe(1);
});

test("a long context with price outside the scenario range is not presented as an entry signal", async ({ page }) => {
  await page.routeWebSocket("**/ws/live", () => {});
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date().toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch: {
    ...liveWatch, lifecycle: "ACTIVE_RESEARCH_WATCH", direction: "LONG_CONTEXT", expires_at_utc: new Date(Date.now() + 300_000).toISOString(),
    reference_levels: null, reference_levels_reason: "QUOTE_OUTSIDE_COMPLETED_M5_ATR",
  } });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "LONG SETUP PENDING", exact: true })).toBeVisible();
  await expect(page.getByLabel("Research reference levels")).toContainText("Price moved beyond the last completed M5 ATR");
  await expect(page.getByLabel("Research reference levels").getByText("Entry", { exact: true })).toHaveCount(0);
});

test("hides an old reference setup when the broker quote becomes stale", async ({ page }) => {
  const unsafeWatch = {
    ...liveWatch,
    lifecycle: "ACTIVE_RESEARCH_WATCH",
    direction: "SHORT_CONTEXT",
    reference_levels: { entry: 4077.75, stop_loss: 4082.62, take_profit_1: 4072.88, take_profit_2: 4068.01, source_candle_close_utc: observed, quote_observed_at_utc: observed, basis: "M5_ATR14_1R_2R_UNVALIDATED" },
  };
  await mockSnapshot(page, {
    connection: liveConnection,
    quote: { ...liveQuote, data_status: "STALE", tick_age_seconds: 12 },
    analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch: unsafeWatch,
  });
  await page.goto("/");
  const levels = page.getByLabel("Research reference levels");
  await expect(levels.getByText("No entry / stop / targets", { exact: true })).toBeVisible();
  await expect(levels.getByText("4,077.75", { exact: true })).toHaveCount(0);
});

test("keeps a workspace view addressable and restores it with browser back", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/?view=history");
  await expect(page.getByRole("heading", { name: "History" })).toBeVisible();
  await page.getByRole("button", { name: "Research network", exact: true }).click();
  await expect(page).toHaveURL(/view=research/);
  await page.goBack();
  await expect(page.getByRole("heading", { name: "History" })).toBeVisible();
});

test("history keeps prices and outcomes scannable while evidence is collapsed and filterable", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  const levelOutcome = { label_version: "price-level-observation-v1", state: "TP2_TOUCHED", review_state: "EXPIRED",
    source: "MT5_COMPLETED_BROKER_CANDLES", timeframe: "M1", tracking_end_utc: observed, observed_through_utc: observed,
    entry_touched_at_utc: observed, tp1_touched_at_utc: observed, tp2_touched_at_utc: observed, stop_touched_at_utc: null,
    first_barrier: "TP1", coverage_state: "COMPLETE", expected_bars: 59, observed_bars: 59, excluded_prefix_seconds: 0,
    favorable_excursion_r: 2, adverse_excursion_r: .5, reason_codes: [] };
  const entry = { ...signalHistory.entries[0], signal_id: "journal-1", signal_kind: "AUTOMATIC", broker_server: "MetaQuotes-Demo",
    decision: "WATCH_SHORT", expires_at_utc: "2026-01-01T00:00:00Z", summary: "Original decision explanation retained for audit.",
    reference_levels: { entry: 4078.15, stop_loss: 4083.15, take_profit_1: 4073.15, take_profit_2: 4068.15,
      source_candle_close_utc: observed, quote_observed_at_utc: observed, basis: "M5_ATR14_1R_2R_UNVALIDATED" },
    signal_proof: { publication_state: "ELIGIBLE", performance_state: "UNVALIDATED", checks: [
      { code: "FRESH_BROKER_QUOTE", passed: true, detail: "Decision-time quote verified" }], rule_versions: ["structure-alignment-v1"], reason_codes: [] },
    level_outcome: levelOutcome };
  await page.route("**/api/signals/history", route => route.fulfill({ json: { ...signalHistory,
    entries: [entry, { ...entry, signal_id: "journal-2", reference_levels: null, level_outcome: { ...levelOutcome, state: "DATA_GAP", coverage_state: "GAPS", observed_bars: 20 } }] } }));
  await page.goto("/?view=history");
  const records = page.locator(".signal-record");
  await expect(records).toHaveCount(2);
  const first = records.first();
  await expect(first.getByText("TP2 reached", { exact: true })).toBeVisible();
  await expect(first.getByText("Review expired", { exact: true })).toBeVisible();
  await expect(first.getByText("4,078.15", { exact: true })).toBeVisible();
  await expect(first.getByText(entry.summary, { exact: true })).not.toBeVisible();
  await expect(first.getByText("Decision-time quote verified", { exact: false })).not.toBeVisible();
  await first.getByText("Details", { exact: true }).click();
  await expect(first.getByText(entry.summary, { exact: true })).toBeVisible();
  await expect(first.getByText("Decision-time quote verified", { exact: false })).toBeVisible();
  await first.getByText("Details", { exact: true }).click();
  await page.getByLabel("Filter signal outcomes").selectOption("uncertain");
  await expect(records).toHaveCount(1);
  await expect(records.first()).toContainText("Incomplete price history");
  await expect(records.first()).toContainText("Levels unavailable");
  await page.getByLabel("Filter signal outcomes").selectOption("stops");
  await expect(records).toHaveCount(0);
  await expect(page.getByText("No signals match this outcome filter.")).toBeVisible();
  await page.getByLabel("Filter signal outcomes").selectOption("all");
  await expect(records).toHaveCount(2);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("older history rejects another source and can retry without losing the latest page", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  let wrongSource = true;
  const outcome_summary = { automatic_signals: 0, overlapping_clusters: 0, favorable_closes: 0, adverse_closes: 0,
    outcome_counts: {}, performance_state: "INSUFFICIENT_INDEPENDENT_EVIDENCE", reason_codes: [], offset: 0, has_more: true, scope: "CURRENT_PAGE_SAME_BROKER" };
  await page.route("**/api/signals/history**", route => {
    if (route.request().url().includes("offset=50")) return route.fulfill({ json: { ...signalHistory,
      broker_server: wrongSource ? "Other-Broker" : "MetaQuotes-Demo",
      entries: [{ ...signalHistory.entries[0], signal_id: "older-review", summary: "Older saved review" }], outcome_summary: { ...outcome_summary, offset: 50, has_more: false } } });
    return route.fulfill({ json: { ...signalHistory, outcome_summary } });
  });
  await page.goto("/?view=history");
  await page.getByRole("button", { name: "Older history", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Older history could not be loaded");
  await expect(page.locator(".manual-history")).toContainText(signalHistory.entries[0].summary);
  wrongSource = false;
  await page.getByRole("button", { name: "Older history", exact: true }).click();
  await expect(page.getByRole("button", { name: "Back to latest" })).toBeVisible();
  await page.locator(".manual-history > summary").click();
  await expect(page.getByText("Older saved review", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Back to latest" }).click();
  await expect(page.locator(".manual-history")).toContainText(signalHistory.entries[0].summary);
  await expect(page.getByRole("alert")).toHaveCount(0);
});

test("alerts on a new qualified signal and shows its frozen levels and proof in history", async ({ page }) => {
  const now = Date.now();
  let entries: object[] = [];
  let quoteState: "LIVE" | "STALE" = "LIVE";
  await mockSnapshot(page, { connection: liveConnection, quote: { ...liveQuote, observed_at_utc: new Date(now).toISOString() }, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: {
    ...liveQuote, data_status: quoteState, observed_at_utc: new Date().toISOString(), tick_age_seconds: quoteState === "LIVE" ? 0.2 : 12,
  } }));
  await page.route("**/api/signals/history", (route) => route.fulfill({ json: { ...signalHistory, entries } }));
  await page.goto("/");
  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByText("No automatic signals yet")).toBeVisible();

  entries = [{
    signal_id: "auto-qualified-1", provided_at_utc: new Date(now).toISOString(), symbol: "XAUUSD",
    source: "PYONTRADING2_LIVE_RESEARCH_WATCH", source_timestamp_utc: new Date(now - 300_000).toISOString(),
    data_status: "LIVE", analysis_mode: "AUTOMATIC_RESEARCH_WATCH_V1", signal_kind: "AUTOMATIC",
    broker_server: "MetaQuotes-Demo", feature_set_version: "mtf-research-v4",
    decision: "WATCH_LONG", market_context: "UPWARD_STRUCTURE", summary: "Qualified completed-candle research watch.",
    event_risk_state: "NO_EVENT_IN_EXPORT", paper_status: "NOT_CREATED", input_fingerprint: "frozen-proof",
    reason_codes: ["PERFORMANCE_UNVALIDATED", "NO_ORDER_EXECUTION"],
    expires_at_utc: new Date(now + 300_000).toISOString(),
    reference_levels: { entry: 4078.15, stop_loss: 4073.15, take_profit_1: 4083.15, take_profit_2: 4088.15,
      source_candle_close_utc: new Date(now - 300_000).toISOString(), quote_observed_at_utc: new Date(now).toISOString(), basis: "M5_ATR14_1R_2R_UNVALIDATED" },
    signal_proof: { publication_state: "ELIGIBLE", performance_state: "UNVALIDATED", checks: [
      { code: "FRESH_BROKER_QUOTE", passed: true, detail: "Live quote" },
      { code: "COMPLETED_MTF_ALIGNMENT", passed: true, detail: "Completed candles" },
    ], rule_versions: ["structure-alignment-v1"], reason_codes: ["PERFORMANCE_UNVALIDATED"] },
  }];

  await expect(page.getByLabel("New research signal")).toContainText("WATCH LONG", { timeout: 12_000 });
  await expect(page.locator(".signal-history-card")).toContainText("4,078.15");
  await expect(page.locator(".signal-history-card")).toContainText("4,073.15");
  await expect(page.locator(".signal-history-card")).toContainText("4,083.15");
  await expect(page.locator(".signal-history-card")).toContainText("4,088.15");
  await expect(page.locator(".signal-history-card")).toContainText("2/2 source checks");
  await expect(page.locator(".signal-history-card")).toContainText("Unvalidated performance");
  await expect(page.locator(".signal-history-card")).toContainText("12-bar follow-up: awaiting completed candles");
  entries = [{ ...entries[0], forward_outcome: {
    signal_id: "auto-qualified-1", label_version: "m5-12-close-direction-v1", broker_server: "MetaQuotes-Demo",
    horizon_bars: 12, anchor_close_utc: new Date(now - 300_000).toISOString(),
    outcome_close_utc: new Date(now + 3_300_000).toISOString(),
    anchor_close: 4078.15, outcome_close: 4080.15, directional_change: 2,
    directional_state: "FAVORABLE", source: "MT5_COMPLETED_M5_CANDLES",
    labelled_at_utc: new Date(now + 3_300_000).toISOString(),
  } }];
  await expect(page.locator(".signal-history-card")).toContainText("12-bar follow-up: favorable", { timeout: 8_000 });
  await expect(page.locator(".signal-history-card")).toContainText("Not a fill or P&L");
  quoteState = "STALE";
  await expect(page.getByLabel("New research signal")).toHaveCount(0, { timeout: 8_000 });
});

test("withdraws last-known live prices and levels when quote packets stop", async ({ page }) => {
  const staleWatch = {
    ...liveWatch,
    lifecycle: "ACTIVE_RESEARCH_WATCH",
    direction: "SHORT_CONTEXT",
    expires_at_utc: new Date(Date.now() + 5 * 60_000).toISOString(),
    reference_levels: { entry: 4077.75, stop_loss: 4082.62, take_profit_1: 4072.88, take_profit_2: 4068.01, source_candle_close_utc: observed, quote_observed_at_utc: observed, basis: "M5_ATR14_1R_2R_UNVALIDATED" },
  };
  await mockSnapshot(page, {
    connection: liveConnection,
    quote: { ...liveQuote, observed_at_utc: new Date(Date.now() - 12_000).toISOString() },
    analysis: liveAnalysis, candles: liveCandles, research: liveResearch, liveWatch: staleWatch,
  });
  await page.goto("/");
  await expect(page.locator(".status-block")).toContainText("STALE");
  await expect(page.getByRole("status", { name: "Market feed status" })).toContainText("recorded candles");
  await expect(page.getByRole("heading", { name: "SOURCE STALE" })).toBeVisible();
  await expect(page.getByLabel("Research reference levels")).toContainText("No entry / stop / targets");
  await expect(page.locator(".quotes")).not.toContainText("4077.75");
});

test("briefly future tick packets keep only a still-fresh verified price until maturity", async ({ page }) => {
  let socket: import("@playwright/test").WebSocketRoute | undefined;
  await page.routeWebSocket("**/ws/live", (next) => { socket = next; });
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: { ...liveQuote, observed_at_utc: new Date().toISOString(), tick_age_seconds: .1 } }));
  await page.goto("/");
  await expect(page.locator(".quotes")).toContainText("4077.75");
  await page.clock.install();
  await page.clock.pauseAt(new Date(Date.now() + 1000));
  await page.clock.runFor(1000);
  const at = await page.evaluate(() => Date.now());
  socket!.send(JSON.stringify({ type: "quote", sequence: 100, observed_at_utc: new Date(at).toISOString(),
    payload: { ...liveQuote, observed_at_utc: new Date(at).toISOString(), tick_age_seconds: .1 } }));
  await page.clock.runFor(20);
  socket!.send(JSON.stringify({ type: "quote", sequence: 101, observed_at_utc: new Date(at + 20).toISOString(),
    payload: { ...liveQuote, bid: 4080.25, ask: 4080.65, observed_at_utc: new Date(at + 20).toISOString(), tick_age_seconds: -.4 } }));
  await page.clock.runFor(100);
  await expect(page.locator(".quotes")).toContainText("4077.75");
  await expect(page.locator(".status-block strong")).toHaveText("LIVE");
  await page.clock.runFor(1000);
  await expect(page.locator(".quotes")).toContainText("4080.25");
  await expect(page.locator(".status-block strong")).toHaveText("LIVE");
});

test("feed transitions and transient request errors do not resize or unfit the desktop chart", async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 768 });
  let socket: import("@playwright/test").WebSocketRoute | undefined;
  let failQuote = false;
  await page.routeWebSocket("**/ws/live", (next) => { socket = next; });
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.route("**/api/quote", (route) => route.fulfill(failQuote
    ? { status: 503, json: { detail: "TEMPORARY_QUOTE_FAILURE" } }
    : { json: { ...liveQuote, observed_at_utc: new Date().toISOString(), tick_age_seconds: .1 } }));
  await page.goto("/");
  const canvas = page.locator(".chart-canvas");
  await expect(canvas).toBeVisible();
  await expect(page.locator("main")).toHaveClass(/market-desk-page/);
  const before = (await canvas.boundingBox())!;
  socket!.send(JSON.stringify({ type: "quote", sequence: 100, observed_at_utc: new Date().toISOString(),
    payload: { ...liveQuote, observed_at_utc: new Date().toISOString(), data_status: "STALE", tick_age_seconds: 20 } }));
  await expect(page.getByRole("status", { name: "Market feed status" })).toContainText("recorded candles");
  const stale = (await canvas.boundingBox())!;
  expect(Math.abs(stale.y - before.y)).toBeLessThanOrEqual(1);
  expect(Math.abs(stale.height - before.height)).toBeLessThanOrEqual(1);
  failQuote = true;
  socket!.send(JSON.stringify({ type: "provider_status", sequence: 101, observed_at_utc: new Date().toISOString(),
    payload: { data_status: "SOURCE_ERROR", reason_codes: ["TEMPORARY_QUOTE_FAILURE"] } }));
  await expect(page.getByRole("alert")).toContainText("Unable to refresh broker data");
  await expect(page.locator("main")).toHaveClass(/market-desk-page/);
  const failed = (await canvas.boundingBox())!;
  expect(Math.abs(failed.height - before.height)).toBeLessThanOrEqual(1);
  await expect(page.locator(".today-events-card")).toBeInViewport({ ratio: 1 });
  failQuote = false;
  socket!.send(JSON.stringify({ type: "quote", sequence: 102, observed_at_utc: new Date().toISOString(),
    payload: { ...liveQuote, observed_at_utc: new Date().toISOString(), tick_age_seconds: .1 } }));
  await expect(page.getByRole("alert")).toHaveCount(0, { timeout: 12_000 });
  await expect(page.locator("main")).toHaveClass(/market-desk-page/);
});

test("clock-pending archive chart recovers on the first verified live stream quote", async ({ page }) => {
  let socket: import("@playwright/test").WebSocketRoute | undefined;
  let nativeReady = false;
  await page.routeWebSocket("**/ws/live", (next) => { socket = next; });
  const pending = { ...liveQuote, data_status: "SOURCE_ERROR", bid: null, ask: null,
    reason_codes: ["BROKER_CLOCK_CALIBRATION_PENDING"] };
  const archive = { ...liveCandles, source: "MT5_LOCAL_ARCHIVE", data_status: "STALE",
    reason_codes: ["RECORDED_HISTORY_ONLY"], candles: liveCandles.candles.map((bar) => ({ ...bar, completed: true })) };
  await mockSnapshot(page, { connection: liveConnection, quote: pending, analysis: unavailableAnalysis,
    candles: archive, research: unavailableResearch });
  await page.route("**/api/quote", (route) => route.fulfill({ json: nativeReady
    ? { ...liveQuote, observed_at_utc: new Date().toISOString(), tick_age_seconds: .1 } : pending }));
  await page.route("**/api/candles?**", (route) => route.fulfill({ json: nativeReady ? liveCandles : archive }));
  await page.goto("/");
  await expect(page.locator(".chart-canvas")).toBeVisible();
  await expect(page.locator(".source-chip")).toContainText("RECORDED HISTORY");
  await expect(page.locator(".status-block")).toContainText("VERIFYING CLOCK");
  await expect(page.locator(".quotes")).not.toContainText("4077.75");
  await page.getByText("Source help & retry", { exact: true }).click();
  await expect(page.getByRole("button", { name: "Check source", exact: true })).toBeVisible();
  nativeReady = true;
  socket!.send(JSON.stringify({ type: "quote", sequence: 100, observed_at_utc: new Date().toISOString(),
    payload: { ...liveQuote, observed_at_utc: new Date().toISOString(), tick_age_seconds: .1 } }));
  await expect(page.locator(".source-chip")).not.toContainText("RECORDED HISTORY", { timeout: 3_000 });
  await expect(page.getByRole("status", { name: "Market feed status" })).toHaveCount(0);
});

test("backtest risk shows missing costs as unavailable rather than zero", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: unavailableQuote, analysis: unavailableAnalysis,
    candles: liveCandles, research: unavailableResearch });
  await page.route("**/api/backtests/run", (route) => route.fulfill({ json: {
    source: "TEST_RESEARCH", observed_at_utc: observed, source_timestamp_utc: observed, data_status: "STALE", reason_codes: [],
    run_id: "test-risk", symbol: "XAUUSD", timeframe: "M5", completed_candles: 100, results: [],
    cost_model: "Unavailable", limitation: "Research observations only", risk_analysis: {
      version: "m5-fixed-risk-stress-v1", state: "REVIEW_REQUIRED", promotion: "NOT_APPROVED", point_available: false,
      strategies: [{ strategy_id: "PRICE_STRUCTURE_BASELINE", overlap_excluded: 2, boundary_excluded: 1,
        partitions: [{ partition: "held_out", observations: 2, max_adverse_excursion_price: 3.5,
          tail_state: "INSUFFICIENT_TAIL_SAMPLE", scenarios: [{ scenario: "recorded_spread", usable_observations: 0,
            mean_spread_adjusted_points: null, max_drawdown_points: null, longest_adverse_streak: null }] }] }],
    },
  } }));
  await page.goto("/?view=validation");
  await page.getByRole("button", { name: "Run backtest", exact: true }).click();
  await page.getByText("Risk stress analysis", { exact: true }).click();
  const risk = page.getByRole("region", { name: "Historical risk analysis" });
  await expect(risk).toContainText("Unavailable");
  await expect(risk).toContainText("3.50");
  await expect(risk).toContainText("Not account P&L");
  await expect(risk).toContainText("Not enough observations for tail estimates");
  await expect(page.getByText("Direction labels are not a TP/SL win rate or proof of net profitability.", { exact: false })).toBeVisible();
});

test("keeps essential desktop trading labels legible", async ({ page }) => {
  await mockSnapshot(page, { connection: liveConnection, quote: liveQuote, analysis: liveAnalysis, candles: liveCandles, research: liveResearch });
  await page.goto("/");
  await expect(page.locator(".status-block small")).toHaveCSS("font-size", "10px");
  await expect(page.getByRole("button", { name: "Market desk" })).toHaveCSS("font-size", page.viewportSize()!.width <= 600 ? "12px" : "13px");
  await expect(page.locator(".chart-options summary")).toHaveCSS("font-size", "12px");
  await expect(page.locator(".live-watch-metrics span").first()).toHaveCSS("font-size", "11px");
});
