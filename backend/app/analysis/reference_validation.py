"""Matched-period public USD/real-yield context, never an intraday signal vote."""
from datetime import UTC, date, datetime, timedelta
from math import isfinite


def reference_context(references, *, now=None):
    now = now or datetime.now(UTC)
    base = {"state": "UNAVAILABLE", "observed_at_utc": now.isoformat(), "channel_state": "UNAVAILABLE",
            "comparison": None, "sources": [], "live_probability": None, "signal_authority": False,
            "reason_codes": ["LAGGED_REFERENCE_NOT_INTRADAY_CONFIRMATION", "BROAD_USD_NOT_DXY", "NO_CAUSAL_OR_PREDICTIVE_CLAIM"]}
    required = (("FED_H10_BROAD_DOLLAR", "JRXWTFB_N", "INDEX_JANUARY_2006_100"),
                ("US_TREASURY_REAL_YIELDS", "TC_10YEAR", "PERCENT_PER_ANNUM"))
    selected = []
    try:
        if now.utcoffset() is None:
            raise ValueError("REFERENCE_CLOCK_INVALID")
        base["sources"] = [{"source": source.get("source"), "state": source.get("state"),
                            "source_url": source.get("source_url"), "retrieved_at_utc": source.get("retrieved_at_utc"),
                            "latest_period": source.get("latest_period"), "reason_codes": source.get("reason_codes", [])}
                           for name, _, _ in required for source in references if source.get("source") == name]
        for name, series, units in required:
            matches = [r for r in references if r.get("source") == name]
            if len(matches) != 1:
                return {**base, "reason_codes": [*base["reason_codes"], "REQUIRED_REFERENCE_MISSING_OR_DUPLICATE"]}
            source = matches[0]
            retrieved = datetime.fromisoformat(source["retrieved_at_utc"])
            if (source.get("state") != "READY" or retrieved.utcoffset() is None
                or not timedelta(0) <= now-retrieved < timedelta(hours=6)):
                return {**base, "state": "DELAYED", "reason_codes": [*base["reason_codes"], "REFERENCE_NOT_FRESH"]}
            points = {}
            for item in source["observations"]:
                if item["series_id"] != series:
                    continue
                period = date.fromisoformat(item["period"])
                known = datetime.fromisoformat(item["known_at_utc"])
                value = item["value"]
                if (period > now.date() or period in points or known.utcoffset() is None or not known <= retrieved <= now
                    or item["units"] != units or isinstance(value, bool) or not isfinite(value)
                    or (name == "FED_H10_BROAD_DOLLAR" and value <= 0)):
                    raise ValueError("REFERENCE_OBSERVATION_INVALID")
                points[period] = value
            selected.append(points)
        common = sorted(selected[0].keys() & selected[1].keys())
        if len(common) < 2:
            return {**base, "reason_codes": [*base["reason_codes"], "TWO_MATCHED_PERIODS_REQUIRED"]}
        first, last = common[-2:]
        if (now.date()-last).days > 10 or (last-first).days > 7:
            return {**base, "state": "DELAYED", "reason_codes": [*base["reason_codes"], "MATCHED_PERIODS_TOO_OLD_OR_FAR_APART"]}
        dollar = (selected[0][last]/selected[0][first]-1)*100
        real_yield = (selected[1][last]-selected[1][first])*100
        if not isfinite(dollar) or not isfinite(real_yield):
            raise ValueError("REFERENCE_CHANGE_INVALID")
        if any(max(points) != last for points in selected):
            base["reason_codes"].append("COMMON_PERIOD_OLDER_THAN_LATEST_SOURCE")
        return {**base, "state": "REFERENCE_ONLY", "channel_state": "BOTH_RISING" if dollar > 0 and real_yield > 0 else "BOTH_FALLING" if dollar < 0 and real_yield < 0 else "DIVERGENT_OR_FLAT",
                "comparison": {"periods": [first.isoformat(), last.isoformat()], "dollar_change_percent": dollar,
                               "real_yield_change_basis_points": real_yield, "period_age_days": (now.date()-last).days}}
    except (KeyError, TypeError, ValueError, OverflowError):
        return {**base, "reason_codes": [*base["reason_codes"], "REFERENCE_CONTRACT_INVALID"]}
