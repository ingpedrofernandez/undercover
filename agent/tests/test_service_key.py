import re

import pytest
from fastapi.testclient import TestClient

from agent import service
from agent.tests.service_client import service_client
from backend import agent_service
from backend.tests.tokens import AGENT_KEY, signed_in

STARTS = [
    re.sub(r"\{\w+\}", "1", path)
    for path in service.app.openapi()["paths"]
    if path != "/api/health"
]


@pytest.mark.parametrize("path", STARTS)
@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}, signed_in()])
def test_everything_but_health_needs_the_key(path, headers):
    response = TestClient(service.app).post(path, headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "The agent's key is missing or wrong"


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": ""}])
def test_a_blank_key_in_the_environment_lets_no_one_in(monkeypatch, headers):
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")
    response = TestClient(service.app).post("/api/rounds/1/stop", headers=headers)
    assert response.status_code == 401


def test_the_key_is_accepted():
    assert service_client().post("/api/rounds/1/stop").status_code == 202


def test_the_backend_sends_the_key():
    with agent_service.client() as agent:
        assert agent.headers["X-API-Key"] == AGENT_KEY


def test_a_key_mismatch_does_not_sign_the_handler_out(client, monkeypatch):
    monkeypatch.setattr(agent_service, "client", lambda: TestClient(service.app))
    monkeypatch.setattr(service.harness, "pool", lambda: None)
    response = client.post(
        "/api/dispatches/start", json={"agents": 3}, headers=signed_in()
    )
    assert response.status_code == 503
    assert response.json()["detail"] == "The agent's service refused the backend's key"
