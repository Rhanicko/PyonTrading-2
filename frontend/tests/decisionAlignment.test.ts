import { describe, expect, it } from "vitest";
import { isDecisionAligned } from "../src/services/decisionAlignment";

describe("decision evidence alignment", () => {
  it("rejects a watch or bot from another evaluation", () => {
    const snapshot = { observed_at_utc: "2026-11-16T00:00:00Z", decision_trace: { decision_id: "A", evaluated_at_utc: "2026-11-16T00:00:00Z" }, bots: [{ decision_id: "A" }], live_research_watch: { decision_id: "A" } };
    expect(isDecisionAligned(snapshot)).toBe(true);
    expect(isDecisionAligned({ ...snapshot, bots: [{ decision_id: "B" }] })).toBe(false);
    expect(isDecisionAligned({ ...snapshot, live_research_watch: { decision_id: "B" } })).toBe(false);
    expect(isDecisionAligned({ ...snapshot, observed_at_utc: "2026-11-16T00:00:05Z" })).toBe(false);
  });
  it("allows older untraced responses without inventing trace evidence", () => {
    expect(isDecisionAligned({ observed_at_utc: "2026-11-16T00:00:00Z", bots: [], live_research_watch: null })).toBe(true);
  });
});
