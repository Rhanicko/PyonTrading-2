from __future__ import annotations

from collections import Counter
from itertools import combinations
from datetime import UTC, datetime

from app.services.intelligence import replay_snapshot


def summarize_monitoring(rows: list[dict], *, now: datetime) -> dict:
    times = sorted({datetime.fromisoformat(row["observed_at_utc"]).astimezone(UTC) for row in rows})
    gaps = [{"after_review_utc": a.isoformat(), "before_review_utc": b.isoformat(), "seconds": (b - a).total_seconds()}
            for a, b in zip(times, times[1:]) if (b - a).total_seconds() > 600]
    latest_age = max(0, (now - times[-1]).total_seconds()) if times else None
    return {"state": "NO_RECORDS" if not times else "STALE_REVIEWS" if latest_age > 600 else "REVIEW_GAPS" if gaps else "RECENT_SAMPLE",
            "latest_review_age_seconds": latest_age,
            "longest_gap_seconds": max((gap["seconds"] for gap in gaps), default=0),
            "gaps": sorted(gaps, key=lambda gap: gap["seconds"], reverse=True)[:5],
            "cause": "NOT_INFERRED", "scope": "CURRENT_POLICY_RECORDED_SAMPLE_NOT_24H_COVERAGE"}


def verify_replay(record: dict) -> dict:
    try:
        restored = replay_snapshot(record["inputs"]).model_dump(mode="json")
    except (ValueError, KeyError, TypeError) as error:
        return {"state": "UNAVAILABLE", "reason": str(error), "record_id": record.get("record_id")}
    different = [key for key in sorted(set(restored) | set(record["response"])) if restored.get(key) != record["response"].get(key)]
    return {"state": "MATCH" if not different else "MISMATCH", "different_fields": different,
            "record_id": record.get("record_id"), "scope": "FULL_RECORDED_POLICY_SNAPSHOT_NOT_FILLS"}


def summarize_decisions(rows: list[dict]) -> dict:
    failed, sole = Counter(), Counter()
    pairs: dict[tuple[str, str], list[int]] = {}
    counts = dict(evaluated=len(rows), candidates=0, confirmed=0, eligible=0, published=0, publication_anomalies=0)
    for row in rows:
        response = row["response"]
        ensemble = response.get("strategy_ensemble") or {}
        watch = response.get("live_research_watch") or {}
        proof = watch.get("signal_proof") or {}
        checks = proof.get("checks") or []
        failures = {check["code"] for check in checks if not check["passed"]}
        failed.update(failures)
        if len(failures) == 1:
            sole.update(failures)
        candidate = ensemble.get("decision") in {"WATCH_LONG", "WATCH_SHORT"}
        confirmed = candidate and (response.get("top_down") or {}).get("state") == "CONFIRMED"
        eligible = confirmed and bool(checks) and not failures and proof.get("publication_state") == "ELIGIBLE"
        counts["candidates"] += candidate
        counts["confirmed"] += confirmed
        counts["eligible"] += eligible
        counts["published"] += bool(row.get("published"))
        counts["publication_anomalies"] += bool(row.get("published")) and not eligible
        votes = [vote for vote in ensemble.get("votes", []) if vote["decision"] != "ABSTAIN"]
        for a, b in combinations(sorted(votes, key=lambda vote: vote["strategy_id"]), 2):
            stats = pairs.setdefault((a["strategy_id"], b["strategy_id"]), [0, 0])
            stats[0] += 1
            stats[1] += a["decision"] == b["decision"]
    return {
        **counts, "blockers": [{"code": code, "failed": count, "sole_blocker": sole[code]} for code, count in failed.most_common()],
        "vote_dependence": [{"strategies": list(pair), "joint_directional_observations": stats[0], "agreements": stats[1]} for pair, stats in sorted(pairs.items())],
        "ablation_mode": "OFFLINE_AVAILABILITY_ONLY", "probability": None,
        "probability_state": "NOT_ESTABLISHED", "costs_state": "INCOMPLETE",
        "limitations": ["RECORDED_INPUTS_ONLY", "LEGACY_UNSCOPED_RUNS_EXCLUDED", "NOT_A_PROFITABILITY_TEST", "NO_GATE_OVERRIDES", "NO_ORDER_EXECUTION"],
    }


def summarize_source_use(rows: list[dict]) -> dict:
    """Availability audit of captured ledgers, not an experiment or performance score."""
    captured, sources = 0, {}
    for row in rows:
        ledger = ((row.get("response") or {}).get("published_macro") or {}).get("evidence_ledger")
        if not isinstance(ledger, dict) or ledger.get("version") != "source-consumer-ledger-v1":
            continue
        captured += 1
        seen = set()
        for item in ledger.get("items", []):
            name = item.get("source")
            if not isinstance(name, str) or name in seen:
                continue
            seen.add(name)
            counts = sources.setdefault(name, {"source": name, "upstream_origin": item.get("upstream_origin"),
                "recorded_decisions": 0, "ready_decisions": 0})
            counts["recorded_decisions"] += 1
            counts["ready_decisions"] += item.get("state") == "READY"
    return {"state": "AVAILABILITY_ONLY_NOT_ABLATION" if captured else "NO_RECORDED_SOURCE_LEDGER",
        "captured_decisions": captured, "source_rows": sorted(sources.values(), key=lambda item: item["source"]),
        "incremental_prediction_skill": None, "probability": None, "policy_effect": "NONE_ADVISORY_ONLY",
        "limitations": ["SOURCE_COVERAGE_NOT_ACCURACY", "NO_RETROACTIVE_CURRENT_CACHE_BACKFILL", "CHRONOLOGICAL_SOURCE_ABLATIONS_AND_FORWARD_OUTCOMES_REQUIRED"]}
