from types import SimpleNamespace

import pytest


def test_operator_bootstrap_creates_one_secret_without_printing_or_rotating_it(tmp_path, capsys):
    from app.security.operator_access import provision_operator_token, load_operator_token
    path = tmp_path / "private" / "owner-token.txt"
    first = provision_operator_token(path)
    token = load_operator_token(path, environment_token="")
    assert first["created"] is True and len(token) >= 43
    assert provision_operator_token(path)["created"] is False
    assert load_operator_token(path, environment_token="") == token
    assert token not in capsys.readouterr().out
    assert token not in str(first)


def test_operator_loader_preserves_explicit_environment_and_rejects_malformed_files(tmp_path):
    from app.security.operator_access import load_operator_token
    path = tmp_path / "owner-token.txt"
    assert load_operator_token(path, environment_token="existing-owner") == "existing-owner"
    assert load_operator_token(path, environment_token="") is None
    path.write_text("invalid-short-token", encoding="utf-8")
    assert load_operator_token(path, environment_token="") is None


def test_non_ascii_wrong_operator_header_returns_forbidden_not_internal_error(tmp_path, monkeypatch):
    from app.api import routes
    from test_intelligence_api import client_for
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    response = client_for(tmp_path).post("/api/research/intelligence/shadow-validation",
        headers={"X-Pyon-Operator-Token": b"wrong-\xff"}, json={})
    assert response.status_code == 403


@pytest.mark.parametrize("method,path,payload", [
    ("put", "/api/settings", {"max_risk_percent": .25}),
    ("post", "/api/research/analyze", None),
    ("post", "/api/backtests/run", None),
    ("post", "/api/backtests/validate", None),
])
@pytest.mark.parametrize("token", [None, "wrong"])
def test_all_persistent_or_expensive_actions_reject_unauthorized_before_work(tmp_path, monkeypatch, method, path, payload, token):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.api import routes
    monkeypatch.setattr(routes, "settings", SimpleNamespace(operator_token="test-owner"))
    app = FastAPI()
    app.include_router(routes.router)
    # Deliberately no native adapter/services: denied requests must not reach them.
    app.state.database_path = tmp_path / "untouched.db"
    response = TestClient(app, raise_server_exceptions=False).request(method, path, json=payload,
        headers={"X-Pyon-Operator-Token": token} if token else {})
    assert response.status_code == 403
    assert "test-owner" not in response.text
    assert not app.state.database_path.exists()
