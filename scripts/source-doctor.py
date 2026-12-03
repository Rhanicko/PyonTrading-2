"""Read-only local feed check. No broker calls, credentials, settings or orders."""
import argparse
import json
from urllib.request import urlopen


def check_source(port: int) -> int:
    results = {}
    for name, path in (("service", "/api/health"), ("terminal", "/api/connection"),
                       ("quote", "/api/quote"), ("chart", "/api/candles?tf=M5&limit=5")):
        try:
            with urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as response:
                results[name] = json.load(response)
        except (OSError, ValueError) as error:
            results[name] = {}
            print(f"{name}: request failed ({type(error).__name__})")
    health, connection, quote, chart = (results[key] for key in ("service", "terminal", "quote", "chart"))
    print(f"Service: {'ready' if health.get('ready') else 'unavailable'}")
    print(f"MT5: {'connected' if connection.get('terminal_connected') else 'disconnected'}")
    print(f"Broker: {connection.get('broker_server') or 'unknown'} / Symbol: {connection.get('configured_symbol') or 'not selected'}")
    print(f"Quote: {quote.get('data_status', 'unavailable')}")
    print(f"Chart: {chart.get('source', 'unavailable')} / {len(chart.get('candles', []))} bars")
    reasons = quote.get("reason_codes", [])
    print("Reasons: " + (", ".join(reasons) or "none reported"))
    if not health.get("ready"):
        print("Next: open Start-PyonTrading2.bat. Check logs/server-error.log if startup fails.")
        return 1
    if not connection.get("terminal_connected"):
        print("Next: open MT5, check its connection indicator and sign in there. Never share your password.")
        return 1
    if "BROKER_CLOCK_CALIBRATION_PENDING" in reasons:
        print("Waiting for advancing broker ticks. Market closure can pause clock verification.")
        print("Next: leave MT5 open. Automatic polling confirms the clock when ticks advance; recorded charts are not live prices.")
        return 2
    if quote.get("data_status") in {"STALE", "DELAYED", "MARKET_CLOSED"}:
        print("Next: check whether the symbol is trading. Closed/paused feeds do not produce new signals; polling continues.")
        return 2
    if quote.get("data_status") != "LIVE":
        print("Next: check the exact broker symbol and Windows automatic date/time. Do not force an offset or delete data.")
        return 1
    if not chart.get("candles") or chart.get("data_status") != "LIVE" or chart.get("source") == "MT5_LOCAL_ARCHIVE":
        print("Next: quote recovered; chart history is not yet verified. Keep MT5 open and use Check source again.")
        return 2
    print("Source verified at this check. This is not a profitability or future-uptime guarantee.")
    return 0


def check_references(port: int) -> int:
    """Inspect local cached source states; no direct upstream requests or mutations."""
    try:
        def read(route):
            with urlopen(f"http://127.0.0.1:{port}/api/{route}", timeout=12) as response:
                result = json.load(response)
                if not isinstance(result, dict):
                    raise ValueError("LOCAL_RESPONSE_NOT_AN_OBJECT")
                return result
        health = read("sources/research-status")
    except (OSError, ValueError):
        print("Research source check unavailable. Start the local launcher, wait for startup, and run this check again.")
        return 1
    sources = health.get("sources")
    if not isinstance(sources, list) or any(not isinstance(item, dict) for item in sources):
        print("Research source response is incomplete. Start the local launcher and retry; no data was changed.")
        return 1
    attention = False
    print("Cached research sources (not live-price or profitability verification):")
    for source in sources:
        state = source.get("state", "UNAVAILABLE")
        count = source.get("records", 0)
        print(f"{source.get('source', 'UNKNOWN')}: {state} / {count} records")
        if state != "READY" and source.get("next_attempt_at_utc"):
            print(f"  Next scheduled check UTC: {source['next_attempt_at_utc']}; provider cooldown still applies.")
        attention |= state != "READY"
    if not sources:
        attention = True
    print("NOT_CONFIGURED: optional server-side setup is missing; never paste keys into chat.")
    print("DELAYED/UNAVAILABLE: last-good data, if any, stays labelled. Automatic refresh respects provider cooldowns.")
    print("Do not delete the database, force clocks or remove signal gates to clear a source warning.")
    print("This check is read-only. It does not start training, reconnect accounts, place orders or claim higher accuracy.")
    return 2 if attention else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--references", action="store_true", help="Also inspect optional cached research sources")
    parser.add_argument("--references-only", action="store_true", help="Inspect research sources without the separate broker recovery checks")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Use a local port between 1 and 65535")
    if args.references_only:
        raise SystemExit(check_references(args.port))
    result = check_source(args.port)
    if args.references:
        optional = check_references(args.port)
        result = result or optional
    raise SystemExit(result)
