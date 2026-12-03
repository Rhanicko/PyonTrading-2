"""Read-only HTTP smoke audit of the running recorded-policy integration."""
from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, sleep
from urllib.request import urlopen


def audit(base_url: str, seconds: int) -> dict:
    checks, errors, observations = [], [], []
    started = monotonic()
    while True:
        try:
            def get(path):
                before = monotonic()
                with urlopen(base_url + path, timeout=15) as response:
                    value = json.load(response)
                checks.append({"path": path, "milliseconds": round((monotonic() - before) * 1000, 2)})
                return value
            connection = get("/api/connection")
            research = get("/api/research")
            lab = get("/api/research/intelligence")
            trace = research.get("decision_trace")
            assert trace, "DECISION_TRACE_MISSING"
            assert all(bot.get("decision_id") == trace["decision_id"] for bot in research["bots"]), "BOT_TRACE_MISMATCH"
            assert research["live_research_watch"]["decision_id"] == trace["decision_id"], "WATCH_TRACE_MISMATCH"
            assert lab["broker_server"] == connection["broker_server"] and lab["symbol"] == connection["configured_symbol"], "LAB_SOURCE_MISMATCH"
            assert lab["probability"]["value"] is None, "UNSUPPORTED_LIVE_PROBABILITY"
            replay = get("/api/research/intelligence/replay/" + lab["latest_record_id"]) if lab["latest_record_id"] else {"state": "NO_NEW_FORMAT_RECORDS"}
            assert replay["state"] in {"MATCH", "NO_NEW_FORMAT_RECORDS"}, "REPLAY_NOT_MATCHING"
            event_page = get("/api/research/intelligence/events")
            assert all(item["broker"] == connection["broker_server"] and item["symbol"] == connection["configured_symbol"] for item in event_page["events"]), "EVENT_SOURCE_MISMATCH"
            observations.append({"at_utc": datetime.now(UTC).isoformat(), "data_status": research["data_status"], "bots": len(research["bots"]), "publication_state": research["live_research_watch"]["signal_proof"]["publication_state"], "funnel": lab["funnel"], "replay_state": replay["state"], "macro_state": (research.get("published_macro") or {}).get("state")})
            print(f"Aligned {len(research['bots'])} bots; replay {replay['state']}; market {research['data_status']}", flush=True)
        except Exception as error:
            errors.append({"type": type(error).__name__, "message": str(error)})
            print(f"Audit failure: {type(error).__name__}: {error}", flush=True)
        if monotonic() - started >= seconds:
            break
        sleep(min(10, max(0, seconds - (monotonic() - started))))
    return {"recorded_at_utc": datetime.now(UTC).isoformat(), "seconds": round(monotonic() - started, 1), "checks": checks, "observations": observations, "errors": errors,
            "limitations": ["NO_BROKER_ORDERS", "NOT_PROFITABILITY_VALIDATION", "NO_FAKE_SIGNALS", "GET_ENDPOINTS_ONLY"]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8765")
    parser.add_argument("--seconds", type=int, default=0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 0 <= args.seconds <= 3600 or not args.base_url.startswith("http://127.0.0.1:"):
        parser.error("Use localhost and a duration between 0 and 3600 seconds")
    report = audit(args.base_url.rstrip("/"), args.seconds)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    raise SystemExit(1 if report["errors"] else 0)
