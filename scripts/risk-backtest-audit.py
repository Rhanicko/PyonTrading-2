"""Repeat a frozen, read-only M5 diagnostic. Never tune or promote live rules."""
import argparse
from contextlib import closing
from dataclasses import asdict
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
from time import monotonic
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.analysis.backtesting import risk_report, run_backtest, valid_point
from app.services.chart_history import recorded_chart
from app.services.intelligence import fingerprint
from app.services.intelligence_lab import verify_replay


def run(args):
    now = datetime.now(UTC)
    uri = args.database.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        records = db.execute("SELECT record_id,observed_at_utc,inputs_blob,response_json FROM intelligence_decisions "
            "WHERE broker=? AND symbol=? ORDER BY observed_at_utc DESC LIMIT 10", (args.broker, args.symbol)).fetchall() if "intelligence_decisions" in tables else []
        windows = db.execute("SELECT start_utc,end_utc FROM intelligence_forward_windows WHERE broker=? AND symbol=?",
                             (args.broker, args.symbol)).fetchall() if "intelligence_forward_windows" in tables else []
    point = args.point
    origin = {"basis": "EXPLICIT_SCENARIO_NOT_HISTORICAL_CONTRACT_PROOF", "value": point} if point is not None else {"basis": "UNAVAILABLE", "value": None}
    parity = []
    for record_id, observed, blob, response in records:
        inputs = json.loads(zlib.decompress(blob))
        parity.append(verify_replay({"record_id": record_id, "inputs": inputs, "response": json.loads(response)}))
        quote = inputs.get("quote", {})
        if (point is None and inputs.get("input_fingerprint") == fingerprint(inputs)
            and quote.get("symbol") == args.symbol and quote.get("data_status") == "LIVE" and valid_point(quote.get("point"))):
            point = quote["point"]
            origin = {"basis": "LATEST_FROZEN_POINT_SCENARIO_NOT_HISTORICAL_CONTRACT_PROOF",
                      "value": point, "observed_at_utc": observed, "record_id": record_id}
    bars = recorded_chart(args.database, broker=args.broker, symbol=args.symbol, timeframe="M5", limit=args.limit, now=now)
    cutoff = min((datetime.fromisoformat(start) for start, end in windows if now < datetime.fromisoformat(end)), default=now)
    bars = [bar for bar in bars if bar.open_time_utc.timestamp()+300 <= cutoff.timestamp()]
    if len(bars) < 86:
        raise ValueError("INSUFFICIENT_VALID_SAME_BROKER_HISTORY")
    dataset_hash = hashlib.sha256(json.dumps([b.model_dump(mode="json") for b in bars], sort_keys=True).encode()).hexdigest()
    digests, durations = [], []
    for index in range(args.repeats):
        started = monotonic()
        results, trials, reasons = run_backtest(bars, point)
        risk = risk_report(bars, trials, point)
        payload = {"results": [asdict(r) for r in results], "risk_analysis": risk, "reason_codes": reasons}
        digests.append(hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest())
        durations.append(round(monotonic()-started, 3))
        print(f"Repeat {index+1}/{args.repeats}: {len(bars)} bars, {len(trials)} price-only trials, {durations[-1]}s", flush=True)
    report = {"version": "repeatable-risk-audit-v1", "at_utc": now.isoformat(), "broker": args.broker, "symbol": args.symbol,
              "completed_candles": len(bars), "dataset_start_utc": bars[0].open_time_utc.isoformat(),
              "dataset_end_open_utc": bars[-1].open_time_utc.isoformat(), "dataset_sha256": dataset_hash,
              "repeats": args.repeats, "repeated_results_match": len(set(digests)) == 1,
              "result_sha256": digests, "duration_seconds": durations, "point_origin": origin,
              "forward_reservations_excluded": cutoff < now, "frozen_policy_parity": parity, **payload,
              "limitations": ["REPEATS_ARE_NOT_ADDITIONAL_INDEPENDENT_EVIDENCE", "POINT_ASSUMED_CONSTANT_SCENARIO",
                  "STANDALONE_M5_NOT_COMPLETE_LIVE_POLICY", "INSPECTED_HISTORY_NOT_NEW_HOLDOUT", "NO_FILLS_OR_NET_PROFIT", "NO_MODEL_PROMOTION"]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    print(f"Report: {args.output}", flush=True)
    return 0 if report["repeated_results_match"] and all(p["state"] == "MATCH" for p in parity) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path(__file__).resolve().parents[1] / "data/pyontrading2.db")
    parser.add_argument("--broker", required=True)
    parser.add_argument("--symbol", default="XAUUSD")
    parser.add_argument("--limit", type=int, default=6000)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--point", type=float)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if (not 86 <= args.limit <= 50000 or not 1 <= args.repeats <= 5
        or (args.point is not None and not valid_point(args.point)) or args.output.suffix.lower() != ".json"
        or args.output.resolve() == args.database.resolve()):
        parser.error("Use 86..50000 candles, 1..5 repeats, a positive finite point scenario and a separate .json output")
    raise SystemExit(run(args))
