from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_source_health_uses_only_cached_context_without_mt5_or_coordinator_evaluation():
    from app.api.routes import router

    class Forbidden:
        def __getattr__(self, name):
            raise AssertionError(
                "Source health must not touch MT5 or recalculate a decision"
            )

    now = datetime.now(UTC).isoformat()
    cached = {
        "source": "BLS_PUBLIC_API_V1",
        "state": "READY",
        "retrieved_at_utc": now,
        "source_url": "https://api.bls.gov/publicAPI/v1/timeseries/data/",
        "observations": [{"series_id": "CPI", "value": 1}],
        "reference_sources": [
            {
                "source": "FRED_ALFRED",
                "state": "NOT_CONFIGURED",
                "observations": [],
                "retrieved_at_utc": None,
                "source_url": "https://api.stlouisfed.org/fred/series/observations?api_key=must-not-leak",
            }
        ],
    }
    app = FastAPI()
    app.include_router(router)
    app.state.live_service = Forbidden()
    app.state.research_service = SimpleNamespace(
        public_macro=SimpleNamespace(snapshot=lambda: cached)
    )
    response = TestClient(app).get("/api/sources/research-status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["scope"] == "CURRENT_CACHED_RESEARCH_CONTEXT_NOT_BROKER_HEALTH"
    assert payload["signal_authority"] is False and payload["ready_sources"] == 1
    assert {row["source"] for row in payload["sources"]} == {
        "BLS_PUBLIC_API_V1",
        "FRED_ALFRED",
    }
    assert "must-not-leak" not in response.text


def test_cache_failure_stays_a_readable_source_health_response():
    from app.api.routes import router

    def failed():
        raise ValueError("Private cache detail must not reach client")

    app = FastAPI()
    app.include_router(router)
    app.state.research_service = SimpleNamespace(
        public_macro=SimpleNamespace(snapshot=failed)
    )
    response = TestClient(app).get("/api/sources/research-status")
    assert response.status_code == 200
    assert response.json()["sources"] == []
    assert "SOURCE_HEALTH_CACHE_UNAVAILABLE" in response.json()["reason_codes"]
    assert "Private cache detail" not in response.text
