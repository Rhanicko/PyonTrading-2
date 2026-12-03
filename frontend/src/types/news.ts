import type { CalendarEvent, DataStatus, Envelope } from "./api";

export interface NewsScenario {
  condition: string; gold_bias: "UP" | "DOWN" | "MIXED"; mechanism: string; confirmation: string;
}
export interface NewsReaction {
  state: "OBSERVED" | "UNAVAILABLE"; source: "MT5_COMPLETED_M1" | "MT5_COMPLETED_M5"; data_status: DataStatus;
  direction: "UP" | "DOWN" | "FLAT" | null; change_percent: number | null; baseline_price: number | null;
  baseline_time_utc: string | null; through_utc: string | null; completed_bars: number;
  max_bar_range_ratio: number | null; volatility: "ELEVATED" | "NOT_ELEVATED" | "UNAVAILABLE"; reason_codes: string[];
  mean_pre_range?: number | null; move_in_pre_ranges?: number | null; directional_closes?: number;
}
export interface NewsConfirmation {
  stage: "UNVERIFIED" | "BEFORE_RELEASE" | "WAITING" | "EARLY_REACTION" | "M5_OBSERVED" | "PERSISTENT_REACTION" | "MIXED_EVIDENCE";
  evidence_level: "LIMITED" | "PARTIAL" | "CORROBORATED"; price_direction: "UP" | "DOWN" | "FLAT" | null;
  source_agreement: "MATCH" | "CONFLICT" | "UNAVAILABLE"; scenario_alignment: "CONSISTENT" | "CONTRADICTS" | "UNAVAILABLE";
  next_check_at_utc: string | null; summary: string; reason_codes: string[];
  checks: { key: string; label: string; state: "PASS" | "WAIT" | "CAUTION" | "UNAVAILABLE" | "FAIL"; detail: string; source: string; source_url: string | null }[];
}
export interface NewsEventIntelligence extends CalendarEvent {
  pre_release_consensus?: { forecast: string; known_at_utc: string; source: string; distinct_vintages?: number } | null;
  context_channels?: { state: string; through_utc: string | null; real_yield_confirmed: false;
    channels: Array<{ role: string; symbol: string | null; state: string; change_percent: number | null }> } | null;
  official_release?: {
    source: string; source_url: string; methodology_url: string; state: string; period: string;
    actual: number | null; consensus: null; previous_period_value: number | null; units: string;
    known_at_utc: string | null; retrieved_at_utc: string | null; release_time_utc: string | null;
    distinct_values_observed: number; earlier_observed_values: Array<{ value: number; first_observed_at_utc: string }>;
    reason_codes: string[];
  } | null;
  family: "HOUSING" | "GROWTH" | "LABOR" | "INFLATION" | "FED" | "OIL" | "UNCLASSIFIED";
  phase: "UPCOMING" | "RELEASE_WINDOW" | "AWAITING_ACTUAL" | "REPORTED" | "OFFICIAL_REFERENCE" | "UNVERIFIED";
  direction: "UNCONFIRMED"; reported_surprise: "ABOVE" | "BELOW" | "INLINE" | "UNAVAILABLE";
  volatility_watch: "ELEVATED" | "POSSIBLE" | "UNKNOWN"; scenarios: NewsScenario[]; reaction: NewsReaction;
  early_reaction?: NewsReaction; confirmation?: NewsConfirmation | null;
  surprise_calculation?: { actual: number | null; forecast: number | null; delta: number | null; units: "COUNT" | "PERCENTAGE_POINTS" | "SOURCE_UNITS" | null;
    actual_source?: string | null; actual_source_url?: string | null; forecast_source?: string | null; forecast_basis?: string };
  overlapping_events: string[]; missing_evidence: string[]; reason_codes: string[];
  references: { title: string; url: string; role: "METHODOLOGY_REFERENCE" | "ISSUER_RELEASE_LINK"; verified_on: string }[];
}
export interface NewsIntelligence extends Envelope {
  calendar_source: string; source_url: string; symbol: string | null; broker_server?: string | null; rule_version: "news-scenarios-v1" | "news-scenarios-v2";
  signal_authority: false; summary: string; events: NewsEventIntelligence[]; limitations: string[];
  official_documents?: DocumentSource[];
  auction_context?: AuctionContext | null;
}

export interface AuctionContext {
  source: "US_TREASURY_AUCTIONS_V2"; state: "READY" | "DELAYED" | "UNAVAILABLE"; signal_authority: false;
  source_url: string; retrieved_at_utc: string | null; reason_codes: string[];
  auctions: Array<{ auction_id: string; version_hash: string; state: "ANNOUNCED" | "RESULT_AVAILABLE"; cusip: string;
    description: string; term: string; auction_date: string; auction_close_time_text: string; issue_date: string;
    source_record_date: string; reopening: boolean; high_yield_percent: number | null; bid_to_cover_ratio: number | null;
    first_observed_at_utc: string; versions_observed: number }>;
}

export interface OfficialDocument {
  source: "FED_MONETARY_RSS" | "FED_SPEECHES_RSS"; source_url: string;
  data_class: "OFFICIAL_DOCUMENT"; signal_authority: false;
  document_id: string; version_hash: string; url: string; title: string; summary: string;
  document_type: "POLICY_STATEMENT" | "MINUTES" | "SPEECH" | "POLICY_NOTICE";
  published_at_utc: string; first_observed_at_utc: string; retrieved_at_utc: string;
  text_evidence?: DocumentTextEvidence | null;
}

export interface DocumentTextEvidence {
  data_class: "OFFICIAL_DOCUMENT_TEXT"; signal_authority: false;
  state: "AVAILABLE" | "DELAYED" | "UNAVAILABLE"; body_hash: string | null;
  first_observed_at_utc: string | null; retrieved_at_utc: string | null; next_attempt_at_utc: string | null;
  paragraph_count: number; excerpt: string; reason_codes: string[];
  comparison: { state: "TEXT_CHANGES_OBSERVED" | "NO_TEXT_CHANGE"; method: "paragraph-diff-v1"; signal_authority: false;
    before_url: string; after_url: string; before_hash: string; after_hash: string; compared_at_utc: string;
    changes: { before: string; after: string }[]; limitation: string } | null;
}

export interface DocumentAttention {
  event_id: string; document_id: string; version_hash: string; source: "FED_MONETARY_RSS" | "FED_SPEECHES_RSS";
  kind: "NEW_DOCUMENT" | "REVISED_DOCUMENT"; signal_authority: false; title: string; url: string;
  observed_at_utc: string; published_at_utc: string;
}

export interface DocumentSource {
  source: "FED_MONETARY_RSS" | "FED_SPEECHES_RSS"; source_url: string;
  data_class: "OFFICIAL_DOCUMENT_FEED"; signal_authority: false;
  state: "READY" | "DELAYED" | "UNAVAILABLE";
  retrieved_at_utc: string | null; next_attempt_at_utc: string | null;
  documents: OfficialDocument[]; reason_codes: string[];
  attention?: DocumentAttention[];
}
