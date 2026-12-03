from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import routes
from app.schemas.market import ConnectionResponse, DataStatus, QuoteResponse, SymbolSummary
from app.services.cross_market import CrossMarketContextService, CrossMarketSymbols
from app.storage.database import read_settings, read_strategy_settings, write_settings


@pytest.mark.parametrize("strategy_id", ["STRUCTURE_ALIGNMENT", "MOMENTUM_ALIGNMENT", "RANGE_BREAKOUT"])
def test_rule_switch_is_authorized_persisted_and_returned_for_each_real_vote(tmp_path, monkeypatch, strategy_id):
    app = FastAPI()
    app.include_router(routes.router)
    app.state.database_path = tmp_path / "settings.db"
    app.state.live_service = SimpleNamespace(
        configured_symbol="XAUUSD", latest_quote=QuoteResponse(
            observed_at_utc=datetime.now(UTC), data_status=DataStatus.LIVE, symbol="XAUUSD",
        ),
    )
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    with TestClient(app) as client:
        assert client.get("/api/research/strategies").json()["controls_available"] is True
        endpoint = f"/api/research/strategies/{strategy_id}"
        assert client.put(endpoint, json={"enabled": False}).status_code == 403
        assert read_strategy_settings(app.state.database_path, symbol="XAUUSD") == {}
        changed = client.put(endpoint, json={"enabled": False}, headers={"X-Pyon-Operator-Token": "test-owner"})
        assert changed.status_code == 200
        assert next(item for item in changed.json()["settings"] if item["strategy_id"] == strategy_id)["enabled"] is False
        assert read_strategy_settings(app.state.database_path, symbol="XAUUSD")[strategy_id]["enabled"] is False
        assert "test-owner" not in changed.text
        monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token=None))
        assert client.get("/api/research/strategies").json()["controls_available"] is False


def test_exact_context_settings_validate_then_persist_and_update_the_shared_service(tmp_path, monkeypatch):
    class Adapter:
        def connection(self, symbol):
            return ConnectionResponse(
                observed_at_utc=datetime.now(UTC), data_status=DataStatus.LIVE,
                terminal_connected=True, configured_symbol=symbol,
                gold_symbols=[SymbolSummary(name="XAUUSD", visible=True)],
            )

        def enable_context_symbol(self, symbol):
            return (True, []) if symbol == "DXY.exact" else (False, ["CONTEXT_SYMBOL_NOT_DISCOVERED"])

    app = FastAPI()
    app.include_router(routes.router)
    app.state.database_path = tmp_path / "settings.db"
    live = SimpleNamespace(adapter=Adapter(), configured_symbol="XAUUSD")
    live.set_configured_symbol = lambda value: setattr(live, "configured_symbol", value)
    app.state.live_service = live
    app.state.cross_market_service = CrossMarketContextService(live.adapter, CrossMarketSymbols())
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner", dxy_symbol=None, us10y_symbol=None, wti_symbol=None, volatility_symbol=None))
    write_settings(app.state.database_path, {"symbol": "XAUUSD"})
    with TestClient(app) as client:
        client.headers["X-Pyon-Operator-Token"] = "test-owner"
        invalid = client.put("/api/settings", json={"dxy_symbol": "made-up-alias"})
        assert invalid.status_code == 422
        assert "dxy_symbol" not in read_settings(app.state.database_path)
        assert app.state.cross_market_service.symbols.dxy is None
        saved = client.put("/api/settings", json={"dxy_symbol": "DXY.exact"})
        assert saved.status_code == 200
        assert saved.json()["dxy_symbol"] == "DXY.exact"
        assert read_settings(app.state.database_path)["dxy_symbol"] == "DXY.exact"
        assert app.state.cross_market_service.symbols.dxy == "DXY.exact"
        cleared = client.put("/api/settings", json={"dxy_symbol": None})
        assert cleared.status_code == 200
        assert cleared.json()["dxy_symbol"] is None
        assert app.state.cross_market_service.symbols.dxy is None
