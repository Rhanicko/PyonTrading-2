from __future__ import annotations

from contextlib import asynccontextmanager
import asyncio
import logging
from urllib.parse import urlsplit
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.adapters.mt5 import MT5Adapter
from app.adapters.calendar import ForexFactoryCalendarAdapter
from app.adapters.official_macro import OfficialMacroScheduleAdapter
from app.adapters.public_macro import PublicMacroAdapter
from app.adapters.official_context import OfficialContextAdapter, TreasuryRealYieldAdapter, CFTCPositioningAdapter
from app.adapters.fed_dollar import FedBroadDollarAdapter
from app.adapters.fed_communications import FedCommunicationsAdapter
from app.adapters.fed_documents import FedDocumentReader
from app.adapters.nyfed_rates import NYFedRateAdapter
from app.adapters.bls_context import BLSMacroAdapter
from app.adapters.census_demand import CensusDemandAdapter
from app.adapters.treasury_auctions import TreasuryAuctionAdapter
from app.adapters.eia_context import EIAStocksAdapter
from app.adapters.cleveland_nowcast import ClevelandFedInflationNowcastAdapter
from app.api.routes import router
from app.api.intelligence import router as intelligence_router
from app.api.power import router as power_router
from app.services.keep_awake import KeepAwakeService
from app.config import PROJECT_ROOT, settings
from app.services.live import LiveService
from app.services.backtest import BacktestCoordinator
from app.services.research import ResearchCoordinator
from app.services.pipeline import ResearchPipeline
from app.adapters.mbos import ManufacturingOutlookAdapter
from app.adapters.release_sources import DOLClaimsAdapter, BEAReleaseAdapter, FredVintageAdapter
from app.adapters.structured_releases import CensusConstructionAdapter, BEAGDPAdapter
from app.services.cross_market import CrossMarketContextService, CrossMarketSymbols
from app.services.source_setup import SourceSetupService
from app.services.scanner import MarketScanner
from app.services.shadow_research import ShadowValidationService
from app.storage.database import initialize_database, read_settings
from app.observability import TraceMiddleware, router as observability_router


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database(settings.database_path)
    stored = read_settings(settings.database_path)
    app.state.database_path = settings.database_path
    app.state.shadow_validation = ShadowValidationService(settings.database_path)
    adapter = MT5Adapter()
    launch_started, launch_status = adapter.start_terminal_at_startup()
    app.state.mt5_startup = {"launch_started": launch_started, "status": launch_status}
    if launch_started:
        logger.info("MT5 terminal launch requested at PyonTrading startup")
    elif launch_status not in {"MT5_TERMINAL_ALREADY_RUNNING", "MT5_AUTO_START_UNAVAILABLE"}:
        logger.warning("MT5 terminal was not started at PyonTrading startup: %s", launch_status)
    app.state.live_service = LiveService(adapter, stored.get("symbol") or settings.symbol, settings.database_path)
    app.state.market_scanner = MarketScanner(adapter)
    app.state.calendar_service = ForexFactoryCalendarAdapter(settings.calendar_url, settings.calendar_ttl_seconds, settings.database_path)
    app.state.official_macro_service = OfficialMacroScheduleAdapter(ttl_seconds=settings.official_macro_ttl_seconds)
    app.state.cross_market_service = CrossMarketContextService(
        app.state.live_service.adapter,
        CrossMarketSymbols(
            dxy=stored["dxy_symbol"] if "dxy_symbol" in stored else settings.dxy_symbol,
            us10y=stored["us10y_symbol"] if "us10y_symbol" in stored else settings.us10y_symbol,
            wti=stored["wti_symbol"] if "wti_symbol" in stored else settings.wti_symbol,
            volatility=stored["volatility_symbol"] if "volatility_symbol" in stored else settings.volatility_symbol,
        ),
        database_path=settings.database_path,
    )
    app.state.official_document_reader = FedDocumentReader(settings.database_path)
    app.state.official_auction_service = TreasuryAuctionAdapter(settings.database_path)
    app.state.official_document_sources = [FedCommunicationsAdapter(settings.database_path, feed=feed, articles=app.state.official_document_reader)
                                           for feed in ("monetary", "speeches")]
    app.state.research_service = ResearchCoordinator(
        app.state.live_service.adapter, app.state.calendar_service, settings.database_path,
        app.state.official_macro_service, app.state.cross_market_service,
        OfficialContextAdapter(PublicMacroAdapter(settings.database_path), [
            TreasuryRealYieldAdapter(settings.database_path), FedBroadDollarAdapter(settings.database_path), CFTCPositioningAdapter(settings.database_path), ManufacturingOutlookAdapter(settings.database_path),
            DOLClaimsAdapter(settings.database_path), BEAReleaseAdapter(settings.database_path),
            FredVintageAdapter(settings.database_path, api_key=settings.fred_api_key),
            CensusConstructionAdapter(settings.database_path), BEAGDPAdapter(settings.database_path, api_key=settings.bea_api_key),
            NYFedRateAdapter(settings.database_path, rate="SOFR"), NYFedRateAdapter(settings.database_path, rate="EFFR"),
            BLSMacroAdapter(settings.database_path), CensusDemandAdapter(settings.database_path, program="MARTS"),
            CensusDemandAdapter(settings.database_path, program="M3ADV"),
            EIAStocksAdapter(settings.database_path),
            ClevelandFedInflationNowcastAdapter(settings.database_path),
        ], documents=app.state.official_document_sources, auctions=app.state.official_auction_service),
    )
    app.state.source_setup_service = SourceSetupService(
        app.state.live_service.adapter, app.state.calendar_service, settings.database_path,
        app.state.cross_market_service,
    )
    app.state.backtest_service = BacktestCoordinator(app.state.live_service.adapter, settings.database_path)
    app.state.research_pipeline = ResearchPipeline(
        app.state.live_service.adapter,
        app.state.calendar_service,
        app.state.research_service,
        settings.database_path,
        lambda: app.state.live_service.configured_symbol,
        app.state.official_macro_service,
        shadow_validation=app.state.shadow_validation,
    )
    app.state.live_service.on_completed_bar = app.state.research_pipeline.notify_completed_bar
    loop = asyncio.get_running_loop()
    app.state.research_pipeline.on_review = lambda payload: loop.call_soon_threadsafe(
        lambda: asyncio.create_task(app.state.live_service.broadcast("research_reviewed", payload)),
    )
    await app.state.live_service.start()
    await app.state.research_pipeline.start()
    app.state.keep_awake = KeepAwakeService(settings.database_path, lambda: app.state.research_pipeline.status()["state"] == "RUNNING")
    app.state.keep_awake.start()
    try:
        yield
    finally:
        app.state.shadow_validation.close()
        try:
            await asyncio.to_thread(app.state.keep_awake.stop)
        finally:
            try:
                await app.state.research_pipeline.stop()
            finally:
                await app.state.live_service.stop()


app = FastAPI(title="PyonTrading 2", version="0.1.0", lifespan=lifespan)
app.include_router(router)
app.include_router(intelligence_router)
app.include_router(power_router)
app.include_router(observability_router)
app.add_middleware(TraceMiddleware)


@app.middleware("http")
async def prevent_api_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response


@app.websocket("/ws/live")
async def live_socket(websocket: WebSocket):
    # Browsers send Origin even for localhost; without this check any website
    # can subscribe to the user's local research stream. Native clients may
    # omit Origin, but a browser origin must match this loopback service.
    origin = websocket.headers.get("origin")
    if origin:
        scheme = "https" if websocket.url.scheme == "wss" else "http"
        expected = f"{scheme}://{websocket.headers.get('host', '')}"
        try:
            allowed = origin.lower() == expected.lower() and urlsplit(origin).hostname in {"localhost", "127.0.0.1", "::1"}
        except ValueError:
            allowed = False
        if not allowed:
            await websocket.close(code=1008)
            return
    live = websocket.app.state.live_service
    await live.register(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        live.unregister(websocket)

if settings.frontend_dist.exists():
    app.mount("/assets", StaticFiles(directory=settings.frontend_dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        index = settings.frontend_dist / "index.html"
        return FileResponse(index)
else:
    @app.get("/", include_in_schema=False)
    async def missing_frontend():
        return {"message": "Frontend assets are not built. Run .\\setup.ps1 from the project root.", "project_root": str(PROJECT_ROOT)}

