import re

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.tests.tokens import signed_in

HANDLER_WRITES = {
    "sign_off_claim",
    "start_dispatch",
    "start_evaluation",
    "start_round",
    "stop_round",
    "decide_proposal",
    "update_settings",
    "reseed",
}
OPERATIONS = {
    operation["operationId"]: (method, re.sub(r"\{\w+\}", "1", path))
    for path, operations in app.openapi()["paths"].items()
    for method, operation in operations.items()
    if path != "/api/health"
}
WRITES = {name: call for name, call in OPERATIONS.items() if call[0] != "get"}
READS = sorted(OPERATIONS.keys() - WRITES.keys())
AGENT_WRITES = sorted(WRITES.keys() - HANDLER_WRITES)


@pytest.fixture
def stranger():
    """A client that sends no credentials."""
    return TestClient(app)


@pytest.mark.parametrize("operation", sorted(OPERATIONS))
def test_everything_but_health_refuses_a_stranger(stranger, operation):
    method, path = OPERATIONS[operation]
    assert stranger.request(method, path).status_code == 401


@pytest.mark.parametrize("operation", READS)
@pytest.mark.parametrize(
    ("headers", "status"),
    [
        ({"X-API-Key": "wrong"}, 401),
        ({"Authorization": "Bearer nonsense"}, 401),
        (signed_in("someone@elsewhere.example"), 403),
    ],
)
def test_a_read_refuses_bad_credentials(stranger, operation, headers, status):
    _, path = OPERATIONS[operation]
    assert stranger.get(path, headers=headers).status_code == status


@pytest.mark.parametrize("operation", READS)
def test_a_handler_may_read(stranger, operation):
    _, path = OPERATIONS[operation]
    assert stranger.get(path, headers=signed_in()).status_code in {200, 404, 422}


@pytest.mark.parametrize("operation", sorted(set(READS) - {"get_signed_in_handler"}))
def test_the_agent_may_read(client, operation):
    _, path = OPERATIONS[operation]
    assert client.get(path).status_code in {200, 404, 422}


@pytest.mark.parametrize("operation", AGENT_WRITES)
@pytest.mark.parametrize(
    "headers", [{"X-API-Key": "wrong"}, {"X-API-Key": "clé".encode()}, signed_in()]
)
def test_an_agents_write_needs_the_agents_key(stranger, operation, headers):
    method, path = WRITES[operation]
    response = stranger.request(method, path, headers=headers)
    assert response.status_code == 401
    assert response.json()["detail"] == "The agent's key is missing or wrong"


@pytest.mark.parametrize("operation", sorted(HANDLER_WRITES))
def test_the_agents_key_is_no_sign_in(client, operation):
    method, path = WRITES[operation]
    assert client.request(method, path).status_code == 401


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": ""}])
def test_a_blank_key_in_the_environment_lets_no_one_in(stranger, monkeypatch, headers):
    monkeypatch.setenv("UNDERCOVER_API_KEY", "")
    assert stranger.post("/api/runs/stop", headers=headers).status_code == 401


def test_a_refused_write_changes_nothing(stranger, client):
    body = {"thread_id": "thread-1"}
    assert stranger.post("/api/claims/CLM-1001/start", json=body).status_code == 401
    assert client.get("/api/claims/CLM-1001").json()["status"] == "waiting"
    assert client.post("/api/claims/CLM-1001/start", json=body).status_code == 200
