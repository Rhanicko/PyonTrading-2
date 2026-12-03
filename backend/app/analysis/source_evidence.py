"""Source-consumer ledger for advisory evidence. No votes, risk overrides or scores."""
from collections import Counter
from datetime import datetime
from urllib.parse import parse_qsl, urlsplit

# Origin is upstream provenance, NOT a declaration of statistical independence.
CATALOG = {
    "BLS_PUBLIC_API_V1": ("US_BLS", "PUBLISHED_REFERENCE", "MONTHLY_REVISABLE"),
    "BLS_REVIEWED_MONTHLY_SERIES": ("US_BLS", "PUBLISHED_REFERENCE", "MONTHLY_REVISABLE"),
    "US_TREASURY_REAL_YIELDS": ("US_TREASURY", "PUBLISHED_REFERENCE", "DATED_DAILY_NOT_INTRADAY"),
    "FRED_ALFRED": ("US_TREASURY", "DATED_VINTAGE_REFERENCE", "DATED_DAILY_NOT_INTRADAY"),
    "FED_H10_BROAD_DOLLAR": ("FEDERAL_RESERVE_BOARD", "PUBLISHED_REFERENCE", "DATED_DAILY_NOT_INTRADAY"),
    "FED_MONETARY_RSS": ("FEDERAL_RESERVE_BOARD", "OFFICIAL_DOCUMENT", "ISSUER_PUBLICATION_NOT_PRICE_FORECAST"),
    "FED_SPEECHES_RSS": ("FEDERAL_RESERVE_BOARD", "OFFICIAL_DOCUMENT", "ISSUER_PUBLICATION_NOT_PRICE_FORECAST"),
    "NYFED_SOFR": ("FEDERAL_RESERVE_BANK_OF_NEW_YORK", "PUBLISHED_REFERENCE", "DATED_OVERNIGHT_RATE"),
    "NYFED_EFFR": ("FEDERAL_RESERVE_BANK_OF_NEW_YORK", "PUBLISHED_REFERENCE", "DATED_OVERNIGHT_RATE"),
    "CFTC_COT": ("US_CFTC", "PUBLISHED_REFERENCE", "WEEKLY_LAGGED_POSITIONING_NOT_FLOW"),
    "PHILADELPHIA_FED_MBOS": ("FEDERAL_RESERVE_BANK_OF_PHILADELPHIA", "PUBLISHED_REFERENCE", "MONTHLY_REVISABLE"),
    "DOL_WEEKLY_CLAIMS": ("US_DOL", "PUBLISHED_REFERENCE", "WEEKLY_REVISABLE"),
    "BEA_RELEASE_NOTICES": ("US_BEA", "RELEASE_NOTICE_NOT_ACTUAL", "ISSUER_NOTICE_ONLY"),
    "BEA_NIPA_GDP": ("US_BEA", "PUBLISHED_REFERENCE", "QUARTERLY_REVISABLE"),
    "CENSUS_RESIDENTIAL_CONSTRUCTION": ("US_CENSUS_BUREAU", "PUBLISHED_REFERENCE", "MONTHLY_REVISABLE"),
    "CENSUS_ADVANCE_RETAIL": ("US_CENSUS_BUREAU", "PUBLISHED_REFERENCE", "MONTHLY_REVISABLE"),
    "CENSUS_ADVANCE_DURABLES": ("US_CENSUS_BUREAU", "PUBLISHED_REFERENCE", "MONTHLY_REVISABLE"),
    "US_TREASURY_AUCTIONS_V2": ("US_TREASURY", "OFFICIAL_AUCTION_CONTEXT", "AUCTION_DATE_ONLY"),
    "EIA_WEEKLY_CRUDE_STOCKS": ("US_EIA_WPSR", "PUBLISHED_LEVEL_AND_DERIVED_CHANGE", "WEEKLY_REVISABLE"),
    "CLEVELAND_FED_INFLATION_NOWCAST": ("FEDERAL_RESERVE_BANK_OF_CLEVELAND", "MODEL_NOWCAST_NOT_CONSENSUS_OR_ACTUAL", "CURRENT_MONTH_OR_QUARTER_INFLATION_NOT_INTRADAY"),
}


def _stamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("SOURCE_TIME_REQUIRES_OFFSET")
    return stamp


def _sources(published):
    sources = [published] if published.get("source") else []
    for collection in ("reference_sources", "document_sources"):
        value = published.get(collection, [])
        sources += value if isinstance(value, list) else []
    if isinstance(published.get("auction_context"), dict):
        sources.append(published["auction_context"])
    return [row for row in sources if isinstance(row, dict)]


def source_evidence_ledger(published, *, now):
    sources = _sources(published)
    duplicates = Counter(row.get("source") for row in sources if isinstance(row, dict))
    items, groups = [], {}
    for source in sources[:32]:
        if not isinstance(source, dict) or not isinstance(source.get("source"), str):
            continue
        name = source["source"]
        origin, kind, horizon = CATALOG.get(name, ("UNVERIFIED_UPSTREAM", "UNCLASSIFIED_OPTIONAL_CONTEXT", "UNVERIFIED"))
        points = source.get("observations", source.get("documents", source.get("auctions", [])))
        invalid_points = not isinstance(points, list) or any(not isinstance(point, dict) for point in points)
        points = [] if invalid_points else points
        # FRED is currently restricted to DFII10. Future allowlists must review origins.
        if name == "FRED_ALFRED" and any(row.get("series_id") not in {"DFII10"} for row in points):
            origin = "UNVERIFIED_FRED_UPSTREAM"
        state = source.get("state", "UNAVAILABLE")
        reasons = ["SOURCE_OBSERVATIONS_INVALID"] if invalid_points else []
        if invalid_points:
            state = "UNAVAILABLE"
        try:
            retrieved = _stamp(source["retrieved_at_utc"])
            if retrieved > now or duplicates[name] != 1:
                raise ValueError("SOURCE_AFTER_AS_OF_OR_DUPLICATE")
            for point in points:
                known = point.get("known_at_utc", point.get("first_observed_at_utc"))
                if known and _stamp(known) > retrieved:
                    raise ValueError("SOURCE_KNOWN_AFTER_RETRIEVAL")
        except (KeyError, TypeError, ValueError, OverflowError):
            if state == "READY":
                state = "UNAVAILABLE"
                reasons.append("OPTIONAL_SOURCE_TIME_OR_IDENTITY_INVALID")
        if state == "READY" and not points:
            state = "UNAVAILABLE"
            reasons.append("NO_TYPED_OBSERVATIONS")
        consumers = ["source_coverage"] if name == "CLEVELAND_FED_INFLATION_NOWCAST" else ["quality", "calendar", "risk", "postmortem"]
        if horizon in {"DATED_DAILY_NOT_INTRADAY", "DATED_OVERNIGHT_RATE"}:
            consumers.append("context")
        item = {"source": name, "state": state, "data_class": kind, "upstream_origin": origin, "allowed_horizon": horizon,
            "consumer_ids": consumers, "signal_authority": False, "policy_effect": "NONE_ADVISORY_ONLY",
            "records": len(points), "retrieved_at_utc": source.get("retrieved_at_utc"), "reason_codes": reasons}
        items.append(item)
        groups.setdefault(origin, []).append(name)
    return {"version": "source-consumer-ledger-v1", "as_of_utc": now.isoformat(), "items": items,
        "available_sources": sum(item["state"] == "READY" for item in items), "upstream_groups": groups,
        "policy_effect": "NONE_ADVISORY_ONLY", "probability": None, "signal_authority": False,
        "limitations": ["SHARED_ORIGIN_NOT_STATISTICAL_INDEPENDENCE", "COVERAGE_NOT_PREDICTIVE_SKILL",
            "OPTIONAL_CONTEXT_CANNOT_RELAX_CORE_GATES", *(["SOURCE_LIST_TRUNCATED"] if len(sources) > 32 else [])]}


def annotate_analysts(bots, ledger):
    notes = {
        "calendar": f"Optional evidence ledger: {ledger['available_sources']}/{len(ledger['items'])} source caches usable at this review; observations only, no additional votes.",
        "quality": "Optional source timestamps and identities are recorded separately; core broker integrity requirements are unchanged.",
        "risk": "Optional documents, funding and macro references cannot relax price, spread, calendar, top-down or performance gates.",
        "context": "Dated funding/USD/real-yield references are not synchronized intraday price confirmations.",
        "postmortem": "The captured source-consumer ledger supports prospective availability audits; incremental predictive contribution is not established.",
    }
    return [bot.model_copy(update={"facts": [*bot.facts, notes[bot.bot_id]]}) if bot.bot_id in notes else bot for bot in bots]


def cached_source_health(published, *, now):
    """Small cache-only diagnostic; never returns values, credentials or decisions."""
    from app.schemas.evidence import ResearchSourceHealthItem, ResearchSourceHealthResponse
    ledger = source_evidence_ledger(published, now=now)
    originals = _sources(published)
    sources = []
    for item in ledger["items"]:
        original = next(row for row in originals if row.get("source") == item["source"])
        url = original.get("documentation_url", original.get("source_url"))
        try:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                url = None
            elif any(any(term in key.casefold() for term in ("key", "token", "secret", "password", "userid", "signature", "credential")) for key, _ in parse_qsl(parsed.query)):
                url = parsed._replace(query="", fragment="").geturl()
        except (TypeError, ValueError):
            url = None
        try:
            retrieved = _stamp(item["retrieved_at_utc"])
        except (TypeError, ValueError):
            retrieved = None
        try:
            next_attempt = _stamp(original.get("next_attempt_utc", original.get("next_attempt_at_utc")))
        except (TypeError, ValueError):
            next_attempt = None
        sources.append(ResearchSourceHealthItem(**{**item, "retrieved_at_utc": retrieved, "next_attempt_at_utc": next_attempt, "source_url": url,
            "state": item["state"] if item["state"] in {"READY", "DELAYED", "UNAVAILABLE", "NOT_CONFIGURED"} else "UNAVAILABLE"}))
    return ResearchSourceHealthResponse(observed_at_utc=now, sources=sources, ready_sources=sum(row.state == "READY" for row in sources))
