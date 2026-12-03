export interface CachedReferenceSource {
  source: string; state: "READY" | "DELAYED" | "UNAVAILABLE" | "NOT_CONFIGURED";
  kind: string; source_url: string; documentation_url?: string; terms_url?: string; attribution?: string; retrieved_at_utc: string | null; reason_codes: string[];
  observations: Array<{ series_id: string; label: string; period: string; value: number; units: string }>;
}

export interface ReferenceContext {
  state: "UNAVAILABLE" | "DELAYED" | "REFERENCE_ONLY";
  observed_at_utc: string; channel_state: string;
  comparison: { periods: string[]; dollar_change_percent: number; real_yield_change_basis_points: number; period_age_days: number } | null;
  sources: Array<{ source: string; state: string; source_url?: string; retrieved_at_utc?: string | null; latest_period?: string | null; reason_codes?: string[] }>;
  reason_codes: string[]; live_probability: null; signal_authority: false;
}

export interface FundingContext {
  state: "UNAVAILABLE" | "DELAYED" | "REFERENCE_ONLY"; data_class: "DERIVED_REFERENCE"; signal_authority: false;
  effective_date: string | null; previous_effective_date: string | null;
  sofr_percent: number | null; effr_percent: number | null; spread_basis_points: number | null;
  sofr_change_basis_points: number | null; effr_change_basis_points: number | null;
  observed_at_utc: string; sources: Array<{ source: string; source_url: string; state: string; retrieved_at_utc: string | null }>;
  attribution: string; terms_url: string; calculation_author: string; reason_codes: string[];
  reference_rate_disclaimer?: string;
}

export interface SourceUseAudit {
  state: "NO_RECORDED_SOURCE_LEDGER" | "AVAILABILITY_ONLY_NOT_ABLATION"; captured_decisions: number;
  source_rows: Array<{ source: string; upstream_origin: string | null; recorded_decisions: number; ready_decisions: number }>;
  incremental_prediction_skill: null; probability: null; policy_effect: "NONE_ADVISORY_ONLY"; limitations: string[];
}

export interface IntelligenceLab {
  broker_server: string | null;
  symbol: string | null;
  policy_version: string;
  observed_at_utc: string;
  decision_as_of_utc: string | null;
  latest_record_id: string | null;
  latest_decision_id: string | null;
  sample_limit: number;
  monitoring?: { state: string; longest_gap_seconds: number; latest_review_age_seconds: number | null; cause: string; gaps: Array<{ after_review_utc: string; before_review_utc: string; seconds: number }> };
  funnel: {
    evaluated: number; candidates: number; confirmed: number; eligible: number; published: number;
    publication_anomalies?: number;
    blockers: Array<{ code: string; failed: number; sole_blocker: number }>;
    vote_dependence: Array<{ strategies: string[]; joint_directional_observations: number; agreements: number }>;
  };
  probability: { state: string; value: null; basis: string };
  source_usage?: SourceUseAudit;
  source_contracts: Array<{
    source: string; kind: string; cadence: string; state: string; purpose: string; url?: string;
    retrieved_at_utc?: string | null; period_age_days?: number | null; reason_codes?: string[];
    observation_series_total?: number;
    upstream_origin?: string; consumer_ids?: string[]; allowed_horizon?: string; signal_authority?: false;
    latest_observations?: Array<{ series_id: string; label?: string; period: string; value: number; units: string; known_at_utc?: string; release_url?: string }>;
  }>;
  forward_windows: Array<{ window_id: string; start_utc: string; end_utc: string; policy_version: string }>;
}

export interface ReplayResult { state: "MATCH" | "MISMATCH" | "UNAVAILABLE"; different_fields?: string[]; reason?: string; }
export interface DurationDiagnosticsData {
  eligible_cases: number; excluded_cases: number; validation_state: string;
  live_duration_prediction: null; promotion: "NOT_APPROVED";
  descriptive: { target_first: number; stop_first: number; neither: number } | null;
}
export interface PolicyAudit {
  state: string; policy_version: string; experiment_id: string; eligible: number; exposure_clusters: number;
  labelled: number; overlap_excluded: number; unresolved_or_gapped: number; reserved_rows_withheld: number;
  prospective_labels: number; outcomes: Record<string, number>; net_profit: null;
  duration_diagnostics?: DurationDiagnosticsData;
  confidence: { state: string; adequate_sample: boolean; live_probability: null; minimum_diagnostic_labels: number };
  hypothetical_cost_stress: Array<{ extra_points_per_observation: number; close_movement_points_after_spread_and_stress: number | null }>;
  cohorts: Array<{ session: string; regime: string; volatility: string; exposures: number; labelled: number; outcomes: Record<string, number> }>;
}
export interface HorizonExperiment {
  state: string; experiment_id: string; decisions: number;
  horizons: Array<{ minutes: number; labelled: number; gross_points: number | null; spread_adjusted_points: number | null; double_spread_points: number | null; net_points: null; overlap_excluded: number; unresolved_or_gapped: number }>;
}

export interface ShadowValidation {
  state: string; version: string; observed_at_utc: string; experiment_id: string; broker_server: string; symbol: string;
  sampled_decisions: number; sample_limit: number; extra_cost_points: number; reserved_rows_withheld: number;
  live_probability: null; promotion: "NOT_APPROVED";
  policy_horizons: Array<PolicyAudit & { horizon_minutes: number; published_clusters: number }>;
  bot_contributions: Array<{ strategy_id: string; eligible_removed: number; eligible_without_vote: number; labelled: number; outcomes: Record<string, number> }>;
  candidate_filter: { state: string; labels: number; minimum_labels: number; trained_until_utc?: string; test_start_utc?: string;
    validation_plan?: { gap_seconds: number; excluded?: number; training?: number; calibration?: number; test?: number };
    drift_psi?: { state: string; max_psi: number | null; reference_count: number; recent_count: number;
      features: Array<{ feature: string; psi: number }> };
    test?: { labels: number; brier_score: number; baseline_brier_score: number; coverage: number; bins: Array<{ count: number; mean_probability: number; observed_frequency: number }> } };
  volatility: { state: string; labels: number; test?: { labels: number; mae: number; baseline_mae: number; interval_coverage: number } };
  regime_challenger: { eligible: number };
  selection_control: { registered_trials: number; interval: [number, number] | null; per_comparison_alpha: number };
  news_studies?: { total_events: number; comparable_surprises: number; families: Record<string, number>; probability: null };
  forward_evaluation?: Array<{ model_id: string; labels: number; brier_score: number | null; state: string }>;
}

export interface ShadowWorkbench {
  archive_job?: ArchiveReplayJob | null;
  latest_archive_replay?: ArchiveReplay | null;
  forward_monitor?: { observed_at_utc: string; forecast_count: number; legacy_forecasts_without_actual_recording_timestamp: number;
    reports: Array<{ model_id: string; labels: number; monitor_state: string; brier_score: number | null;
      recent: { brier_score: number | null; baseline_brier_score: number | null; calibration_error: number | null } }> } | null;
  broker_server: string | null; symbol: string | null; running: boolean; operator_configured: boolean;
  registry: { runs: number; registered_trials: number; legacy_search_count: string };
  latest_experiment: ShadowValidation | null;
  shadow_status: { state: string; prospective_forecasts: number; latest_forecast: { probability: number; predicted_at_utc: string; authority: string } | null };
}

export interface ArchiveReplay {
  broker_server: string; symbol: string; evaluated: number; technical_candidates: number; full_policy_eligible: number;
  historical_quote_missing: number; historical_calendar_missing: number;
  frozen_replays: { matched: number; mismatched: number; unreplayable: number };
  cohorts: Array<{ session: string; regime: string; volatility: string; evaluated: number; technical_candidates: number }>;
  partitions: Array<{ partition: string; evaluated: number; resolved_price_candidates: number; gross_price_movement: number | null }>;
}

export interface ArchiveReplayJob {
  job_id: string; broker_server: string; symbol: string;
  job_state: "RUNNING" | "COMPLETE" | "FAILED" | "INTERRUPTED_SERVER_RESTART";
  progress?: { stage: string; completed: number; total: number };
  result?: ArchiveReplay; error?: string;
}
