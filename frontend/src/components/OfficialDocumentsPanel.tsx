import type { DocumentSource, DocumentTextEvidence } from "../types/news";

const names = { FED_MONETARY_RSS: "Monetary policy", FED_SPEECHES_RSS: "Fed speeches" };
const kinds = { POLICY_STATEMENT: "Statement", MINUTES: "Minutes", SPEECH: "Speech", POLICY_NOTICE: "Policy notice" };
const states = { READY: "Current cache", DELAYED: "Delayed", UNAVAILABLE: "Unavailable" };

function timestamp(value: string | null) {
  const stamp = value ? Date.parse(value) : NaN;
  return Number.isFinite(stamp) ? new Intl.DateTimeFormat("en-PH", {
    month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "Asia/Manila",
  }).format(stamp) + " PHT" : "Not retrieved";
}

function officialLink(value: string) {
  try {
    const url = new URL(value);
    return url.origin === "https://www.federalreserve.gov" && !url.username && !url.password
      && !url.search && !url.hash && /^\/newsevents\/(pressreleases|speech)\/[a-zA-Z0-9_-]+\.htm$/.test(url.pathname);
  } catch { return false; }
}

function DocumentText({ evidence }: { evidence: DocumentTextEvidence }) {
  const comparison = evidence.comparison;
  return <details className="news-document-text"><summary>Article text · {evidence.state === "AVAILABLE" ? `${evidence.paragraph_count} paragraphs` : evidence.state.toLowerCase()}</summary>
    <small>Text checked {timestamp(evidence.retrieved_at_utc)}</small>
    {evidence.excerpt ? <p>{evidence.excerpt}</p> : <p>Text unavailable or not collected for this notice. Source monitoring continues.</p>}
    {comparison ? <details><summary>Text comparison · {comparison.changes.length} change groups</summary>
      <p>{officialLink(comparison.before_url) ? <a href={`${comparison.before_url}#article`} target="_blank" rel="noopener noreferrer">Previous document ↗</a> : "Previous document"}
        {" · "}{officialLink(comparison.after_url) ? <a href={`${comparison.after_url}#article`} target="_blank" rel="noopener noreferrer">Current document ↗</a> : "Current document"}</p>
      {comparison.changes.map((change, index) => <div className="news-text-change" key={index}><p><strong>Before</strong> {change.before || "No passage"}</p><p><strong>After</strong> {change.after || "Passage removed"}</p></div>)}
      <small>{comparison.limitation}</small></details> : <small>No comparable prior text captured yet.</small>}
  </details>;
}

export function OfficialDocumentsPanel({ sources, requestFailed = false, alertsEnabled = false, onToggleAlerts, alertStatus }: {
  sources: DocumentSource[]; requestFailed?: boolean; alertsEnabled?: boolean; onToggleAlerts?: () => void; alertStatus?: string;
}) {
  const updates = [...new Map(sources.flatMap(source => source.attention ?? []).map(item => [item.event_id, item])).values()]
    .sort((a, b) => Date.parse(b.observed_at_utc) - Date.parse(a.observed_at_utc)).slice(0, 5);
  return <details className="news-official-documents">
    <summary><strong>Federal Reserve communications</strong><span>{requestFailed ? "Last snapshot" : `${sources.reduce((count, source) => count + source.documents.length, 0)} cached notices`}</span></summary>
    <p>Official documents, not a forecast or signal confirmation. RSS uses a 15-minute cache; selected article text uses a six-hour cache. Refreshes run on active monitoring cycles.</p>
    {onToggleAlerts && <div className="news-document-alert-control"><button type="button" onClick={onToggleAlerts}>{alertsEnabled ? "Document alerts on" : "Enable document alerts"}</button><small>Desktop alerts while Market desk is open. Not trade signals.</small>{alertStatus && <span role="status">{alertStatus}</span>}</div>}
    {updates.length > 0 && <details><summary>Recent document updates · {updates.length}</summary><ul>{updates.map(item => <li key={item.event_id}>
      <strong>{item.kind === "REVISED_DOCUMENT" ? "Revised" : "New document"}</strong>{" · "}{item.title}<small>Observed {timestamp(item.observed_at_utc)}</small></li>)}</ul></details>}
    {!sources.length ? <p role="status">Awaiting the first feed refresh.</p> : <div className="news-official-feeds">{sources.map((source) => <section key={source.source} aria-label={names[source.source]}>
      <header><h3>{names[source.source]}</h3><span className={requestFailed || source.state !== "READY" ? "news-conflict" : ""}>{requestFailed ? "Last snapshot" : states[source.state]}</span></header>
      <small>Checked {timestamp(source.retrieved_at_utc)}</small>
      {!source.documents.length ? <p>No cached documents. Monitoring continues without this optional source.</p> : <ul>{[...source.documents.filter(row => row.document_type === "POLICY_STATEMENT").slice(0, 1), ...source.documents.filter(row => row.document_id !== source.documents.find(item => item.document_type === "POLICY_STATEMENT")?.document_id)].slice(0, 3).map((row) => <li key={`${row.document_id}:${row.version_hash}`}>
        <span className="eyebrow">{kinds[row.document_type]}</span>
        {officialLink(row.url) ? <a href={row.url} target="_blank" rel="noopener noreferrer">{row.title} ↗</a> : <strong>{row.title}</strong>}
        <small>Published {timestamp(row.published_at_utc)}</small>
        <details><summary>Source evidence</summary><p>{row.summary || "No summary supplied by the feed."}</p><small>First observed {timestamp(row.first_observed_at_utc)}</small><small>Version {row.version_hash.slice(0, 12)}</small></details>
        {row.text_evidence && <DocumentText evidence={row.text_evidence} />}
      </li>)}</ul>}
    </section>)}</div>}
  </details>;
}
