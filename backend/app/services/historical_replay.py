"""Bounded historical coordinator replay; missing as-of inputs remain missing."""
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from types import SimpleNamespace

from app.analysis.policy_audit import evaluate_policy
from app.schemas.market import DataStatus, EventsResponse, QuoteResponse
from app.services.intelligence_lab import verify_replay
from app.services.research import ResearchCoordinator, TIMEFRAME_SPECS, AUXILIARY_TIMEFRAME_SPECS

DURATIONS = {s.timeframe: s.duration for s in (*TIMEFRAME_SPECS, *AUXILIARY_TIMEFRAME_SPECS)}


class ArchiveReader:
    def __init__(self, archive, *, symbol, as_of):
        self.symbol, self.as_of = symbol, as_of
        self.archive = {}
        self.times = {}
        for tf, values in archive.items():
            bars = sorted((b for b in values if b.completed), key=lambda b: b.open_time_utc)
            if len({b.open_time_utc for b in bars}) != len(bars):
                raise ValueError("ARCHIVE_MUST_BE_UNIQUE")
            if any(not all(isfinite(v) and v > 0 for v in (b.open, b.high, b.low, b.close))
                   or not b.low <= min(b.open, b.close) <= max(b.open, b.close) <= b.high for b in bars):
                raise ValueError("ARCHIVE_PRICE_INVALID")
            self.archive[tf] = bars
            self.times[tf] = [b.open_time_utc for b in bars]

    def candles(self, symbol, timeframe, limit):
        if symbol != self.symbol or timeframe not in DURATIONS:
            return DataStatus.NOT_CONFIGURED, ["HISTORICAL_SOURCE_MISSING"], []
        end = bisect_right(self.times.get(timeframe, []), self.as_of-DURATIONS[timeframe])
        found = self.archive.get(timeframe, [])[max(0, end-limit):end]
        return (DataStatus.LIVE if found else DataStatus.HISTORY_INSUFFICIENT), ["RETROSPECTIVE_ARCHIVED_COMPLETED_BARS_NOT_ASOF_QUOTE"], found


def replay_archive(archive, frozen, *, symbol, now, limit=250, extra_cost_points=10, windows=(), on_progress=None):
    if not 1 <= limit <= 1000 or not isfinite(extra_cost_points) or not 0 <= extra_cost_points <= 10000:
        raise ValueError("ARCHIVE_REPLAY_LIMIT_INVALID")
    cutoff = min((datetime.fromisoformat(w["start_utc"]) for w in windows
                  if now < datetime.fromisoformat(w["end_utc"])), default=now)
    reader = ArchiveReader(archive, symbol=symbol, as_of=now)
    m5 = [b for b in reader.archive.get("M5", []) if b.open_time_utc+timedelta(minutes=65) < cutoff]
    # Fixed hourly decision grid, never selected on outcome or indicator strength.
    anchors = m5[::12][-limit:]
    def calendar():
        return EventsResponse(observed_at_utc=reader.as_of, data_status=DataStatus.NOT_CONFIGURED,
                              reason_codes=["HISTORICAL_CALENDAR_NOT_RECORDED"], source="HISTORICAL_COVERAGE", source_url="")
    coordinator = ResearchCoordinator(reader, SimpleNamespace(upcoming_usd_events=calendar), Path("OFFLINE_NO_DATABASE"))
    state = {"operations": {"kill_switch_enabled": True, "model_promotion_state": "NOT_APPROVED"},
             "strategy_settings": {}, "evidence_before": 0}
    observations, cohorts, blockers = [], defaultdict(lambda: {"evaluated": 0, "technical_candidates": 0}), Counter()
    by_time = {b.open_time_utc: b for b in reader.archive.get("M5", [])}
    frozen_visible = [r for r in frozen if datetime.fromisoformat(r["observed_at_utc"])+timedelta(hours=4) < cutoff]
    matched = mismatched = unreplayable = 0
    for index, row in enumerate(frozen_visible):
        result = verify_replay(row)["state"]
        matched += result == "MATCH"
        mismatched += result == "MISMATCH"
        unreplayable += result == "UNAVAILABLE"
        if on_progress:
            on_progress("FROZEN_POLICY_PARITY", index+1, len(frozen_visible))
    for index, bar in enumerate(anchors):
        known = bar.open_time_utc+timedelta(minutes=5)
        reader.as_of = known
        quote = QuoteResponse(symbol=symbol, observed_at_utc=known, data_status=DataStatus.NOT_CONFIGURED,
                              reason_codes=["HISTORICAL_BID_ASK_NOT_RECORDED"])
        response = coordinator.snapshot(symbol, persist_evidence=False, quote_snapshot=quote,
                                        observed_at_utc=known, runtime_state=state)
        votes = response.strategy_ensemble.votes
        directions = Counter(v.decision for v in votes if v.decision != "ABSTAIN")
        direction = next((key for key, count in directions.items() if count >= 2 and len(directions) == 1), None)
        regime = response.session_regime
        cohort = cohorts[(regime.session_label, regime.market_regime, regime.volatility_regime)]
        cohort["evaluated"] += 1
        cohort["technical_candidates"] += bool(direction)
        for check in response.live_research_watch.signal_proof.checks:
            if not check.passed:
                blockers[check.code] += 1
        # Next-bar open to fixed one-hour close, not an entry/fill simulation.
        future = [by_time.get(known+timedelta(minutes=5*i)) for i in range(12)]
        contiguous = all(b is not None and b.completed for b in future)
        gross = (1 if direction == "WATCH_LONG" else -1)*(future[-1].close-future[0].open) if direction and contiguous else None
        observations.append({"known_at_utc": known.isoformat(), "resolved_at_utc": (known+timedelta(hours=1)).isoformat(),
            "technical_direction": direction, "gross_price_movement": gross, "recorded_spread_points": future[0].spread_points if contiguous else None,
            "session": regime.session_label, "regime": regime.market_regime, "volatility": regime.volatility_regime,
            "full_policy_eligible": False, "basis": "PRICE_ONLY_NOT_PUBLICATION_OR_FILLS"})
        if on_progress:
            on_progress("HISTORICAL_COORDINATOR", index+1, len(anchors))
    boundaries = [observations[int(len(observations)*part)]["known_at_utc"] if observations else None for part in (.6, .8)]
    partitions = []
    for name, start, end in (("training", None, boundaries[0]), ("validation", boundaries[0], boundaries[1]), ("held_out", boundaries[1], None)):
        items = [r for r in observations if (start is None or r["known_at_utc"] >= start) and (end is None or r["resolved_at_utc"] < end)]
        values = [r["gross_price_movement"] for r in items if r["gross_price_movement"] is not None]
        partitions.append({"partition": name, "evaluated": len(items), "resolved_price_candidates": len(values),
                           "gross_price_movement": sum(values) if values else None, "net_profit": None})
    return {"version": "archive-coordinator-coverage-v1", "state": "PARTIAL_HISTORICAL_COVERAGE", "evaluated": len(observations),
        "full_policy_eligible": 0, "historical_quote_missing": len(observations), "historical_calendar_missing": len(observations),
        "technical_candidates": sum(c["technical_candidates"] for c in cohorts.values()), "observations": observations,
        "partitions": partitions, "frozen_replays": {"matched": matched, "mismatched": mismatched, "unreplayable": unreplayable},
        "full_policy_horizons": [evaluate_policy(frozen_visible, archive.get("M1", []), now=now, windows=list(windows),
             extra_cost_points=extra_cost_points, horizon_minutes=h) for h in (15, 60, 240)],
        "cohorts": [{"session": k[0], "regime": k[1], "volatility": k[2], **v} for k, v in sorted(cohorts.items())],
        "blockers": dict(blockers), "net_profit": None, "promotion": "NOT_APPROVED",
        "limitations": ["RETROSPECTIVE_BAR_ARCHIVE_NOT_KNOWLEDGE_VINTAGE", "FIXED_DEFAULT_RULE_SCENARIO_NOT_HISTORICAL_CONTROLS",
            "PRICE_ONLY_CANDIDATES_NOT_COMPLETE_POLICY_SIGNALS", "HISTORICAL_POINT_COMMISSION_SLIPPAGE_FINANCING_UNAVAILABLE",
            "FIXED_GRID_NO_PARAMETER_SELECTION", "INSPECTED_HISTORY_NOT_NEW_HOLDOUT", "NO_ORDER_EXECUTION"]}
