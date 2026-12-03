import { pht } from "../services/format";
import type { AuctionContext } from "../types/news";

export function AuctionContextPanel({ data, requestFailed = false }: { data?: AuctionContext | null; requestFailed?: boolean }) {
  const announcements = data?.auctions.filter(row => row.state === "ANNOUNCED") ?? [];
  const results = data?.auctions.filter(row => row.state === "RESULT_AVAILABLE") ?? [];
  const rows = [...announcements.slice(0, 8), ...results.slice(0, 4)];
  return <details className="news-auction-context" aria-label="Treasury auction context">
    <summary><strong>Treasury auctions</strong><span>{requestFailed || data?.state === "DELAYED" ? "Last snapshot" : data?.state === "READY" ? `${announcements.length} announced · ${results.length} results` : "Unavailable"}</span></summary>
    <p>Date-only schedule and descriptive results, checked every 15 minutes while monitoring. No auction-tail or gold-direction inference. These do not confirm a signal or change risk gates.</p>
    <p><a href="https://fiscaldata.treasury.gov/datasets/treasury-securities-auctions-data/" target="_blank" rel="noreferrer">US Treasury source ↗</a> · {data?.retrieved_at_utc ? `Checked ${pht(data.retrieved_at_utc)} PHT` : "Awaiting source"}. New dataset begins October 2026; not full auction history.</p>
    {!rows.length ? <p>No auction evidence in this cached window. This is not a no-event guarantee.</p> : <div className="news-auction-list">{rows.map(row => <article key={row.auction_id}>
      <header><strong>{row.description}</strong><span>{row.auction_date}</span></header>
      {row.state === "RESULT_AVAILABLE" ? <p>Published result · Bid/cover {row.bid_to_cover_ratio !== null && Number.isFinite(row.bid_to_cover_ratio) ? row.bid_to_cover_ratio.toFixed(2) : "not supplied"} · High yield {row.high_yield_percent !== null && Number.isFinite(row.high_yield_percent) ? `${row.high_yield_percent.toFixed(3)}%` : "not supplied for this security"}</p> : <p>Results not verified · announced schedule only</p>}
      <details><summary>Source evidence</summary><small>CUSIP {row.cusip} · issue {row.issue_date}{row.reopening ? " · reopening" : " · new issue"}. Identity uses CUSIP + issue date. First observed {pht(row.first_observed_at_utc)} PHT · {row.versions_observed} version(s). Provider record date {row.source_record_date} is not treated as publication time.</small></details>
    </article>)}</div>}
    {data?.state !== "READY" && <small>Last-known records, if present, are not current confirmations. Optional-source recovery runs independently of broker quotes.</small>}
  </details>;
}
