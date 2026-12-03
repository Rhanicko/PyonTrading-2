import { afterEach, expect, test, vi } from "vitest";
import { api } from "../src/services/api";

afterEach(() => { vi.unstubAllGlobals(); vi.useRealTimers(); });

test("settings, manual review and backtest writes carry owner access only in their header", async () => {
  const requests: Array<{path: string; options: RequestInit}> = [];
  vi.stubGlobal("fetch", async (path: string, options: RequestInit) => {
    requests.push({path, options});
    return new Response(JSON.stringify({job_state: "COMPLETE"}));
  });
  await api.updateSettings({ timezone: "Asia/Manila", max_risk_percent: .25 }, "test-owner");
  await api.analyzeResearch("test-owner");
  await api.runBacktest("test-owner");
  await api.validateArchive(undefined, undefined, "test-owner");
  expect(requests.map(r => r.path)).toEqual(["/api/settings", "/api/research/analyze", "/api/backtests/run", "/api/backtests/validate"]);
  for (const request of requests) {
    expect(new Headers(request.options.headers).get("X-Pyon-Operator-Token")).toBe("test-owner");
    expect(request.path).not.toContain("test-owner");
    expect(request.options.body).not.toContain("test-owner");
  }
});

test("a stalled live read times out so the next poll can recover", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", (_path: string, options: RequestInit) => new Promise((_resolve, reject) => {
    options.signal?.addEventListener("abort", () => reject(options.signal?.reason), { once: true });
  }));
  const result = expect(api.research()).rejects.toThrow("REQUEST_TIMEOUT");
  await vi.advanceTimersByTimeAsync(15_001);
  await result;
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ data_status: "LIVE" }), { status: 200 }));
  expect(await api.research()).toEqual({ data_status: "LIVE" });
});

test("stalled settings writes time out and release the controls for retry", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", (_path: string, options: RequestInit) => new Promise((_resolve, reject) => {
    options.signal?.addEventListener("abort", () => reject(options.signal?.reason), { once: true });
  }));
  const result = expect(api.updateStrategySetting("RANGE_BREAKOUT", false, "test-token")).rejects.toThrow("REQUEST_TIMEOUT");
  await vi.advanceTimersByTimeAsync(15_001);
  await result;
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ settings: [] })));
  expect(await api.updateStrategySetting("RANGE_BREAKOUT", false, "test-token")).toEqual({ settings: [] });
});

test("archive validation can be aborted when its broker scope or view changes", async () => {
  const controller = new AbortController();
  vi.stubGlobal("fetch", (_path: string, options: RequestInit) => new Promise((_resolve, reject) => {
    options.signal?.addEventListener("abort", () => reject(new Error("ARCHIVE_ABORTED")), { once: true });
  }));
  const pending = api.validateArchive(controller.signal);
  const rejected = expect(pending).rejects.toThrow("ARCHIVE_ABORTED");
  controller.abort();
  await rejected;
});

test("long archive jobs poll status without repeating the expensive POST", async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ job_state: "RUNNING", job_id: "audit-job" })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ job_state: "COMPLETE", job_id: "audit-job", completed_candles: 32156 })));
  vi.stubGlobal("fetch", fetcher);
  const states: string[] = [];
  const pending = api.validateArchive(undefined, (job) => states.push(job.job_state ?? "COMPLETE"));
  await vi.advanceTimersByTimeAsync(2001);
  expect((await pending).completed_candles).toBe(32156);
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(fetcher.mock.calls[0][1].method).toBe("POST");
  expect(fetcher.mock.calls[1][0]).toBe("/api/backtests/validate/audit-job");
  expect(states).toEqual(["RUNNING", "COMPLETE"]);
});

test("leaving during the archive polling delay stops future status requests", async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({ job_state: "RUNNING", job_id: "audit-job" })));
  vi.stubGlobal("fetch", fetcher);
  const controller = new AbortController();
  const pending = api.validateArchive(controller.signal);
  const rejected = expect(pending).rejects.toThrow();
  await vi.advanceTimersByTimeAsync(100);
  controller.abort();
  await rejected;
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetcher).toHaveBeenCalledTimes(1);
});

test("failed or lost server archive jobs are visible and can be retried", async () => {
  const fetcher = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ job_state: "FAILED", reason_codes: ["ARCHIVE_JOB_NOT_FOUND_RETRY_VALIDATION"] })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ job_state: "COMPLETE", completed_candles: 30000 })));
  vi.stubGlobal("fetch", fetcher);
  await expect(api.validateArchive()).rejects.toThrow("ARCHIVE_JOB_NOT_FOUND_RETRY_VALIDATION");
  expect((await api.validateArchive()).completed_candles).toBe(30000);
});

test("archive polling rejects a changed job identity or broker before accepting its result", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ job_state: "RUNNING", job_id: "one", broker_server: "A", symbol: "XAUUSD" })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ job_state: "COMPLETE", job_id: "two", broker_server: "B", symbol: "XAUUSD" }))));
  const rejected = expect(api.validateArchive()).rejects.toThrow("BROKER_SOURCE_CHANGED_RETRY_VALIDATION");
  await vi.advanceTimersByTimeAsync(2001);
  await rejected;
});

test("a forever-running archive job eventually releases the browser for retry", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", async () => new Response(JSON.stringify({ job_state: "RUNNING", job_id: "one" })));
  const rejected = expect(api.validateArchive()).rejects.toThrow("ARCHIVE_JOB_STILL_RUNNING_REFRESH_RESULTS");
  await vi.advanceTimersByTimeAsync(1);
  vi.setSystemTime(Date.now()+16*60_000);
  await vi.advanceTimersByTimeAsync(2001);
  await rejected;
});

test("coordinator replay polls a scoped job without resubmitting or leaking the operator token", async () => {
  vi.useFakeTimers();
  const scope = { broker_server: "Broker-A", symbol: "XAUUSD", job_id: "coordinator-job" };
  const report = { ...scope, evaluated: 250 };
  const fetcher = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ ...scope, job_state: "RUNNING", progress: { stage: "READING_ARCHIVE", completed: 0, total: 0 } })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ ...scope, job_state: "COMPLETE", result: report })));
  vi.stubGlobal("fetch", fetcher);
  const states: string[] = [];
  const pending = api.runArchiveReplay(10, "test-owner", undefined, (job) => states.push(job.job_state));
  await vi.advanceTimersByTimeAsync(2001);
  expect(await pending).toEqual(report);
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(fetcher.mock.calls[0][1].headers["X-Pyon-Operator-Token"]).toBe("test-owner");
  expect(fetcher.mock.calls[1][0]).toBe("/api/research/intelligence/archive-replay/coordinator-job");
  expect(fetcher.mock.calls[1][1].headers["X-Pyon-Operator-Token"]).toBeUndefined();
  expect(states).toEqual(["RUNNING", "COMPLETE"]);
});

test("coordinator polling rejects source changes and interrupted jobs", async () => {
  vi.useFakeTimers();
  const scope = { broker_server: "Broker-A", symbol: "XAUUSD", job_id: "coordinator-job" };
  const fetcher = vi.fn().mockResolvedValueOnce(new Response(JSON.stringify({ ...scope, job_state: "RUNNING" })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ ...scope, broker_server: "Broker-B", job_state: "COMPLETE", result: {} })))
    .mockResolvedValueOnce(new Response(JSON.stringify({ ...scope, job_state: "INTERRUPTED_SERVER_RESTART" })));
  vi.stubGlobal("fetch", fetcher);
  const rejection = expect(api.runArchiveReplay(10, "test-owner")).rejects.toThrow("BROKER_SOURCE_CHANGED");
  await vi.advanceTimersByTimeAsync(2001);
  await rejection;
  await expect(api.runArchiveReplay(10, "test-owner")).rejects.toThrow("INTERRUPTED_SERVER_RESTART");
});

test("leaving coordinator replay stops status polling, not the server job", async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify({ broker_server: "Broker-A", symbol: "XAUUSD", job_id: "job", job_state: "RUNNING" })));
  vi.stubGlobal("fetch", fetcher);
  const controller = new AbortController();
  const rejected = expect(api.runArchiveReplay(10, "owner", controller.signal)).rejects.toThrow();
  await vi.advanceTimersByTimeAsync(50);
  controller.abort();
  await rejected;
  await vi.advanceTimersByTimeAsync(5000);
  expect(fetcher).toHaveBeenCalledTimes(1);
});
