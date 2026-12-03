import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { ResearchBotNetwork } from "../src/components/ResearchBotNetwork";

it("separates core votes, vetoes and contextual features", () => {
  const output = renderToStaticMarkup(createElement(ResearchBotNetwork, {
    bots: [], professional: null, pipeline: null, error: null, nowMs: Date.now(),
    onSources() {}, onMonitoring() {},
  }));
  expect(output).toContain("Core directional votes");
  expect(output).toContain("Professional risk modules");
  expect(output).toContain("Context only");
});

it("does not claim the background worker has run before its first completed cycle", () => {
  const output = renderToStaticMarkup(createElement(ResearchBotNetwork, {
    bots: [], professional: null, pipeline: { state: "RUNNING", enabled: true,
      symbol: "XAUUSD", last_cycle_at_utc: null, last_error: null },
    error: null, nowMs: Date.now(), onSources() {}, onMonitoring() {},
  }));
  expect(output).toContain("Research starting");
  expect(output).not.toContain("Background research running");
});

it("shows historical calibration as separate work, not a blocked live worker", () => {
  const output = renderToStaticMarkup(createElement(ResearchBotNetwork, {
    bots: [], professional: null, pipeline: { state: "RUNNING", enabled: true,
      symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(), last_error: null,
      metrics: { calibration_state: "RUNNING" } },
    error: null, nowMs: Date.now(), onSources() {}, onMonitoring() {},
  }));
  expect(output).toContain("Background research running");
  expect(output).toContain("Historical calibration is running separately");
});

it("keeps a recovered failure visible without mistaking archive gaps for queued jobs", () => {
  const output = renderToStaticMarkup(createElement(ResearchBotNetwork, {
    bots: [], professional: null, pipeline: { state: "RUNNING", enabled: true,
      symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(), last_error: null,
      coverage: { state: "CURRENT_WITH_GAPS", worker_health: "RUNNING", publication_state: "CHECK_PROOF",
        broker_server: "Demo", identity_scope: "SYMBOL_ONLY_LEGACY_RUNS", latest_completed_m5_open_utc: null,
        latest_decision_m5_open_utc: null, unprocessed_archived_bars: 3457, first_unprocessed_m5_open_utc: null },
      metrics: { pending_jobs: 0, worker_failures: 1,
        last_failure: { at_utc: "2026-11-27T12:00:00Z", stage: "RESEARCH_CYCLE", error_type: "OperationalError", sqlite_errorcode: 5 } } },
    error: null, nowMs: Date.now(), onSources() {}, onMonitoring() {},
  }));
  expect(output).toContain("Last worker failure");
  expect(output).toContain("OperationalError");
  expect(output).toContain("3,457 historical bars without decisions");
  expect(output).toContain("0 queued or running jobs");
});

it("shows the latest durable failed job even after the worker restarts", () => {
  const output = renderToStaticMarkup(createElement(ResearchBotNetwork, {
    bots: [], professional: null, pipeline: { state: "RUNNING", enabled: true,
      symbol: "XAUUSD", last_cycle_at_utc: new Date().toISOString(), last_error: null,
      latest_failed_job: { anchor_time_utc: "2026-11-27T12:00:00Z", completed_at_utc: "2026-11-27T12:01:00Z",
        reason_codes: ["RESEARCH_WORKER_ERROR", "OperationalError", "SQLITE_BUSY"] } },
    error: null, nowMs: Date.now(), onSources() {}, onMonitoring() {},
  }));
  expect(output).toContain("Last recorded failed job");
  expect(output).toContain("SQLITE_BUSY");
});
