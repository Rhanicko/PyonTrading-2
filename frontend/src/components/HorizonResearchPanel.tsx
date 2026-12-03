import type { TimeframeEvidence } from "../types/api";
import { horizonResearch } from "../services/horizonResearch";

interface Props { evidence: TimeframeEvidence[]; observedAt: string | null | undefined; current: boolean }

export function HorizonResearchPanel({ evidence, observedAt, current }: Props) {
  const names = { MINUTE: "Minute context", HOUR: "Hour context", DAY: "Day context" };
  const states = { BULLISH: "Bullish structure", BEARISH: "Bearish structure", MIXED: "Mixed structure", UNAVAILABLE: "Unavailable" };
  return <section className="horizon-research" aria-label="Research across timeframes">
    <div className="horizon-research-heading"><strong>Timeframe context</strong><span>Shared review</span></div>
    <ul>{horizonResearch(evidence, observedAt, current).map((item) => <li key={item.id}>
      <div><strong>{names[item.id]}</strong><small>{item.frames.join(" / ")}</small></div>
      <div><b className={`horizon-${item.state.toLowerCase()}`}>{states[item.state]}</b>
        {item.unavailableFrames.length > 0 && <small>{current ? `Check ${item.unavailableFrames.join(" / ")}` : "Awaiting current review"}</small>}</div>
    </li>)}</ul>
    <p>Completed-candle structure; not separate signals or holding-time predictions.</p>
  </section>;
}
