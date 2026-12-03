from __future__ import annotations

from datetime import UTC, datetime, timedelta
import hashlib
import json
import sqlite3
from secrets import compare_digest
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from app.market.timeframes import TIMEFRAME_NAMES
from app.config import settings
from app.services.cross_market import CrossMarketSymbols
from app.services.news_intelligence import build_news_intelligence
from app.services.signal_outcomes import enrich_signal_history, load_lifetime_followups
from app.schemas.news import NewsIntelligenceResponse
from app.schemas.evidence import ResearchSourceHealthResponse
from app.schemas.market import (
    AnalysisResponse,
    BacktestHistoryResponse,
    BacktestResponse,
    CandlesResponse,
    DataStatus,
    EventsResponse,
    JournalEvaluation,
    KillSwitchPayload,
    KronosForecastsResponse,
    KronosStatusResponse,
    LiveResearchWatchResponse,
    MarketAnalysisResponse,
    OperationsStatus,
    PipelineControlPayload,
    ResearchModelsResponse,
    ResearchResponse,
    SettingsPayload,
    SignalHistoryEntry,
    SignalHistoryResponse,
    SignalLifetimeResponse,
    SignalJournalResponse,
    SourceCapabilitiesResponse,
    StrategyJournalEvent,
    StrategyJournalResponse,
    StrategySetting,
    StrategySettingPayload,
    StrategySettingsResponse,
    SymbolsResponse,
    ValidationSummary,
    WalkForwardResponse,
)
from app.storage.database import (
    read_operations_status,
    read_recent_backtest_runs,
    read_recent_evaluations,
    read_recent_model_versions,
    read_recent_strategy_journal_events,
    read_recent_signal_history,
    read_settings,
    read_strategy_settings,
    read_validation_summary,
    record_signal_history,
    write_operation_control,
    write_settings,
    write_strategy_setting,
)

from app.schemas.market import MarketScanResponse


router = APIRouter(prefix="/api")


def service(request: Request):
    return request.app.state.live_service


def require_operator_token(x_pyon_operator_token: str | None = Header(default=None)) -> None:
    """Control mutations require an explicitly configured local operator secret."""
    if not settings.operator_token or not x_pyon_operator_token or len(x_pyon_operator_token) > 256 or not compare_digest(settings.operator_token.encode("utf-8"), x_pyon_operator_token.encode("utf-8")):
        raise HTTPException(status_code=403, detail={"reason_codes": ["OPERATOR_TOKEN_REQUIRED"], "message": "Enter the local operator token in Sources & rules (or startup setup) before saving settings, reviews or running experiments. If not configured, run scripts/configure-research-access.py locally and restart. This is not your broker password."})


@router.get("/health")
async def health(request: Request):
    live = service(request)
    quote_snapshot = getattr(live, "latest_quote", None)
    now = datetime.now(UTC)
    status = quote_snapshot.data_status.value if quote_snapshot else "UNAVAILABLE"
    if quote_snapshot and status == "LIVE":
        from app.market.freshness import data_status_for_tick
        source_status, _ = data_status_for_tick(quote_snapshot.source_timestamp_utc, now=now)
        observed_status, _ = data_status_for_tick(quote_snapshot.observed_at_utc, now=now)
        if source_status != DataStatus.LIVE or observed_status != DataStatus.LIVE:
            status = "STALE"
    return {
        "source": "PYONTRADING2", "source_timestamp_utc": quote_snapshot.source_timestamp_utc if quote_snapshot else None,
        "observed_at_utc": now, "data_status": status,
        "reason_codes": ["HEALTH_USES_CACHED_QUOTE"], "ready": True, "readiness_scope": "HTTP_SERVICE",
        "mt5_terminal_connected": None,
        "market_data_status": status,
        "market_data_live": status == "LIVE",
        "market_data_source_timestamp_utc": quote_snapshot.source_timestamp_utc if quote_snapshot else None,
        "market_data_reason_codes": quote_snapshot.reason_codes if quote_snapshot else ["QUOTE_NOT_YET_AVAILABLE"],
    }


@router.get("/connection")
def connection(request: Request):
    live = service(request)
    return live.adapter.connection(live.configured_symbol)




@router.get("/symbols", response_model=SymbolsResponse)
def symbols(request: Request):
    """Expose only exact broker-discovered XAUUSD aliases; no alias guessing."""
    live = service(request)
    current = live.adapter.connection(live.configured_symbol)
    return SymbolsResponse(
        observed_at_utc=datetime.now(UTC),
        source_timestamp_utc=current.source_timestamp_utc,
        data_status=current.data_status,
        reason_codes=current.reason_codes,
        configured_symbol=live.configured_symbol,
        symbols=current.gold_symbols,
    )


@router.get("/quote")
def quote(request: Request, symbol: str | None = Query(default=None, pattern=r"^[A-Za-z0-9._-]{1,32}$")):
    live = service(request)
    if symbol and live.configured_symbol and symbol != live.configured_symbol:
        raise HTTPException(status_code=409, detail={"reason_codes": ["SYMBOL_NOT_CONFIGURED"]})
    return live.adapter.quote(symbol or live.configured_symbol)


@router.get("/market/scan", response_model=MarketScanResponse)
def market_scan(request: Request, symbols: str | None = Query(default=None, max_length=264, pattern=r"^[A-Za-z0-9._,-]+$")):
    try:
        return request.app.state.market_scanner.snapshot(
            symbols.split(",") if symbols is not None else None,
            preferred_symbol=service(request).configured_symbol,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail={"reason_codes": [str(error)]}) from error


@router.get("/candles")
def candles(
    request: Request,
    symbol: str | None = Query(default=None, pattern=r"^[A-Za-z0-9._-]{1,32}$"),
    tf: str = Query(default="M5"),
    limit: int = Query(default=300, ge=2, le=2000),
):
    if tf not in TIMEFRAME_NAMES:
        raise HTTPException(status_code=422, detail={"reason_codes": ["UNSUPPORTED_TIMEFRAME"]})
    live = service(request)
    selected = symbol or live.configured_symbol
    status, reasons, values = live.adapter.candles(selected, tf, limit)
    observed = datetime.now(UTC)
    source = "MT5"
    if not values and selected and selected == live.configured_symbol and status != DataStatus.LIVE:
        # This fallback is presentation-only. The adapter and research pipeline
        # still require independently calibrated native MT5 data.
        try:
            current = live.adapter.connection(selected)
        except Exception:
            # Lost broker identity cannot authorize an archive substitution.
            current = None
        if current and current.terminal_connected and current.broker_server and current.data_status == DataStatus.LIVE:
            from app.services.chart_history import recorded_chart
            values = recorded_chart(request.app.state.database_path, broker=current.broker_server,
                                    symbol=selected, timeframe=tf, limit=limit, now=observed)
            if values:
                source = values[0].source if values[0].source.startswith("MT5_LOCAL_ARCHIVE") else "MT5_LOCAL_ARCHIVE"
                status = DataStatus.STALE
                reasons = [*reasons, "RECORDED_HISTORY_ONLY", "LIVE_PRICE_AND_SIGNALS_WITHHELD"]
                if source == "MT5_LOCAL_ARCHIVE_M5_AGGREGATE":
                    reasons.append("AGGREGATED_COMPLETED_M5_BARS")
    return CandlesResponse(
        source=source, source_timestamp_utc=values[-1].open_time_utc if values else None,
        observed_at_utc=observed, data_status=status, reason_codes=reasons,
        symbol=selected, timeframe=tf, candles=values,
    )


@router.get("/analysis")
def analysis(request: Request, symbol: str | None = Query(default=None, pattern=r"^[A-Za-z0-9._-]{1,32}$")):
    live = service(request)
    selected = symbol or live.configured_symbol
    research_snapshot = request.app.state.research_service.snapshot(selected, persist_evidence=False)
    quote_snapshot = live.adapter.quote(selected)
    quote_available = quote_snapshot.data_status == DataStatus.LIVE
    available = quote_available and research_snapshot.market_state != "DATA UNAVAILABLE"
    professional = research_snapshot.professional_analysis
    return AnalysisResponse(
        observed_at_utc=datetime.now(UTC), source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status, reason_codes=quote_snapshot.reason_codes or (["COMPLETED_CANDLE_RESEARCH_ONLY", "NO_ORDER_EXECUTION"] if available else ["QUOTE_NOT_LIVE"]),
        symbol=selected, market_state=research_snapshot.market_state if available else "DATA UNAVAILABLE",
        direction_context=(
            f"{research_snapshot.market_state.title()} research condition: completed-candle rules agree, but it remains a source-labelled research watch and not an order instruction."
            if research_snapshot.market_state in {"WATCH LONG", "WATCH SHORT"} else
            "Source-labelled completed-candle liquidity, volume-proxy, opening-range and risk research is available. No order instruction is produced."
            if available else "No verified quote or completed multi-strategy candle set is available."
        ),
        execution_gate=[
            {"label": "Broker quote", "state": "PASS" if quote_available else "BLOCK", "reason": "LIVE" if quote_available else quote_snapshot.data_status.value},
            {"label": "Completed-candle strategy research", "state": "PASS" if research_snapshot.analysis_timeframes else "BLOCK", "reason": "MULTI_TIMEFRAME_COMPLETED" if research_snapshot.analysis_timeframes else "HISTORY_INSUFFICIENT"},
            {"label": "Independent risk review", "state": "PASS" if professional and professional.risk_engine.state == "REVIEW_REQUIRED" else "BLOCK", "reason": professional.risk_engine.state if professional else "DATA_UNAVAILABLE"},
        ],
    )


@router.get("/signals", response_model=SignalJournalResponse)
def signals(request: Request):
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    return SignalJournalResponse(
        observed_at_utc=datetime.now(UTC),
        source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status,
        reason_codes=["DATA_ONLY_JOURNAL", "IMMUTABLE_COMPLETED_CANDLE_OBSERVATIONS", "NO_ORDER_EXECUTION"],
        evaluations=[JournalEvaluation(**item) for item in read_recent_evaluations(request.app.state.database_path)],
    )


@router.get("/signals/history", response_model=SignalHistoryResponse)
def signal_history(request: Request, limit: int = Query(default=50, ge=1, le=50),
                   offset: int = Query(default=0, ge=0, le=100_000)):
    """List frozen automatic research signals and user-requested review snapshots."""
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    connection = live.adapter.connection(live.configured_symbol)
    now = datetime.now(UTC)
    entries, summary = enrich_signal_history(request.app.state.database_path,
        symbol=live.configured_symbol, broker_server=connection.broker_server, now=now,
        limit=limit, offset=offset)
    return SignalHistoryResponse(
        observed_at_utc=now, source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status,
        broker_server=connection.broker_server, symbol=live.configured_symbol,
        reason_codes=["USER_REQUESTED_RESEARCH_HISTORY", "IMMUTABLE_EVIDENCE_PAYLOAD", "NO_ORDER_EXECUTION"],
        entries=[SignalHistoryEntry(**item) for item in entries], outcome_summary=summary,
    )


@router.get("/signals/{signal_id}/lifetime", response_model=SignalLifetimeResponse)
def signal_lifetime(signal_id: str, request: Request):
    """Read archived candle observations for one current-source signal on demand."""
    live = service(request)
    symbol = live.configured_symbol
    connection = live.adapter.connection(symbol)
    broker = connection.broker_server
    if not symbol or not broker or not signal_id or len(signal_id) > 128:
        raise HTTPException(status_code=404, detail="Signal unavailable for current source")
    entries = read_recent_signal_history(request.app.state.database_path, symbol=symbol, broker_server=broker,
                                         signal_id=signal_id, limit=1)
    if not entries or entries[0]["signal_kind"] != "AUTOMATIC":
        raise HTTPException(status_code=404, detail="Signal unavailable for current source")
    entry = entries[0]
    followups = load_lifetime_followups(request.app.state.database_path, entry, now=datetime.now(UTC))
    return SignalLifetimeResponse(signal_id=signal_id, broker_server=broker, symbol=symbol,
        provided_at_utc=entry["provided_at_utc"], case_context=entry.get("case_context"),
        review={"state": followups[0]["outcome"]["review_state"], "scheduled_at_utc": entry.get("expires_at_utc")},
        followups=followups)


@router.get("/strategy-journal", response_model=StrategyJournalResponse)
def strategy_journal(request: Request):
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    return StrategyJournalResponse(
        observed_at_utc=datetime.now(UTC), source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status,
        reason_codes=["APPEND_ONLY_STRATEGY_EVENTS", "RESEARCH_ONLY", "NO_ORDER_EXECUTION"],
        events=[StrategyJournalEvent(**item) for item in read_recent_strategy_journal_events(
            request.app.state.database_path, symbol=live.configured_symbol,
        )],
    )


@router.get("/events", response_model=EventsResponse)
def events(request: Request, scope: Literal["upcoming", "today"] = Query(default="upcoming")):
    return request.app.state.calendar_service.upcoming_usd_events(limit=8, today_only=scope == "today")


@router.get("/calendar", response_model=EventsResponse)
def calendar(request: Request, scope: Literal["upcoming", "today"] = Query(default="upcoming")):
    """Named calendar endpoint backed by the same source-aware event adapter."""
    return events(request, scope)


@router.get("/news/intelligence", response_model=NewsIntelligenceResponse)
def news_intelligence(request: Request):
    """Read-only derived research using the shared calendar cache and MT5 boundary."""
    live = service(request)
    as_of = datetime.now(UTC)
    symbol = live.configured_symbol
    try:
        calendar_snapshot = request.app.state.calendar_service.upcoming_usd_events(limit=16, include_recent=True)
    except Exception:
        calendar_snapshot = EventsResponse(observed_at_utc=datetime.now(UTC), data_status=DataStatus.SOURCE_ERROR,
                                          source_url="https://www.forexfactory.com/calendar", reason_codes=["CALENDAR_READ_FAILED"])
    status, values = DataStatus.NOT_CONFIGURED, []
    early_status, early_values = DataStatus.NOT_CONFIGURED, []
    broker, market_reasons = None, []
    generation = getattr(live, "_source_generation", None)
    if symbol and symbol.upper().startswith("XAUUSD"):
        try:
            before = live.adapter.connection(symbol)
            if before.terminal_connected and before.broker_server:
                broker = before.broker_server
        except Exception:
            pass
        if broker:
            # Reads fail independently; M1 is early evidence, not a replacement for M5.
            reaction_at = as_of
            needs_reaction = any(-timedelta(hours=6) <= item.event_time_utc-reaction_at <= timedelta(0)
                for item in [*calendar_snapshot.events, *calendar_snapshot.risk_events])
            if needs_reaction:
                try:
                    status, _, values = live.adapter.candles(symbol, "M5", 100)
                except Exception:
                    status = DataStatus.SOURCE_ERROR
                try:
                    early_status, _, early_values = live.adapter.candles(symbol, "M1", 400)
                except Exception:
                    early_status = DataStatus.SOURCE_ERROR
            try:
                after = live.adapter.connection(symbol)
                same = (after.terminal_connected and after.broker_server == broker and symbol == live.configured_symbol
                        and generation == getattr(live, "_source_generation", None))
            except Exception:
                same = False
            if not same:
                broker = None
                status, values, early_status, early_values = DataStatus.NOT_CONFIGURED, [], DataStatus.NOT_CONFIGURED, []
                market_reasons.append("NEWS_BROKER_SCOPE_CHANGED")
        else:
            market_reasons.append("NEWS_BROKER_SCOPE_UNVERIFIED")
    from app.adapters.mbos import ManufacturingOutlookAdapter
    from app.adapters.release_sources import DOLClaimsAdapter
    try:
        official = ManufacturingOutlookAdapter(request.app.state.database_path).snapshot()
    except Exception:
        official = {}
    try:
        claims = DOLClaimsAdapter(request.app.state.database_path).snapshot()
    except Exception:
        claims = {}
    from app.adapters.structured_releases import CensusConstructionAdapter, BEAGDPAdapter
    from app.adapters.bls_context import BLSMacroAdapter
    from app.adapters.census_demand import CensusDemandAdapter
    releases = {"DOL_WEEKLY_CLAIMS": claims}
    for provider in (CensusConstructionAdapter(request.app.state.database_path), BEAGDPAdapter(request.app.state.database_path, api_key=settings.bea_api_key),
                     BLSMacroAdapter(request.app.state.database_path), CensusDemandAdapter(request.app.state.database_path, program="MARTS"),
                     CensusDemandAdapter(request.app.state.database_path, program="M3ADV")) if hasattr(request.app.state, "database_path") else ():
        try:
            releases[provider.source] = provider.snapshot()
        except (OSError, sqlite3.Error, ValueError):
            market_reasons.append("STRUCTURED_RELEASE_CACHE_UNAVAILABLE")
    from app.storage.news_consensus import consensus_for
    try:
        consensus = [item for event in calendar_snapshot.events if (item := consensus_for(request.app.state.database_path, event=event, as_of=as_of))]
    except (AttributeError, OSError, sqlite3.Error):
        consensus = []
        market_reasons.append("PRE_RELEASE_CONSENSUS_ARCHIVE_UNAVAILABLE")
    context_series = {}
    context_service = getattr(request.app.state, "cross_market_service", None)
    if context_service and broker:
        from app.storage.database import read_completed_candles
        try:
            for role, context_symbol in context_service.symbols.entries()[:2]:
                if context_symbol:
                    context_series[role] = {"symbol": context_symbol, "candles": read_completed_candles(
                        request.app.state.database_path, broker_server=broker, symbol=context_symbol, timeframe="M1", limit=5000)}
        except (OSError, sqlite3.Error):
            context_series = {}
            market_reasons.append("SYNCHRONIZED_CONTEXT_ARCHIVE_UNAVAILABLE")
    from app.schemas.evidence import DocumentSourceSnapshot
    documents = []
    for source in getattr(request.app.state, "official_document_sources", []):
        try:
            documents.append(DocumentSourceSnapshot.model_validate(source.snapshot(now=as_of)).model_dump(mode="json"))
        except (OSError, sqlite3.Error, ValueError):
            documents.append(DocumentSourceSnapshot(source=source.source, source_url=source.source_url,
                state="UNAVAILABLE", reason_codes=["DOCUMENT_CACHE_UNAVAILABLE"]).model_dump(mode="json"))
    result = build_news_intelligence(calendar_snapshot, now=as_of, symbol=symbol, candle_status=status,
        candles=values, early_candle_status=early_status, early_candles=early_values, broker_server=broker,
        official_release_snapshot=official, official_release_snapshots=releases, consensus_vintages=consensus,
        context_series=context_series, official_documents=documents)
    result.reason_codes.extend(market_reasons)
    auction_source = getattr(request.app.state, "official_auction_service", None)
    if auction_source:
        from app.schemas.auction_evidence import AuctionContext
        try:
            result.auction_context = AuctionContext.model_validate(auction_source.snapshot(now=as_of))
        except (OSError, sqlite3.Error, ValueError):
            result.auction_context = AuctionContext(reason_codes=["AUCTION_CACHE_UNAVAILABLE"])
    return result


@router.get("/sources/capabilities", response_model=SourceCapabilitiesResponse)
def source_capabilities(request: Request):
    """On-demand setup checks; no provider credential is accepted or retained."""
    live = service(request)
    return request.app.state.source_setup_service.snapshot(live.configured_symbol)


@router.get("/sources/research-status", response_model=ResearchSourceHealthResponse)
def cached_research_source_status(request: Request):
    from app.analysis.source_evidence import cached_source_health
    now = datetime.now(UTC)
    try:
        return cached_source_health(request.app.state.research_service.public_macro.snapshot(), now=now)
    except (AttributeError, OSError, sqlite3.Error, TypeError, ValueError):
        return ResearchSourceHealthResponse(observed_at_utc=now, reason_codes=["SOURCE_HEALTH_CACHE_UNAVAILABLE"])


@router.get("/research", response_model=ResearchResponse)
def research(request: Request):
    live = service(request)
    # This screen refreshes frequently for source status, so it deliberately
    # reads the latest completed-candle research without manufacturing durable
    # evidence rows. The background pipeline owns persisted evidence.
    return request.app.state.research_service.snapshot(live.configured_symbol, persist_evidence=False)


@router.get("/research/live-watch", response_model=LiveResearchWatchResponse)
def live_research_watch(request: Request):
    """Automatic research-only watch; this route does not save a manual review or place orders."""
    live = service(request)
    return request.app.state.research_service.live_research_watch(live.configured_symbol)


@router.get("/research/pipeline")
def research_pipeline(request: Request):
    """Worker-process status and durable research records, separate from live market status."""
    return request.app.state.research_pipeline.status()


@router.get("/research/jobs")
def research_jobs(request: Request):
    """Expose the actual background-worker state and durable job counters."""
    return request.app.state.research_pipeline.status()


@router.post("/research/pipeline/control")
async def set_research_pipeline_control(
    payload: PipelineControlPayload,
    request: Request,
    _operator: None = Depends(require_operator_token),
):
    """Pause or resume background research only; this never arms broker orders."""
    pipeline = request.app.state.research_pipeline
    pipeline.set_enabled(payload.enabled)
    if power := getattr(request.app.state, "keep_awake", None):
        power.notify()
    return pipeline.status()


@router.get("/research/models", response_model=ResearchModelsResponse)
def research_models(request: Request, limit: int = Query(default=20, ge=1, le=100)):
    """Read the local review-only model/strategy registry, never model artifacts."""
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    return ResearchModelsResponse(
        observed_at_utc=datetime.now(UTC),
        source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status,
        reason_codes=["LOCAL_RESEARCH_REGISTRY", "MANUAL_PROMOTION_REQUIRED", "NO_ORDER_EXECUTION"],
        models=read_recent_model_versions(
            request.app.state.database_path, symbol=live.configured_symbol, limit=limit,
        ),
    )


@router.get("/research/strategies", response_model=StrategySettingsResponse)
def research_strategies(request: Request):
    """Return effective owner strategy choices for the configured symbol."""
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    stored = read_strategy_settings(request.app.state.database_path, symbol=live.configured_symbol)
    strategy_ids = ("STRUCTURE_ALIGNMENT", "MOMENTUM_ALIGNMENT", "RANGE_BREAKOUT")
    return StrategySettingsResponse(
        observed_at_utc=datetime.now(UTC),
        source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status,
        reason_codes=["LOCAL_OWNER_CONFIGURATION", "COMPLETED_CANDLE_RESEARCH_ONLY", "NO_ORDER_EXECUTION"],
        symbol=live.configured_symbol,
        controls_available=bool(settings.operator_token),
        settings=[
            StrategySetting(
                strategy_id=strategy_id,
                enabled=stored.get(strategy_id, {}).get("enabled", True),
                updated_at_utc=stored.get(strategy_id, {}).get("updated_at_utc"),
            )
            for strategy_id in strategy_ids
        ],
    )


@router.put("/research/strategies/{strategy_id}", response_model=StrategySettingsResponse)
def update_research_strategy(
    strategy_id: Literal["STRUCTURE_ALIGNMENT", "MOMENTUM_ALIGNMENT", "RANGE_BREAKOUT"],
    payload: StrategySettingPayload,
    request: Request,
    _operator: None = Depends(require_operator_token),
):
    """Persist an explicit local owner toggle; it cannot rewrite past evidence."""
    live = service(request)
    if not live.configured_symbol:
        raise HTTPException(status_code=409, detail={"reason_codes": ["SYMBOL_NOT_CONFIGURED"]})
    write_strategy_setting(
        request.app.state.database_path,
        symbol=live.configured_symbol,
        strategy_id=strategy_id,
        enabled=payload.enabled,
    )
    return research_strategies(request)


@router.get("/research/validation", response_model=ValidationSummary)
def research_validation(request: Request):
    live = service(request)
    return ValidationSummary(**read_validation_summary(request.app.state.database_path, symbol=live.configured_symbol))


@router.get("/research/operations", response_model=OperationsStatus)
def research_operations(request: Request):
    return OperationsStatus(**read_operations_status(request.app.state.database_path))


@router.post("/research/operations/kill-switch", response_model=OperationsStatus)
def set_paper_kill_switch(
    payload: KillSwitchPayload,
    request: Request,
    _operator: None = Depends(require_operator_token),
):
    write_operation_control(
        request.app.state.database_path,
        key="paper_kill_switch",
        value="true" if payload.enabled else "false",
        actor="LOCAL_OPERATOR",
        action="PAPER_KILL_SWITCH_UPDATED",
    )
    return OperationsStatus(**read_operations_status(request.app.state.database_path))


@router.get("/macro/official")
def official_macro(request: Request):
    """Official schedule provenance only; this endpoint never invents release values."""
    return {"sources": [item.model_dump(mode="json") for item in request.app.state.official_macro_service.snapshot()]}


@router.get("/kronos/status", response_model=KronosStatusResponse)
def kronos_status(request: Request):
    """Kronos remains absent until its upstream package and model weights are vetted."""
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    return KronosStatusResponse(
        observed_at_utc=datetime.now(UTC),
        source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=DataStatus.NOT_CONFIGURED,
        reason_codes=["OPTIONAL_EXPERIMENT_NOT_INSTALLED", "UPSTREAM_LICENSE_AND_WEIGHT_REVIEW_REQUIRED", "NO_SIGNAL_AUTHORITY"],
        reason="Kronos has not been installed or given model weights. Core research does not depend on it.",
    )


@router.get("/kronos/forecasts", response_model=KronosForecastsResponse)
def kronos_forecasts(request: Request):
    """Return an explicit empty state rather than manufactured forecast paths."""
    status = kronos_status(request)
    return KronosForecastsResponse(**status.model_dump(), forecasts=[])


@router.post("/research/analyze", response_model=MarketAnalysisResponse)
def analyze_research(request: Request, _operator: None = Depends(require_operator_token)):
    live = service(request)
    analysis = request.app.state.research_service.analyze_market(live.configured_symbol)
    payload = analysis.model_dump(mode="json")
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    record_signal_history(
        request.app.state.database_path,
        signal_id=uuid4().hex,
        provided_at_utc=analysis.observed_at_utc,
        symbol=analysis.symbol,
        source=analysis.source,
        source_timestamp_utc=analysis.source_timestamp_utc,
        data_status=analysis.data_status.value,
        analysis_mode=analysis.analysis_mode,
        decision=analysis.decision,
        market_context=analysis.market_context,
        summary=analysis.summary,
        event_risk_state=analysis.event_risk_state,
        paper_status=analysis.paper_trading.status if analysis.paper_trading else None,
        input_fingerprint=fingerprint,
        reason_codes=analysis.reason_codes,
        payload=payload,
    )
    return analysis


@router.post("/backtests/run", response_model=BacktestResponse)
def run_backtest(request: Request, _operator: None = Depends(require_operator_token)):
    live = service(request)
    return request.app.state.backtest_service.run(live.configured_symbol)


@router.post("/backtests/validate", response_model=WalkForwardResponse)
def validate_full_archive(request: Request, _operator: None = Depends(require_operator_token)):
    """Run review-only chronological validation on the active broker's archived M5 bars."""
    live = service(request)
    return request.app.state.backtest_service.start_archive_validation(live.configured_symbol)


@router.get("/backtests/validate/{job_id}", response_model=WalkForwardResponse)
def archive_validation_status(job_id: str, request: Request):
    """Poll a process-local, source-scoped validation job without restarting its calculation."""
    return request.app.state.backtest_service.archive_validation_status(service(request).configured_symbol, job_id)


@router.get("/backtests", response_model=BacktestHistoryResponse)
def backtest_history(request: Request):
    live = service(request)
    quote_snapshot = live.latest_quote or live.adapter.quote(live.configured_symbol)
    return BacktestHistoryResponse(
        observed_at_utc=datetime.now(UTC), source_timestamp_utc=quote_snapshot.source_timestamp_utc,
        data_status=quote_snapshot.data_status,
        reason_codes=["IMMUTABLE_RESEARCH_RUNS", "NO_ORDER_EXECUTION"],
        runs=read_recent_backtest_runs(request.app.state.database_path),
    )


@router.get("/settings")
def get_settings(request: Request):
    local = read_settings(request.app.state.database_path)
    def context_value(key: str, fallback: str | None) -> str | None:
        return (local[key] if key in local else fallback) or None

    return {
        "symbol": local.get("symbol"), "timezone": local.get("timezone", "Asia/Manila"),
        "max_risk_percent": float(local.get("max_risk_percent", "0.5")),
        "dxy_symbol": context_value("dxy_symbol", settings.dxy_symbol),
        "us10y_symbol": context_value("us10y_symbol", settings.us10y_symbol),
        "wti_symbol": context_value("wti_symbol", settings.wti_symbol),
        "volatility_symbol": context_value("volatility_symbol", settings.volatility_symbol),
    }


@router.put("/settings")
def update_settings(payload: SettingsPayload, request: Request, _operator: None = Depends(require_operator_token)):
    live = service(request)
    local = read_settings(request.app.state.database_path)
    selected_symbol = payload.symbol if payload.symbol is not None else live.configured_symbol
    if selected_symbol:
        connection = live.adapter.connection(live.configured_symbol)
        available = {item.name for item in connection.gold_symbols}
        if selected_symbol not in available:
            raise HTTPException(status_code=422, detail={"reason_codes": ["SYMBOL_NOT_DISCOVERED"], "message": "Choose an exact gold symbol discovered from the connected MT5 terminal."})
    context_fields = ("dxy_symbol", "us10y_symbol", "wti_symbol", "volatility_symbol")
    requested_context = {
        field: getattr(payload, field)
        for field in context_fields
        if field in payload.model_fields_set
    }
    for field, symbol in requested_context.items():
        if symbol is None:
            continue
        enabled, reasons = live.adapter.enable_context_symbol(symbol)
        if not enabled:
            raise HTTPException(status_code=422, detail={"reason_codes": reasons, "message": f"The exact {field} symbol was not available from this MT5 terminal."})
    values = {"timezone": payload.timezone, "max_risk_percent": str(payload.max_risk_percent)}
    if payload.symbol is not None:
        values["symbol"] = selected_symbol or ""
    for field, symbol in requested_context.items():
        values[field] = symbol or ""
    write_settings(request.app.state.database_path, values)
    live.set_configured_symbol(selected_symbol)
    configured_context = CrossMarketSymbols(
        dxy=(requested_context["dxy_symbol"] if "dxy_symbol" in requested_context else local.get("dxy_symbol") if "dxy_symbol" in local else settings.dxy_symbol) or None,
        us10y=(requested_context["us10y_symbol"] if "us10y_symbol" in requested_context else local.get("us10y_symbol") if "us10y_symbol" in local else settings.us10y_symbol) or None,
        wti=(requested_context["wti_symbol"] if "wti_symbol" in requested_context else local.get("wti_symbol") if "wti_symbol" in local else settings.wti_symbol) or None,
        volatility=(requested_context["volatility_symbol"] if "volatility_symbol" in requested_context else local.get("volatility_symbol") if "volatility_symbol" in local else settings.volatility_symbol) or None,
    )
    request.app.state.cross_market_service.set_symbols(configured_context)
    return {"saved": True, **get_settings(request), "symbol": selected_symbol}

