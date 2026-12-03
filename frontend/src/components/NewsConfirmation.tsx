import { pht } from "../services/format";
import type { NewsConfirmation, NewsEventIntelligence, NewsReaction } from "../types/news";

const stageLabels: Record<NewsConfirmation["stage"], string> = {
  UNVERIFIED: "Unverified", BEFORE_RELEASE: "Before release", WAITING: "Waiting for reaction",
  EARLY_REACTION: "Early reaction", M5_OBSERVED: "M5 move observed", PERSISTENT_REACTION: "Persistent reaction",
  MIXED_EVIDENCE: "Mixed evidence",
};

function move(reaction: NewsReaction | undefined, timeframe: string) {
  return reaction?.state === "OBSERVED" && reaction.change_percent !== null
    ? `${timeframe} ${reaction.direction} ${reaction.change_percent > 0 ? "+" : ""}${reaction.change_percent.toFixed(3)}%`
    : `${timeframe} pending`;
}

export function NewsConfirmationSummary({ event }: { event: NewsEventIntelligence }) {
  const confirmation = event.confirmation;
  if (!confirmation) return null;
  return <div className="news-confirmation-summary" aria-label="News confirmation result">
    <div><strong className={confirmation.stage === "MIXED_EVIDENCE" ? "news-conflict" : undefined}>{stageLabels[confirmation.stage]}</strong><span>{confirmation.evidence_level.toLowerCase()} evidence</span></div>
    <div><span>{move(event.early_reaction, "M1")}</span><span>{move(event.reaction, "M5")}</span></div>
    <small>{confirmation.source_agreement === "CONFLICT" ? "Official/public value conflict" : confirmation.source_agreement === "MATCH" ? "Official/public values match" : "Official actual unverified"} · Not a probability or signal</small>
  </div>;
}

export function NewsConfirmationDetails({ event }: { event: NewsEventIntelligence }) {
  const confirmation = event.confirmation;
  if (!confirmation) return null;
  const early = event.early_reaction;
  const calculation = event.surprise_calculation;
  return <section className="news-confirmation-detail" aria-label="News confirmation evidence">
    <h4>{stageLabels[confirmation.stage]} <small>{confirmation.evidence_level.toLowerCase()} evidence · Not a probability or signal</small></h4>
    <p>{confirmation.summary}</p>
    <dl className="news-release-values">
      <div><dt>Early completed M1</dt><dd>{move(early, "M1")}</dd></div>
      <div><dt>Completed M5</dt><dd>{move(event.reaction, "M5")}</dd></div>
      <div><dt>Actual − forecast</dt><dd>{calculation?.delta != null ? `${calculation.delta > 0 ? "+" : ""}${calculation.delta.toLocaleString("en-US", { maximumFractionDigits: 6 })} ${calculation.units === "PERCENTAGE_POINTS" ? "pp" : calculation.units === "COUNT" ? "count" : "source units"}` : "Unavailable"}</dd></div>
    </dl>
    {event.pre_release_consensus ? <p>Observed pre-release forecast: {event.pre_release_consensus.forecast} · {event.pre_release_consensus.source} · observed before release at {pht(event.pre_release_consensus.known_at_utc)} PHT. Not verified market-wide consensus.</p> : <p>No pre-release forecast recorded. A currently displayed forecast cannot count as a historical prediction.</p>}
    {calculation?.delta != null && <p>Actual source: {calculation.actual_source_url ? <a href={calculation.actual_source_url} target="_blank" rel="noreferrer">{calculation.actual_source}</a> : calculation.actual_source ?? "Unavailable"} · Forecast source: {calculation.forecast_source ?? "Unavailable"}. {calculation.forecast_basis === "OBSERVED_PRE_RELEASE_VINTAGE" ? "Observed pre-release forecast." : "Currently displayed forecast, not verified original consensus."} Bare numeric units are not inferred.</p>}
    {event.context_channels && <div><h4>Same-window broker context</h4>{event.context_channels.channels.map((channel) => <p key={channel.role}>{channel.role} · {channel.symbol ?? "Not configured"}: {channel.state === "OBSERVED" ? `${channel.change_percent?.toFixed(3)}%` : "Window unavailable"}</p>)}<small>Nominal bond/yield proxies are not real yields. These observations have no causal or signal authority.</small></div>}
    {early?.state === "OBSERVED" && <p>M1 observed through {pht(early.through_utc)} PHT · {early.completed_bars} completed bars · {early.move_in_pre_ranges != null ? `${early.move_in_pre_ranges.toFixed(2)}× the preceding 12-M1 mean range` : "Pre-release range comparison unavailable"}. Early moves can reverse.</p>}
    {event.reaction.state === "OBSERVED" && <p>M5 successive directional closes: {event.reaction.directional_closes ?? "Unavailable"}/{event.reaction.completed_bars} · Net move: {event.reaction.move_in_pre_ranges != null ? `${event.reaction.move_in_pre_ranges.toFixed(2)}× the preceding 12-M5 mean range` : "range unavailable"}. Conditional channel: {confirmation.scenario_alignment.toLowerCase()}.</p>}
    {confirmation.next_check_at_utc && <p>Next possible completed-bar check: {pht(confirmation.next_check_at_utc)} PHT. This is a bar-close time, not a release-feed delivery guarantee.</p>}
    <ul className="news-confirmation-checks">{confirmation.checks.map((check) => <li key={check.key}>
      <div><strong>{check.label}</strong><span className={`news-check-${check.state.toLowerCase()}`}>{check.state}</span></div>
      <p>{check.detail}</p><small>{check.source_url ? <a href={check.source_url} target="_blank" rel="noreferrer">{check.source}</a> : check.source}</small>
    </li>)}</ul>
    <small>M1 and M5 are the same broker's price evidence, not independent confirmations. Persistence is a descriptive heuristic, not validated predictive skill. USD and real-yield response remain unconfirmed.</small>
  </section>;
}
