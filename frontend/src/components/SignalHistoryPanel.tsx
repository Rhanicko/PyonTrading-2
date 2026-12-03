import { memo, useEffect, useRef, useState } from "react";
import type { SignalHistory, SignalHistoryEntry, SignalLevelOutcome } from "../types/api";
import { api } from "../services/api";
import { firstThresholdWindow } from "../services/signalLifetime";
import { LifetimeFollowup } from "./LifetimeFollowup";
import "../styles/signal-outcomes.css";

interface Props {
  history: SignalHistory | null;
  error: string | null;
  nowMs: number;
  desktopPermission: NotificationPermission | "unsupported";
  onEnableDesktopAlerts: () => void;
  hidden: boolean;
  activeBroker?: string | null;
  activeSymbol?: string | null;
}

const priceFormat = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
const dateFormat = new Intl.DateTimeFormat("en-PH", { dateStyle: "medium", timeZone: "Asia/Manila" });
const timeFormat = new Intl.DateTimeFormat("en-PH", { timeStyle: "short", timeZone: "Asia/Manila" });
const formatLevel = (value: number) => priceFormat.format(value);
const formatDate = (value: string) => `${dateFormat.format(new Date(value))}, ${timeFormat.format(new Date(value))} PHT`;
const formatDuration = (seconds: number) => `${Math.floor(seconds / 60)}m ${seconds % 60}s`;

const outcomeLabels: Record<SignalLevelOutcome["state"], string> = {
  TP1_TOUCHED: "TP1 reached", TP2_TOUCHED: "TP2 reached", SL_TOUCHED: "SL first observed",
  TP1_THEN_SL: "TP1 then SL", AMBIGUOUS: "Order uncertain", HORIZON_ENDED: "No target / stop observed",
  DATA_GAP: "Incomplete price history", AWAITING_DATA: "Awaiting completed bars", TRACKING: "Tracking price levels",
  UNAVAILABLE: "Outcome unavailable",
};

function LevelOutcome({ outcome }: { outcome: SignalLevelOutcome | null | undefined }) {
  if (!outcome) return <div className="signal-level-outcome"><strong>Awaiting outcome evidence</strong><small>Review expiry alone is not a loss.</small></div>;
  return <div className={`signal-level-outcome outcome-${outcome.state.toLowerCase()}`}>
    <span>{outcome.timeframe} completed broker candles</span>
    <small>One-hour observation · {outcome.observed_bars}/{outcome.expected_bars} completed bars · Not a fill or P&amp;L.</small>
    <div className="signal-price-evidence">
      <dl className="outcome-observations">{([
        ["Entry range", outcome.entry_touched_at_utc], ["TP1 threshold", outcome.tp1_touched_at_utc],
        ["TP2 threshold", outcome.tp2_touched_at_utc], ["SL threshold", outcome.stop_touched_at_utc],
      ] as const).map(([name, at]) => <div key={name}><dt>{name}</dt><dd>{at ? `Observed by ${formatDate(at)}` : "Not observed in available bars"}</dd></div>)}</dl>
      {outcome.favorable_excursion_r !== null && <p>Price excursions: {outcome.favorable_excursion_r.toFixed(2)}R favorable / {outcome.adverse_excursion_r?.toFixed(2)}R adverse. R is the frozen entry-to-stop distance, not return.</p>}
      <p>Tracking ends {outcome.tracking_end_utc ? formatDate(outcome.tracking_end_utc) : "when evidence is available"}. {outcome.excluded_prefix_seconds > 0 ? `Partial publication candle: first ${outcome.excluded_prefix_seconds} seconds excluded. ` : ""}Times are bar-close bounds, not exact tick times. Entry range is not an executed entry. Bid/ask, costs and within-bar order are unverified; later targets do not reverse a stop-first result.</p>
    </div>
  </div>;
}

const AutomaticSignal = memo(function AutomaticSignal({ entry, expired }: { entry: SignalHistoryEntry; expired: boolean }) {
  const levels = entry.reference_levels;
  const lifetime = firstThresholdWindow(entry.provided_at_utc, entry.level_outcome);
  const proof = entry.signal_proof;
  const passed = proof?.checks.filter((check) => check.passed).length ?? 0;
  return <li className="signal-record">
    <div className="signal-record-main">
      <div className="signal-record-head">
        <div><strong className={`history-decision ${entry.decision.toLowerCase()}`}>{entry.decision === "WATCH_SHORT" ? "Short watch" : entry.decision === "WATCH_LONG" ? "Long watch" : "No direction"}</strong>
          <time dateTime={entry.provided_at_utc}>{dateFormat.format(new Date(entry.provided_at_utc))}<span>{timeFormat.format(new Date(entry.provided_at_utc))} PHT · {entry.symbol ?? "Symbol unknown"}</span></time></div>
      </div>
      {levels ? <dl className="signal-record-levels" aria-label="Frozen signal prices">
        <div><dt>Entry</dt><dd>{formatLevel(levels.entry)}</dd></div>
        <div><dt>SL</dt><dd>{formatLevel(levels.stop_loss)}</dd></div>
        <div><dt>TP1</dt><dd>{formatLevel(levels.take_profit_1)}</dd></div>
        <div><dt>TP2</dt><dd>{formatLevel(levels.take_profit_2)}</dd></div>
      </dl> : <p className="signal-levels-missing">Levels unavailable</p>}
      <div className="signal-record-result">
        <strong className={`signal-outcome-tag outcome-${entry.level_outcome?.state.toLowerCase() ?? "unavailable"}`}>{entry.level_outcome ? outcomeLabels[entry.level_outcome.state] : "Awaiting outcome evidence"}</strong>
        <span className={`signal-review-label ${expired ? "expired" : "current"}`}>{!entry.expires_at_utc ? "Review time unavailable" : expired ? "Review expired" : "Review current"}</span>
        {lifetime && <span className="signal-lifetime-observation">{`First recorded ${lifetime.barrier}: ${formatDuration(Math.floor(lifetime.earliestSeconds))}–${formatDuration(Math.ceil(lifetime.latestSeconds))} after publication`}</span>}
      </div>
    </div>
    <details className="signal-record-details"><summary>Details</summary><div className="signal-record-expanded">
      <section><h3>Price observations</h3><LevelOutcome outcome={entry.level_outcome} /></section>
      <LifetimeFollowup key={`${entry.signal_id}:${entry.broker_server}:${entry.symbol}`} entry={entry} />
      <section className="signal-record-audit"><h3>Decision-time evidence</h3><p>{entry.summary}</p>
        <dl className="outcome-observations"><div><dt>Source</dt><dd>{entry.source}</dd></div><div><dt>Broker</dt><dd>{entry.broker_server ?? "Unavailable"} · {entry.data_status} when recorded</dd></div>
          <div><dt>Published</dt><dd>{formatDate(entry.provided_at_utc)}</dd></div><div><dt>Quote</dt><dd>{levels ? formatDate(levels.quote_observed_at_utc) : "Unavailable"}</dd></div>
          <div><dt>Review ended</dt><dd>{entry.expires_at_utc ? formatDate(entry.expires_at_utc) : "Unavailable"}</dd></div></dl>
        {proof ? <div className="signal-proof-details"><strong>{passed}/{proof.checks.length} source checks</strong><ul>{proof.checks.map((check) => <li key={check.code}>{check.passed ? "✓" : "×"} {check.detail}</li>)}</ul><small>Rules: {proof.rule_versions.join(", ") || "Unavailable"}</small></div> : <p>Frozen source checks unavailable.</p>}
      </section>
      <div className={`signal-followup ${entry.forward_outcome?.directional_state.toLowerCase() ?? "pending"}`}>
      <strong>12-bar follow-up: {entry.forward_outcome ? entry.forward_outcome.directional_state.toLowerCase() : "awaiting completed candles"}</strong>
      {entry.forward_outcome && <span>{entry.forward_outcome.directional_change >= 0 ? "+" : ""}{formatLevel(entry.forward_outcome.directional_change)} XAUUSD price units by {formatDate(entry.forward_outcome.outcome_close_utc)}</span>}
      <small>Completed M5 close comparison only. Not a fill or P&amp;L; separate from TP/SL observations.</small>
      </div>
    </div></details>
  </li>;
});

export function SignalHistoryPanel({ history, error, nowMs, desktopPermission, onEnableDesktopAlerts, hidden, activeBroker, activeSymbol }: Props) {
  const [filter, setFilter] = useState("all");
  const [older, setOlder] = useState<SignalHistory | null>(null);
  const [pageError, setPageError] = useState<string | null>(null);
  const [pageLoading, setPageLoading] = useState(false);
  const pageRequest = useRef<AbortController | null>(null);
  useEffect(() => { pageRequest.current?.abort(); setOlder(null); setPageError(null); setPageLoading(false); }, [history?.broker_server, history?.symbol, activeBroker, activeSymbol]);
  useEffect(() => () => pageRequest.current?.abort(), []);
  const mismatch = (activeBroker && history?.broker_server && activeBroker !== history.broker_server)
    || (activeSymbol && history?.symbol && activeSymbol !== history.symbol);
  const shown = mismatch ? null : older ?? history;
  const automatic = shown?.entries.filter((entry) => entry.signal_kind === "AUTOMATIC") ?? [];
  const manual = shown?.entries.filter((entry) => entry.signal_kind !== "AUTOMATIC") ?? [];
  const summary = shown?.outcome_summary;
  const outcomeCounts = summary?.outcome_counts ?? automatic.reduce<Record<string, number>>((counts, entry) => {
    const state = entry.level_outcome?.state ?? "UNAVAILABLE"; counts[state] = (counts[state] ?? 0) + 1; return counts;
  }, {});
  const uncertain = ["UNAVAILABLE", "AMBIGUOUS", "DATA_GAP", "AWAITING_DATA"].reduce((count, state) => count + (outcomeCounts[state] ?? 0), 0);
  const filtered = automatic.filter((entry) => {
    const state = entry.level_outcome?.state ?? "UNAVAILABLE";
    return filter === "all" || (filter === "targets" && ["TP1_TOUCHED", "TP2_TOUCHED", "TP1_THEN_SL"].includes(state))
      || (filter === "stops" && ["SL_TOUCHED", "TP1_THEN_SL"].includes(state))
      || (filter === "uncertain" && ["UNAVAILABLE", "AMBIGUOUS", "DATA_GAP", "AWAITING_DATA"].includes(state));
  });
  async function loadOlder() {
    pageRequest.current?.abort();
    const controller = new AbortController(); pageRequest.current = controller;
    setPageLoading(true); setPageError(null);
    try { const next = await api.signalHistory((summary?.offset ?? 0) + 50, controller.signal); if (!controller.signal.aborted) {
      if (next.broker_server !== history?.broker_server || next.symbol !== history?.symbol) throw new Error("HISTORY_SOURCE_CHANGED");
      setOlder(next);
    } }
    catch { if (!controller.signal.aborted) setPageError("Older history could not be loaded. Retry without losing this page."); }
    finally { if (!controller.signal.aborted) setPageLoading(false); }
  }
  const alertLabel = desktopPermission === "granted" ? "Desktop alerts on" : desktopPermission === "denied" ? "Desktop alerts blocked" : desktopPermission === "unsupported" ? "Desktop alerts unavailable" : "Enable desktop alerts";
  return <article className="panel lower-card signal-history-card" hidden={hidden} aria-label="Signal journal">
    <div className="signal-history-heading"><div><h2>Signal journal</h2><p>{shown?.symbol ?? activeSymbol ?? "Awaiting symbol"} · {shown?.broker_server ?? activeBroker ?? "Awaiting broker"}</p></div><button type="button" onClick={onEnableDesktopAlerts} disabled={desktopPermission !== "default"}>{alertLabel}</button></div>
    <p className="signal-history-boundary">Price observations only. Not a fill or P&amp;L. Review expiry is not a loss. Estimated setup lifetime: Not established.</p>
    {shown && <section className="signal-audit-summary" aria-label="Signal outcome analysis"><dl>
      <div><dt>Signals on this page</dt><dd>{automatic.length}</dd></div><div><dt>TP2 observed</dt><dd>{outcomeCounts.TP2_TOUCHED ?? 0}</dd></div>
      <div><dt>SL first observed</dt><dd>{outcomeCounts.SL_TOUCHED ?? 0}</dd></div><div><dt>Unclear / missing data</dt><dd>{uncertain}</dd></div>
    </dl></section>}
    <div className="signal-history-tools"><label>Outcome <select aria-label="Filter signal outcomes" value={filter} onChange={(event) => setFilter(event.target.value)}><option value="all">All outcomes</option><option value="targets">Target observed</option><option value="stops">Stop observed</option><option value="uncertain">Uncertain / missing data</option></select></label><span>{filtered.length} of {automatic.length} signals · {older ? "Older page" : "Updates every 5s"}</span></div>
    {error && <p className="module-error" role="alert">Signal history refresh issue: {error}. Showing the last saved view.</p>}
    {mismatch && <p role="status">Waiting for history from the selected broker.</p>}
    {filtered.length ? <ul className="signal-history-list">{filtered.map((entry) => <AutomaticSignal key={entry.signal_id} entry={entry} expired={Boolean(entry.expires_at_utc && Date.parse(entry.expires_at_utc) <= nowMs)} />)}</ul> : <div className="signal-history-empty">{mismatch ? "The selected source has changed." : !shown ? (error ? "History is unavailable. Waiting to reconnect." : "Loading signal history…") : automatic.length ? "No signals match this outcome filter." : "No automatic signals yet"}</div>}
    {pageError && <p className="module-error" role="alert">{pageError}</p>}
    <div className="signal-history-pages">{older && <button type="button" onClick={() => { pageRequest.current?.abort(); setOlder(null); setPageLoading(false); setPageError(null); }}>Back to latest</button>}{summary?.has_more && <button type="button" disabled={pageLoading} onClick={() => void loadOlder()}>{pageLoading ? "Loading older history…" : "Older history"}</button>}</div>
    <details className="signal-history-guide"><summary>How to read these results</summary><p>TP / SL labels come from a one-hour completed-candle observation, not executed trades. Review expiry only ends the source review. TP1 then SL counts in both target and stop filters; uncertain order or missing candles stays unresolved.</p>
      {summary && <p>One-hour closes: {summary.favorable_closes} favorable / {summary.adverse_closes} adverse · {summary.overlapping_clusters} overlapping evidence clusters on this page. These are not a TP win rate or independent trades.</p>}
      <p>Unvalidated performance · not a win probability. Overlapping signals share exposure; chronological, cost-adjusted validation is required.</p></details>
    {manual.length > 0 && <details className="manual-history"><summary>On-demand research reviews ({manual.length})</summary><ul>{manual.map((entry) => <li key={entry.signal_id}><strong>{entry.decision.replace("_", " ")}</strong><span>{formatDate(entry.provided_at_utc)} · {entry.data_status}</span><p>{entry.summary}</p></li>)}</ul></details>}
  </article>;
}
