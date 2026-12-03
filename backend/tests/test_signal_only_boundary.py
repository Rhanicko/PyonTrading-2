from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import routes


@pytest.mark.parametrize("path", [
    "/api/hfm/demo/status", "/api/hfm/account/status", "/api/hfm/account/financials",
])
def test_signal_provider_does_not_expose_broker_account_workflows(path):
    app = FastAPI()
    app.include_router(routes.router)
    snapshot = {"observed_at_utc": datetime.now(UTC), "data_status": "LIVE"}
    app.state.live_service = SimpleNamespace(
        configured_symbol="XAUUSD",
        adapter=SimpleNamespace(
            hfm_demo_status=lambda *_args, **_kwargs: snapshot,
            hfm_account_status=lambda *_args: snapshot,
            hfm_account_financials=lambda: snapshot,
        ),
    )
    with TestClient(app) as client:
        response = client.get(path, headers={"X-Pyon-Operator-Token": "unused"})
    assert response.status_code == 404


def test_unknown_api_route_cannot_be_disguised_as_a_successful_frontend_page():
    from app.main import app
    # No lifespan: this boundary check must not start MT5 or the live worker.
    client = TestClient(app)
    response = client.get("/api/retired-account-feature")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
