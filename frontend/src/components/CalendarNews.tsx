import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { api } from "../services/api";
import { pht } from "../services/format";
import type { CalendarEvent, Events } from "../types/api";
import type { NewsEventIntelligence, NewsIntelligence } from "../types/news";
import { NewsConfirmationDetails, NewsConfirmationSummary } from "./NewsConfirmation";
import { OfficialDocumentsPanel } from "./OfficialDocumentsPanel";
import { AuctionContextPanel } from "./AuctionContextPanel";
import { documentAlertTransition } from "../services/documentNotifications";
import "../styles/news-intelligence.css";

const eventKey = (item: CalendarEvent) => `${item.title}|${item.event_time_utc}`;
const phaseLabels: Record<NewsEventIntelligence["phase"], string> = {
  UPCOMING: "Before release", RELEASE_WINDOW: "Release approaching", AWAITING_ACTUAL: "Awaiting actual",
  REPORTED: "Public value reported", OFFICIAL_REFERENCE: "Official published reference", UNVERIFIED: "Calendar unverified",
};
function eventTime(value: string) {
  return new Intl.DateTimeFormat("en-PH", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Manila" }).format(new Date(value));
}
function eventClock(value: string) {
  return new Intl.DateTimeFormat("en-PH", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Manila" }).format(new Date(value));
}
const officialNames: Record<string, string> = {
  PHILADELPHIA_FED_MBOS: "Philadelphia Fed manufacturing", DOL_WEEKLY_CLAIMS: "US Labor Department claims",
  CENSUS_RESIDENTIAL_CONSTRUCTION: "Census residential construction", BEA_NIPA_GDP: "BEA GDP",
  CENSUS_ADVANCE_RETAIL: "Census advance retail", CENSUS_ADVANCE_DURABLES: "Census advance durable goods",
  BLS_REVIEWED_MONTHLY_SERIES: "BLS reviewed monthly series",
};
function referenceValue(value: number | null, units: string) {
  if (value === null || !Number.isFinite(value)) return "Awaiting period";
  return value.toLocaleString("en-US", { maximumFractionDigits: 6 })
    + (["PERCENT_MOM_SA", "PERCENT_SA", "PERCENT_ANNUALIZED_QOQ"].includes(units) ? "%" : units === "THOUSANDS_OF_UNITS_SAAR" ? "K" : "");
}

export function NewsAnalysisPreview({ data, selected, error, outdated }: { data: NewsIntelligence | null; selected: NewsEventIntelligence | undefined; error: string | null; outdated: boolean }) {
  const unverified = error || outdated || data?.data_status !== "LIVE" || selected?.phase === "UNVERIFIED";
  return <section className="news-inline-preview" aria-label="Inline news analysis">
    {!data && !error ? <p role="status">Loading news analysis…</p> : unverified ? <div className="news-inline-unavailable"><strong>Analysis unverified</strong><p>{error ?? "The calendar is stale or unavailable. Open the full analysis for source details."}</p></div>
      : !selected ? <p>No event analysis in the current coverage window. This is not a no-news guarantee.</p>
      : <><header><h3>{selected.title}</h3><span>{phaseLabels[selected.phase]} · Volatility: {selected.volatility_watch.toLowerCase()}</span></header>
        {selected.confirmation && selected.confirmation.stage !== "BEFORE_RELEASE" ? <NewsConfirmationSummary event={selected} /> : selected.scenarios.length ? <ul className="news-inline-scenarios">{selected.scenarios.map((scenario) => <li key={scenario.condition}><span>{scenario.condition}</span><strong className={`news-bias-${scenario.gold_bias.toLowerCase()}`}>{scenario.gold_bias === "MIXED" ? "Gold mixed / two-way" : `Gold ${scenario.gold_bias.toLowerCase()} if confirmed`}</strong></li>)}</ul> : <p>No reviewed scenario rule; direction remains unknown.</p>}
        <small className="news-inline-boundary">Direction unconfirmed{selected.overlapping_events.length > 0 ? ` · Overlap: ${selected.overlapping_events.join(", ")}` : " · Conditional research, not a signal"}</small>
      </>}
  </section>;
}

export function NewsIntelligenceContent({ data, selected, unverified = false }: { data: NewsIntelligence; selected: NewsEventIntelligence | undefined; unverified?: boolean }) {
  if (!selected) return <div className="news-empty"><h3>No events in this coverage window</h3><p>The calendar covers recent six hours and next 24 hours. This is not a no-news guarantee.</p><p>Calendar status: {data.data_status}</p></div>;
  if (unverified || data.data_status !== "LIVE" || selected.phase === "UNVERIFIED") return <article className="news-detail" aria-label="Selected event analysis"><h3>Analysis unverified</h3><p>Fresh calendar and matching broker evidence are required. Directional calculations and scenarios are withheld until the source recovers.</p><p>Calendar {data.data_status} · <a href={data.source_url} target="_blank" rel="noreferrer">Source details</a> · Retrieved {pht(data.source_timestamp_utc)} PHT.</p></article>;
  const reaction = selected.reaction;
  return <article className="news-detail" aria-label="Selected event analysis">
    <header><span className="eyebrow">{selected.family} · {phaseLabels[selected.phase]}</span><h3>{selected.title}</h3><p>{eventTime(selected.event_time_utc)} PHT · Calendar impact: {selected.impact}</p></header>
    <div className="news-status-grid">
      <div><span>Gold direction</span><strong>Unconfirmed</strong><small>Scenarios, not a signal</small></div>
      <div><span>Volatility watch</span><strong>{selected.volatility_watch === "ELEVATED" ? "Elevated event risk" : selected.volatility_watch === "POSSIBLE" ? "Movement possible" : "Unknown"}</strong><small>Qualitative, not a probability</small></div>
    </div>
    <NewsConfirmationDetails event={selected} />
    <section><h4>If / then scenarios</h4>{selected.scenarios.length ? <><div className="news-scenarios">{selected.scenarios.map((scenario) => <article key={scenario.condition}>
      <div><strong>{scenario.condition}</strong><span className={`news-bias news-bias-${scenario.gold_bias.toLowerCase()}`}>{scenario.gold_bias === "MIXED" ? "Mixed / two-way" : `${scenario.gold_bias} if confirmed`}</span></div><p>{scenario.mechanism}</p>
    </article>)}</div><p><small>{selected.scenarios[0].confirmation}</small></p></> : <p>No reviewed rule covers this event. Direction and impact remain unknown.</p>}</section>
    <section aria-label="Reported release values"><h4>Release facts <small>Public calendar · not independently verified</small></h4>
      <dl className="news-release-values"><div><dt>Forecast</dt><dd>{selected.forecast ?? "Unavailable"}</dd></div><div><dt>Previous</dt><dd>{selected.previous ?? "Unavailable"}</dd></div><div><dt>Actual</dt><dd>{selected.phase === "REPORTED" ? selected.actual ?? "Not reported" : "Not reported"}</dd></div></dl>
      <p>{selected.phase === "OFFICIAL_REFERENCE" ? "Calendar actual is not reported. The calculation above uses the separately attributed official current-file reference, not an original-release vintage." : selected.reported_surprise === "UNAVAILABLE" ? "No comparable actual / forecast yet. Previous is not a substitute for consensus." : `${selected.reported_surprise.toLowerCase()} the displayed forecast. This comparison alone does not determine gold direction.`}</p>
    </section>
    {selected.official_release && <section aria-label="Official published release reference"><h4>Official published reference</h4>
      <p><a href={selected.official_release.source_url} target="_blank" rel="noreferrer">{officialNames[selected.official_release.source] ?? selected.official_release.source.replaceAll("_", " ")}</a> · {selected.official_release.period.slice(0, 7)} · {selected.official_release.state.replaceAll("_", " ")}</p>
      <dl className="news-release-values"><div><dt>Current-file value</dt><dd>{referenceValue(selected.official_release.actual, selected.official_release.units)}</dd></div><div><dt>Previous reference</dt><dd>{selected.official_release.previous_period_value === null ? "Unavailable" : referenceValue(selected.official_release.previous_period_value, selected.official_release.units)}</dd></div><div><dt>Official consensus</dt><dd>Not supplied</dd></div></dl>
      <small>Units: {selected.official_release.units.replaceAll("_", " ").toLowerCase()}. Current files may contain revisions, not the original release.</small>
      <p>Seasonally adjusted diffusion index; current downloadable history may be revised. Not the original release vintage. Public-calendar consensus above is a separate source.</p>
      {selected.official_release.known_at_utc && <p>First observed value {eventTime(selected.official_release.known_at_utc)} PHT · Cache downloaded {selected.official_release.retrieved_at_utc ? `${eventTime(selected.official_release.retrieved_at_utc)} PHT` : "time unavailable"}.</p>}
      {selected.official_release.distinct_values_observed > 1 && <p>{selected.official_release.distinct_values_observed} distinct values observed for this period. Earlier observed values: {selected.official_release.earlier_observed_values.map((item) => `${item.value} (${eventTime(item.first_observed_at_utc)} PHT)`).join("; ")}. These are local observations, not a complete official revision sequence.</p>}
      <small>Source-specific cached refresh while monitoring; bulk references are checked every six hours. No instant-release guarantee, directional vote or risk-gate override.</small>
    </section>}
    {selected.overlapping_events.length > 0 && <aside className="news-caution"><strong>Overlapping releases (±15 minutes)</strong><p>{selected.overlapping_events.join(" · ")}</p><small>Do not count correlated releases as independent confirmations or attribute the move to one headline.</small></aside>}
    <section className="news-observation"><h4>Observed gold reaction <small>Not a forecast or causal proof</small></h4>
      {reaction.state === "OBSERVED" ? <><strong>{reaction.direction} {reaction.change_percent?.toFixed(3)}% <small>across {reaction.completed_bars} completed M5 bars</small></strong>
        <p>Baseline {reaction.baseline_price?.toFixed(2)} at {pht(reaction.baseline_time_utc)} PHT → {pht(reaction.through_utc)} PHT. {reaction.source} · {reaction.data_status}.</p>
        <p>{reaction.max_bar_range_ratio === null ? "Range comparison unavailable: 12 contiguous pre-release M5 bars are required." : `Largest post-release M5 range: ${reaction.max_bar_range_ratio.toFixed(2)}× the preceding 12-bar mean. ${reaction.volatility === "ELEVATED" ? "Elevated range (≥2×)." : "Below the 2× elevated-range threshold."}`}</p></>
        : <p>Reaction unavailable. Requires the selected XAUUSD broker symbol, a pre-release baseline and contiguous completed M5 bars after the event. Forming bars are excluded.</p>}
    </section>
    <details className="news-evidence"><summary>Evidence gaps & sources</summary><ul>{selected.missing_evidence.map((gap) => <li key={gap}>{gap}</li>)}</ul>
      <p>Calendar: <a href={selected.source_url} target="_blank" rel="noreferrer">{selected.source}</a> · Retrieved {data.source_timestamp_utc ? `${eventTime(data.source_timestamp_utc)} PHT` : "time unavailable"}.</p>
      <h4>Issuer links & background methodology — not feed confirmations</h4><ul>{selected.references.map((reference) => <li key={reference.url}><a href={reference.url} target="_blank" rel="noreferrer">{reference.title}</a> <small>{reference.role === "ISSUER_RELEASE_LINK" ? "Manual verification link" : "Methodology reference"} · Checked {reference.verified_on}</small></li>)}</ul>
      <code>{selected.reason_codes.join(" · ")}</code>
    </details>
  </article>;
}

export function CalendarNews({ calendar, error, active, symbol, brokerServer }: {
  calendar: Events | null; error?: string; active: boolean; symbol: string | null; brokerServer: string | null;
}) {
  const [open, setOpen] = useState(false);
  const scope = JSON.stringify([symbol, brokerServer]);
  const [snapshot, setSnapshot] = useState<{ scope: string; data: NewsIntelligence } | null>(null);
  const data = snapshot?.scope === scope ? snapshot.data : null;
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedKey, setSelectedKey] = useState<string | null>(null);
  const [refreshId, setRefreshId] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null);
  const documentSeen = useRef<string[] | null>(null);
  const [documentNotice, setDocumentNotice] = useState<string | null>(null);
  const [documentAlerts, setDocumentAlerts] = useState(false);
  const documentAlertsRef = useRef(false);
  const [documentAlertStatus, setDocumentAlertStatus] = useState("");
  useEffect(() => {
    try {
      const stored = JSON.parse(localStorage.getItem("pyon-fed-notice-seen-v1") ?? "null");
      documentSeen.current = Array.isArray(stored) ? stored.filter(item => typeof item === "string").slice(-100) : null;
      const enabled = localStorage.getItem("pyon-fed-notice-alerts-v1") === "on";
      documentAlertsRef.current = enabled;
      setDocumentAlerts(enabled);
    } catch { /* Storage may be disabled; the in-memory cursor still deduplicates. */ }
  }, []);
  async function toggleDocumentAlerts() {
    const permission = typeof Notification === "undefined" ? "unsupported" : Notification.permission === "default" ? await Notification.requestPermission().catch(() => "denied") : Notification.permission;
    const enabled = !documentAlertsRef.current && permission === "granted";
    documentAlertsRef.current = enabled; setDocumentAlerts(enabled);
    setDocumentAlertStatus(permission !== "granted" ? "Desktop alerts are unavailable or blocked by your browser." : "");
    try { localStorage.setItem("pyon-fed-notice-alerts-v1", enabled ? "on" : "off"); } catch { /* Optional preference. */ }
  }
  useEffect(() => {
    if (open && active) dialog.current?.showModal();
  }, [open, active]);
  useEffect(() => {
    if (!active) { setOpen(false); return; }
    let cancelled = false;
    let flight: AbortController | null = null;
    setLoadError(null);
    async function load() {
      if (flight) return;
      const controller = new AbortController(); flight = controller;
      try {
        const next = await api.newsIntelligence(controller.signal);
        if (next.symbol !== symbol) throw new Error("NEWS_SOURCE_CHANGED_REFRESH_REQUIRED");
        if (next.broker_server !== undefined && next.broker_server !== brokerServer) throw new Error("NEWS_BROKER_CHANGED_REFRESH_REQUIRED");
        if (!cancelled && !controller.signal.aborted) {
          const transition = documentAlertTransition(next.official_documents ?? [], documentSeen.current, Date.now());
          documentSeen.current = transition.seen;
          try { localStorage.setItem("pyon-fed-notice-seen-v1", JSON.stringify(transition.seen)); } catch { /* In-memory cursor remains. */ }
          if (transition.alerts.length) setDocumentNotice(transition.alerts[0].title);
          if (documentAlertsRef.current && typeof Notification !== "undefined" && Notification.permission === "granted") {
            for (const item of transition.alerts) try { new Notification("PyonTrading · Fed document update", { body: `${item.kind === "REVISED_DOCUMENT" ? "Revised" : "New"}: ${item.title}. Source research, not a trading signal.`, tag: `fed-document:${item.event_id}` }); } catch { /* Browser permission can change between polls. */ }
          }
          setSnapshot({ scope, data: next }); setLoadError(null);
          setSelectedKey((current) => {
            if (current && next.events.some((item) => eventKey(item) === current)) return current;
            const initial = next.events.find((item) => Date.parse(item.event_time_utc) >= Date.now()) ?? next.events.at(-1);
            return initial ? eventKey(initial) : null;
          });
        }
      } catch (cause) {
        if (!cancelled && !controller.signal.aborted) setLoadError(cause instanceof Error ? cause.message : "NEWS_INTELLIGENCE_UNAVAILABLE");
      } finally { if (flight === controller) flight = null; }
    }
    void load();
    const interval = window.setInterval(() => void load(), 5_000);
    return () => { cancelled = true; clearInterval(interval); flight?.abort(); };
  }, [active, symbol, brokerServer, scope, refreshId]);
  const selected = data?.events.find((item) => eventKey(item) === selectedKey)
    ?? data?.events.find((item) => Date.parse(item.event_time_utc) >= Date.now()) ?? data?.events.at(-1);
  const calendarRows = data?.events.length ? data.events : calendar?.events ?? [];
  const outdated = !!data && (!data.source_timestamp_utc || !Number.isFinite(Date.parse(data.source_timestamp_utc)) || Date.now() - Date.parse(data.source_timestamp_utc) > 900_000);
  return <article className="panel lower-card today-events-card calendar-inline" hidden={!active}>
    <div className="news-calendar-heading"><div className="news-calendar-title"><h2>USD calendar & news</h2><small className="news-feed-asof" title={calendar?.source ?? "Calendar source pending"}>Public calendar · {pht(data?.source_timestamp_utc ?? calendar?.source_timestamp_utc ?? null)} PHT</small></div><div className="news-calendar-actions"><span className="news-calendar-status">{error || loadError || outdated ? "UNVERIFIED" : calendar?.data_status ?? "CHECKING"}</span><button type="button" className="news-open" onClick={() => setOpen(true)}>News intelligence ↗</button></div></div>
    <div className="calendar-analysis-grid">
      {calendarRows.length ? <ul className="calendar-event-list" aria-label="Recent and upcoming USD events">{calendarRows.map((event) => <li key={eventKey(event)}><button type="button" className="calendar-event" aria-pressed={selected ? eventKey(selected) === eventKey(event) : false} onClick={() => setSelectedKey(eventKey(event))}><span className={`impact impact-${event.impact.toLowerCase()}`}>{event.impact}</span><span className="calendar-event-text"><strong>{event.title}</strong><time dateTime={event.event_time_utc} title={`${eventTime(event.event_time_utc)} PHT`}>{eventClock(event.event_time_utc)} <small>PHT</small></time></span></button></li>)}</ul> : <p className="calendar-empty">{error ? `Calendar refresh issue: ${error}` : calendar?.data_status === "LIVE" ? "No events in the current coverage window. This is not a no-news guarantee." : "USD calendar is unavailable; news risk is unverified."}</p>}
      <NewsAnalysisPreview data={data} selected={selected} error={loadError ?? error ?? null} outdated={outdated} />
    </div>
    {open && active && createPortal(<dialog ref={dialog} className="news-dialog" aria-labelledby="news-intelligence-title" onClose={() => setOpen(false)}>
      <header className="news-dialog-heading"><div><span className="eyebrow">XAUUSD · EVENT RESEARCH</span><h2 id="news-intelligence-title">News intelligence</h2><p>What could move gold — and what is actually known.</p></div><button type="button" onClick={() => dialog.current?.close()} aria-label="Close news intelligence">Close ✕</button></header>
      <div className="news-toolbar"><span role="status">{loadError ? "Refresh failed · last snapshot only" : !data ? "Loading source evidence…" : outdated ? "Calendar snapshot outdated" : `Calendar ${data.data_status} · calculated ${pht(data.observed_at_utc)} PHT`}</span><button type="button" onClick={() => setRefreshId((value) => value + 1)}>Refresh evidence</button></div>
      {loadError && <p className="news-caution" role="alert">{loadError}. Retrying automatically while the market desk is active.</p>}
      {data && <div className="news-context-sources"><OfficialDocumentsPanel sources={data.official_documents ?? []} requestFailed={!!loadError}
        alertsEnabled={documentAlerts} onToggleAlerts={() => void toggleDocumentAlerts()} alertStatus={documentNotice ? `Document update: ${documentNotice}` : documentAlertStatus} />
        <AuctionContextPanel data={data.auction_context} requestFailed={!!loadError} /></div>}
      {data && <>{data.events.length > 0 && <label className="news-event-picker">Event to analyze<select value={selected ? eventKey(selected) : ""} onChange={(event) => setSelectedKey(event.target.value)}>{data.events.map((item) => <option value={eventKey(item)} key={eventKey(item)}>{item.title} · {eventTime(item.event_time_utc)} PHT</option>)}</select></label>}
        <div className={`news-workspace${data.events.length ? "" : " news-workspace--empty"}`}>{data.events.length > 0 && <nav className="news-events" aria-label="News events">{data.events.map((item) => <button type="button" key={eventKey(item)} aria-current={selected === item ? "true" : undefined} onClick={() => setSelectedKey(eventKey(item))}><span>{item.title}</span><small>{eventTime(item.event_time_utc)} PHT</small><small>{phaseLabels[item.phase]} · {item.impact}</small></button>)}</nav>}<NewsIntelligenceContent data={data} selected={selected} unverified={!!loadError || !!error || outdated} /></div>
        <footer className="news-disclaimer"><details><summary>Coverage & limitations</summary><p>{data.summary}</p><ul>{data.limitations.map((line) => <li key={line}>{line}</li>)}</ul></details><small>{data.rule_version} · Read-only; no signal votes or orders · Screen refresh 5s; source cache may be older.</small></footer></>}
    </dialog>, document.body)}
  </article>;
}
