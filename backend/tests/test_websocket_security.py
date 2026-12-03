from types import SimpleNamespace

import pytest
from fastapi import FastAPI, WebSocketDisconnect
from fastapi.testclient import TestClient

from app.main import live_socket
from app.services.live import LiveService


def _app():
    app = FastAPI()
    app.websocket("/ws/live")(live_socket)
    app.state.live_service = LiveService(SimpleNamespace(), "XAUUSD")
    return app


@pytest.mark.parametrize("host,origin", [
    ("127.0.0.1:8765", "https://attacker.example"),
    ("attacker.example:8765", "http://attacker.example:8765"),
    ("127.0.0.1:8765", "null"),
])
def test_live_stream_rejects_foreign_browser_origin(host, origin):
    with TestClient(_app()) as client:
        with pytest.raises(WebSocketDisconnect) as rejected:
            with client.websocket_connect("/ws/live", headers={"host": host, "origin": origin}):
                pass
    assert rejected.value.code == 1008


@pytest.mark.parametrize("origin", ["http://127.0.0.1:8765", None])
def test_live_stream_allows_same_origin_and_non_browser_clients(origin):
    headers = {"host": "127.0.0.1:8765"}
    if origin is not None:
        headers["origin"] = origin
    with TestClient(_app()) as client:
        with client.websocket_connect("/ws/live", headers=headers) as stream:
            assert stream.receive_json()["type"] == "heartbeat"
