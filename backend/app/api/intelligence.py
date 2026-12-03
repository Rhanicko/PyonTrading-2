from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.api.routes import require_operator_token
from app.services.intelligence import POLICY_VERSION
from app.services.intelligence_lab import summarize_decisions, summarize_monitoring, summarize_source_use, verify_replay
from app.storage.intelligence import freeze_forward_window, read_decisions, read_replay_record, read_forward_windows, record_experiment
from app.storage.intelligence import read_events

router = APIRouter(prefix="/api/research/intelligence", tags=["research-intelligence"])


def shadow_service(request):
    from app.services.shadow_research import ShadowValidationService
    if not hasattr(request.app.state, "shadow_validation"):
        request.app.state.shadow_validation = ShadowValidationService(request.app.state.database_path)
    return request.app.state.shadow_validation


class ShadowValidationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    sample_limit: int = Field(default=5000, ge=1, le=5000, strict=True)
    extra_cost_points: float = Field(default=10, ge=0, le=10000)


class ArchiveReplayPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    limit: int = Field(default=250, ge=1, le=1000, strict=True)
    extra_cost_points: float = Field(default=10, ge=0, le=10000)


@router.post("/archive-replay", status_code=202)
def archive_replay(payload: ArchiveReplayPayload, request: Request, _operator: None = Depends(require_operator_token)):
    _, broker, symbol = scope(request)
    if not broker or not symbol:
        raise HTTPException(status_code=409, detail="BROKER_SCOPE_REQUIRED")
    try:
        result = shadow_service(request).start_archive_job(broker, symbol, limit=payload.limit, extra_cost_points=payload.extra_cost_points)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if scope(request)[1:] != (broker, symbol):
        raise HTTPException(status_code=409, detail="BROKER_SOURCE_CHANGED_REFRESH_CONNECTION")
    return result


@router.get("/archive-replay/{job_id}")
def archive_replay_status(request: Request, job_id: str = Path(pattern=r"^[0-9a-f-]{36}$")):
    _, broker, symbol = scope(request)
    result = shadow_service(request).archive_job_status(job_id, broker, symbol)
    if scope(request)[1:] != (broker, symbol):
        raise HTTPException(status_code=409, detail="BROKER_SOURCE_CHANGED_REFRESH_CONNECTION")
    if result is None:
        raise HTTPException(status_code=404, detail="ARCHIVE_REPLAY_JOB_NOT_FOUND_FOR_SOURCE")
    return result


@router.get("/shadow-validation")
def shadow_snapshot(request: Request):
    _, broker, symbol = scope(request)
    from app.api.routes import settings
    return {**shadow_service(request).snapshot(broker, symbol), "operator_configured": bool(settings.operator_token)}


@router.post("/shadow-validation")
def shadow_run(payload: ShadowValidationPayload, request: Request, _operator: None = Depends(require_operator_token)):
    _, broker, symbol = scope(request)
    if not broker or not symbol:
        raise HTTPException(status_code=409, detail="BROKER_SCOPE_REQUIRED")
    try:
        result = shadow_service(request).run(broker, symbol, sample_limit=payload.sample_limit, extra_cost_points=payload.extra_cost_points)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if scope(request)[1:] != (broker, symbol):
        raise HTTPException(status_code=409, detail="BROKER_SOURCE_CHANGED_REFRESH_CONNECTION")
    return result


def scope(request: Request):
    live = request.app.state.live_service
    symbol = live.configured_symbol
    broker = live.adapter.connection(symbol).broker_server if symbol else None
    return request.app.state.database_path, broker, symbol


@router.get("")
def intelligence(request: Request, limit: int = Query(default=500, ge=1, le=1000)):
    database, broker, symbol = scope(request)
    rows = read_decisions(database, broker=broker, symbol=symbol, limit=limit)
    latest = rows[0] if rows else None
    return {
        "observed_at_utc": datetime.now(UTC), "broker_server": broker, "symbol": symbol,
        "policy_version": POLICY_VERSION, "sample_limit": limit,
        "latest_record_id": latest["record_id"] if latest else None,
        "latest_decision_id": latest["response"]["decision_trace"]["decision_id"] if latest else None,
        "decision_as_of_utc": latest["observed_at_utc"] if latest else None,
        "funnel": summarize_decisions(rows),
        "monitoring": summarize_monitoring(rows, now=datetime.now(UTC)),
        "source_usage": summarize_source_use(rows),
        "probability": {"state": "NOT_ESTABLISHED", "value": None, "basis": "INDEPENDENT_FORECAST_LABELS_REQUIRED"},
        "source_contracts": source_contracts(latest["response"] if latest else None),
        "forward_windows": read_forward_windows(database, broker=broker, symbol=symbol) if broker and symbol else [],
    }


def source_contracts(response: dict | None) -> list[dict]:
    """Capabilities describe recorded evidence, never the current availability of an unfetched feed."""
    response = response or {}
    sources = [{"source": "BROKER_CANDLES", "kind": "BROKER_PRICE", "cadence": "COMPLETED_BAR", "state": response.get("data_status", "NOT_OBSERVED"), "purpose": "CORE_RESEARCH"}]
    for item in response.get("official_macro_sources", []):
        sources.append({"source": item["provider"], "kind": "RELEASE_SCHEDULE", "cadence": "SCHEDULE_REFRESH", "state": item["data_status"], "url": item.get("source_url"), "purpose": "EVENT_RISK_NOT_ACTUALS_OR_CONSENSUS"})
    for item in response.get("cross_market", []):
        sources.append({"source": item["key"], "kind": "BROKER_CONTEXT", "cadence": "BROKER_OBSERVATION", "state": item["data_status"], "purpose": "CONTEXT_NOT_CAUSAL_PROOF"})
    published = response.get("published_macro")
    if published:
        sources.append(reference_contract(published, cadence="MONTHLY_PUBLISHED", purpose="PUBLISHED_CPI_NOT_RELEASE_TIME_TRIGGER"))
        sources.extend(reference_contract(item) for item in published.get("reference_sources", []))
        for item in published.get("document_sources", []):
            sources.append({"source": item["source"], "kind": "OFFICIAL_DOCUMENT", "cadence": "15_MINUTE_FEED_6_HOUR_SELECTED_TEXT",
                "state": item["state"], "url": item["source_url"], "retrieved_at_utc": item.get("retrieved_at_utc"),
                "purpose": "DOCUMENT_ATTENTION_NOT_NUMERIC_ACTUAL_OR_SIGNAL", "observation_series_total": 0, "latest_observations": []})
        auction = published.get("auction_context")
        if auction:
            sources.append({"source": auction["source"], "kind": "OFFICIAL_AUCTION_CONTEXT", "cadence": "15_MINUTE_CACHE_DATE_PRECISION",
                "state": auction["state"], "url": auction["source_url"], "retrieved_at_utc": auction.get("retrieved_at_utc"),
                "purpose": "ANNOUNCED_OR_PUBLISHED_RESULT_NOT_A_TAIL_OR_SIGNAL", "observation_series_total": 0, "latest_observations": []})
        ledger = {item["source"]: item for item in (published.get("evidence_ledger") or {}).get("items", [])}
        for contract in sources:
            if contract["source"] in ledger:
                contract.update({key: ledger[contract["source"]][key] for key in ("upstream_origin", "allowed_horizon", "consumer_ids", "signal_authority")})
    recorded_sources = {item["source"] for item in sources}
    for source, kind, cadence, url in (
        ("US_TREASURY_REAL_YIELDS", "DAILY_REAL_YIELD_NOT_BROKER_PRICE", "DAILY_BUSINESS_DAYS", "https://home.treasury.gov/treasury-daily-interest-rate-xml-feed"),
        ("CFTC_COT", "FUTURES_POSITIONING_NOT_LIVE_FLOW", "WEEKLY_LAGGED", "https://www.cftc.gov/MarketReports/CommitmentsofTraders/index.htm"),
        ("FED_H10_BROAD_DOLLAR", "BROAD_TRADE_WEIGHTED_USD_NOT_DXY_OR_LIVE_FX", "DAILY_OBSERVATIONS_WEEKLY_PUBLICATION", "https://www.federalreserve.gov/releases/h10/summary/jrxwtfb_nb.htm"),
    ):
        if source not in recorded_sources:
            sources.append({"source": source, "kind": kind, "cadence": cadence, "state": "NOT_OBSERVED", "url": url, "purpose": "SHADOW_CONTEXT_ONLY_NO_VOTES_OR_CONFIDENCE"})
    if "FRED_ALFRED" not in recorded_sources:
        sources.append({"source": "FRED_ALFRED", "kind": "POINT_IN_TIME_MACRO", "cadence": "SERIES_DEPENDENT_NOT_TICK", "state": "NOT_OBSERVED", "url": "https://fred.stlouisfed.org/docs/api/fred/realtime_period.html", "purpose": "OPTIONAL_SERVER_SIDE_KEY_REQUIRED"})
    if "CENSUS_RESIDENTIAL_CONSTRUCTION" not in recorded_sources:
        sources.append({"source": "CENSUS_RESIDENTIAL_CONSTRUCTION", "kind": "OFFICIAL_MONTHLY_BULK_REFERENCE", "cadence": "MONTHLY", "state": "NOT_OBSERVED", "url": "https://www.census.gov/econ_datasets/", "purpose": "FREE_BULK_NO_KEY_NOT_RELEASE_WIRE"})
    if "BEA_NIPA_GDP" not in recorded_sources:
        sources.append({"source": "BEA_NIPA_GDP", "kind": "STRUCTURED_CURRENT_FILE_GDP", "cadence": "QUARTERLY_REVISED", "state": "NOT_OBSERVED", "url": "https://apps.bea.gov/API/docs/index.htm", "purpose": "OPTIONAL_SERVER_SIDE_KEY_REQUIRED_NOT_ORIGINAL_RELEASE_VINTAGE"})
    sources.extend([
        {"source": "CME_GC", "kind": "FUTURES_NOT_BROKER_XAUUSD", "cadence": "ENTITLEMENT_DEPENDENT", "state": "NOT_CONNECTED", "url": "https://www.cmegroup.com/market-data/real-time-futures-and-options-data-api.html", "purpose": "LICENSED_FEED_REQUIRED"},
    ])
    return sources


def reference_contract(item: dict, *, cadence: str | None = None, purpose: str = "SHADOW_CONTEXT_ONLY_NO_VOTES_OR_CONFIDENCE") -> dict:
    latest = {}
    for observation in item.get("observations", []):
        series = observation["series_id"]
        if series not in latest or observation["period"] > latest[series]["period"]:
            latest[series] = observation
    return {"source": item["source"], "kind": item["kind"], "cadence": cadence or item["cadence"], "state": item["state"],
            "url": item.get("documentation_url") or item.get("source_url"), "purpose": purpose,
            "retrieved_at_utc": item.get("retrieved_at_utc"), "period_age_days": item.get("period_age_days"),
            "reason_codes": item.get("reason_codes", []), "observation_series_total": len(latest),
            "latest_observations": sorted(latest.values(), key=lambda value: value["period"], reverse=True)[:12]}


@router.get("/replay/{record_id}")
def replay(request: Request, record_id: str = Path(pattern=r"^[a-f0-9]{64}$")):
    database, broker, symbol = scope(request)
    row = read_replay_record(database, broker=broker or "", symbol=symbol or "", record_id=record_id)
    if row is None:
        raise HTTPException(status_code=404, detail="BROKER_SCOPED_REPLAY_INPUTS_UNAVAILABLE")
    return verify_replay(row)


@router.get("/events")
def events(request: Request, after_id: int = Query(default=0, ge=0), limit: int = Query(default=100, ge=1, le=100)):
    database, broker, symbol = scope(request)
    rows = read_events(database, broker=broker or "", symbol=symbol or "", after_id=after_id, limit=limit)
    return {"broker_server": broker, "symbol": symbol, "events": rows, "next_cursor": rows[-1]["event_id"] if rows else after_id}


class ForwardWindowPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    start_utc: datetime
    end_utc: datetime


@router.post("/forward-window")
def forward_window(payload: ForwardWindowPayload, request: Request, _operator: None = Depends(require_operator_token)):
    database, broker, symbol = scope(request)
    try:
        return freeze_forward_window(database, broker=broker or "", symbol=symbol or "", start=payload.start_utc, end=payload.end_utc, now=datetime.now(UTC))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@router.post("/horizons")
def horizons(request: Request, _operator: None = Depends(require_operator_token)):
    from app.analysis.intelligence_validation import evaluate_horizons
    from app.storage.database import read_completed_candles
    database, broker, symbol = scope(request)
    if not broker or not symbol:
        raise HTTPException(status_code=409, detail="BROKER_SCOPE_REQUIRED")
    now = datetime.now(UTC)
    rows = read_decisions(database, broker=broker, symbol=symbol, limit=100, include_inputs=True)
    windows = read_forward_windows(database, broker=broker, symbol=symbol)
    # Never expose reserved-period outcomes before the pre-registered period ends.
    protected = [window for window in windows if now < datetime.fromisoformat(window["end_utc"])]
    rows = [row for row in rows if not any(datetime.fromisoformat(row["observed_at_utc"]) >= datetime.fromisoformat(window["start_utc"]) for window in protected)]
    candles = read_completed_candles(database, broker_server=broker, symbol=symbol, timeframe="M5", limit=50000)
    result = {"state": "REVIEW_REQUIRED" if rows else "INSUFFICIENT_DATA", "broker_server": broker, "symbol": symbol,
              "policy_version": POLICY_VERSION, "sample_limit": 100, "decisions": len(rows),
              "record_ids": [row["record_id"] for row in rows], "horizons": evaluate_horizons(rows, candles, now=now),
              "reserved_periods_withheld": len(protected), "promotion": "NOT_APPROVED", "costs_state": "INCOMPLETE"}
    result["experiment_id"] = record_experiment(database, broker=broker, symbol=symbol, kind="RECORDED_POLICY_HORIZONS", payload=result)
    return result


class ForecastObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    probability: float = Field(ge=0, le=1)
    outcome: int = Field(ge=0, le=1, strict=True)
    trained_until: AwareDatetime
    predicted_at: AwareDatetime
    resolved_at: AwareDatetime


class PolicyAuditPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    extra_cost_points: float = Field(default=10, ge=0, le=10000)


@router.post("/policy-audit")
def policy_audit(payload: PolicyAuditPayload, request: Request, _operator: None = Depends(require_operator_token)):
    from app.analysis.policy_audit import evaluate_policy
    from app.storage.database import read_completed_candles
    database, broker, symbol = scope(request)
    if not broker or not symbol:
        raise HTTPException(status_code=409, detail="BROKER_SCOPE_REQUIRED")
    rows = read_decisions(database, broker=broker, symbol=symbol, limit=100, include_inputs=True)
    windows = read_forward_windows(database, broker=broker, symbol=symbol)
    candles = read_completed_candles(database, broker_server=broker, symbol=symbol, timeframe="M1", limit=50000)
    result = evaluate_policy(rows, candles, now=datetime.now(UTC), windows=windows, extra_cost_points=payload.extra_cost_points)
    result.update(broker_server=broker, symbol=symbol, policy_version=POLICY_VERSION, sample_limit=100)
    result["experiment_id"] = record_experiment(database, broker=broker, symbol=symbol, kind="FULL_POLICY_SHADOW_AUDIT", payload=result)
    return result


class ProbabilityAuditPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    observations: list[ForecastObservation] = Field(min_length=1, max_length=5000)


@router.post("/probability-audit")
def probability_audit(payload: ProbabilityAuditPayload, request: Request, _operator: None = Depends(require_operator_token)):
    from app.analysis.intelligence_validation import probability_report
    database, broker, symbol = scope(request)
    if not broker or not symbol:
        raise HTTPException(status_code=409, detail="BROKER_SCOPE_REQUIRED")
    try:
        result = probability_report([item.model_dump() for item in payload.observations], as_of=datetime.now(UTC))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    result["provenance"] = "OWNER_SUPPLIED_FORECASTS_NOT_VERIFIED_LIVE_PREDICTIONS"
    result["experiment_id"] = record_experiment(database, broker=broker, symbol=symbol, kind="PROBABILITY_AUDIT", payload={"report": result, "observations": [item.model_dump(mode="json") for item in payload.observations]})
    return result
