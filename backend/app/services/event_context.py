"""Same-window broker proxies; nominal bond prices are not real yields."""
from app.schemas.market import DataStatus


def synchronized_context(at, *, now, gold, channels):
    from app.services.news_intelligence import _reaction
    primary = _reaction(at, now, "XAUUSD", DataStatus.MARKET_CLOSED, gold, minutes=1)
    values = []
    for role in ("DXY", "US10Y"):
        item = channels.get(role, {})
        reaction = _reaction(at, now, item.get("symbol"), DataStatus.MARKET_CLOSED, item.get("candles", []), minutes=1, context_proxy=True)
        values.append({"role": role, "symbol": item.get("symbol"), "kind": "BROKER_CONTEXT_PROXY_NOT_REAL_YIELD",
            "state": reaction.state, "change_percent": reaction.change_percent,
            "baseline_time_utc": reaction.baseline_time_utc.isoformat() if reaction.baseline_time_utc else None,
            "through_utc": reaction.through_utc.isoformat() if reaction.through_utc else None})
    synchronized = primary.state == "OBSERVED" and all(v["state"] == "OBSERVED" and v["baseline_time_utc"] == primary.baseline_time_utc.isoformat()
        and v["through_utc"] == primary.through_utc.isoformat() for v in values)
    return {"state": "SYNCHRONIZED_BROKER_PROXIES" if synchronized else "INCOMPLETE_OR_UNSYNCHRONIZED", "channels": values,
        "through_utc": primary.through_utc.isoformat() if synchronized else None, "real_yield_confirmed": False,
        "reason_codes": ["SAME_COMPLETED_M1_EVENT_WINDOW_REQUIRED", "BROKER_SYMBOL_SEMANTICS_REQUIRE_VERIFICATION",
                         "NOMINAL_YIELD_OR_BOND_CFD_NOT_REAL_YIELD", "NO_CAUSAL_OR_SIGNAL_AUTHORITY"]}
