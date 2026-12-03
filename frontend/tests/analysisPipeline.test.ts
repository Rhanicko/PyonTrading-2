import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { AnalysisPipeline } from "../src/components/AnalysisPipeline";
import type { Research, ResearchPipelineStatus } from "../src/types/api";

test("publication readiness cannot override a worker-health veto or blocked coverage", () => {
  const now = "2026-11-20T00:00:00Z";
  const envelope = { source: "TEST_BROKER", source_timestamp_utc: now, observed_at_utc: now, data_status: "LIVE" as const, reason_codes: [] };
  const research: Research = {
    ...envelope, symbol: "XAUUSD", research_window_hours: 24, market_state: "WATCH SHORT", validation_state: "NOT_VALIDATED",
    analysis_timeframes: [], evidence_observations: 0, data_quality: null, session_regime: null, cross_market: [], official_macro_sources: [],
    event_risk_state: "CLEAR", strategy_ensemble: null, professional_analysis: null, operations: null,
    bots: [{ ...envelope, bot_id: "chart", label: "Chart analyst", source_url: null, state: "OBSERVING", updated_at_utc: now,
      summary: "Fixture completed-bar review", skills: [], facts: [], evidence_count: 0, decision_id: "same-decision" }],
    live_research_watch: { ...envelope, symbol: "XAUUSD", decision_id: "same-decision", lifecycle: "ACTIVE_RESEARCH_WATCH", direction: "SHORT_CONTEXT",
      evidence_score: 100, evidence_score_basis: "EVIDENCE_COVERAGE_NOT_PROBABILITY", active_from_utc: now, scheduled_review_at_utc: "2026-11-20T00:05:00Z",
      expires_at_utc: "2026-11-20T00:05:00Z", summary: "Fixture watch", invalidation_conditions: [], gates: [], analysis_timeframes: [], data_quality: null,
      event_risk_state: "CLEAR", strategy_ensemble: null, signal_proof: { publication_state: "ELIGIBLE", performance_state: "UNVALIDATED",
        checks: [{ code: "SOURCE", passed: true, detail: "Fixture source" }], rule_versions: [], reason_codes: [] } },
  };
  const pipeline: ResearchPipelineStatus = { state: "RUNNING", enabled: true, symbol: "XAUUSD", last_cycle_at_utc: now, last_error: null,
    coverage: { state: "CURRENT", worker_health: "RUNNING", publication_state: "CHECK_PROOF", broker_server: "TEST_BROKER",
      identity_scope: "SYMBOL_ONLY_LEGACY_RUNS", latest_completed_m5_open_utc: now, latest_decision_m5_open_utc: now,
      unprocessed_archived_bars: 0, first_unprocessed_m5_open_utc: null } };
  const render = (value: ResearchPipelineStatus) => renderToStaticMarkup(createElement(AnalysisPipeline, {
    quoteStatus: "LIVE", pipeline: value, research, history: null, nowMs: Date.parse(now),
  }));
  expect(render(pipeline)).toContain("Publication gates passed");
  for (const coverage of [
    { ...pipeline.coverage!, worker_health: "ERROR" as const },
    { ...pipeline.coverage!, publication_state: "BLOCKED" as const },
    undefined,
  ]) {
    const html = render({ ...pipeline, coverage });
    expect(html).toContain("Publication withheld");
    expect(html).not.toContain("Publication gates passed");
  }
});

test("a running worker cannot make a stale market source look ready for publication", () => {
  const html = renderToStaticMarkup(createElement(AnalysisPipeline, {
    quoteStatus: "STALE", research: null, history: null, nowMs: 0,
    pipeline: { state: "RUNNING", enabled: true, symbol: "XAUUSD", last_cycle_at_utc: null, last_error: null },
  }));
  expect(html).toContain("STALE");
  expect(html).toContain("Publication withheld");
  expect(html).toContain("Alignment unverified");
  expect(html).not.toContain("Publication gates passed");
});

test("empty outcome history never becomes a confidence or performance claim", () => {
  const html = renderToStaticMarkup(createElement(AnalysisPipeline, {
    quoteStatus: "LIVE", research: null, history: null, pipeline: null, nowMs: 0,
  }));
  expect(html).toContain("History unavailable");
  expect(html).toContain("Profitability not established");
  expect(html).not.toContain("0 published");
});
