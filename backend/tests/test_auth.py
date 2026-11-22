from datetime import UTC, datetime, timedelta

import jwt
import pytest
from sqlalchemy import select

from backend import agent_service
from backend.database import CONNECTION_SLOTS, CONNECTIONS, engine, handlers
from backend.tests.test_workflow import decide, start
from backend.tests.tokens import (
    DANA,
    KEY_ID,
    MARCUS,
    OTHER_KEY,
    claims,
    signed_in,
    token,
)

ACTIONS = [
    ("/api/dispatches/start", {"agents": 3}),
    ("/api/evaluations/start", {"agents": 3, "eval_set": "evaluation", "tiny": True}),
    ("/api/claims/CLM-1002/sign-off", None),
]


def unsigned() -> str:
    """Return a token with alg none, carrying the key id the backend knows."""
    return jwt.encode(claims(), "", algorithm="none", headers={"kid": KEY_ID})


BAD_TOKENS = {
    "expired": lambda: token(exp=datetime.now(UTC) - timedelta(minutes=1)),
    "wrong audience": lambda: token(aud="anon"),
    "another key": lambda: jwt.encode(
        claims(), OTHER_KEY, algorithm="ES256", headers={"kid": KEY_ID}
    ),
    "HS256": lambda: jwt.encode(
        claims(), "a-shared-secret-of-32-bytes-long!", headers={"kid": KEY_ID}
    ),
    "alg none": unsigned,
    "not a token": lambda: "nonsense",
}


@pytest.fixture
def called(monkeypatch):
    """Record every call the backend makes to the agent's service."""
    calls = []
    monkeypatch.setattr(agent_service, "start_dispatch", calls.append)
    monkeypatch.setattr(
        agent_service, "start_evaluation", lambda *args: calls.append(args)
    )
    return calls


@pytest.fixture
def held(client):
    """Hold CLM-1002 for a sign-off."""
    start(client, "CLM-1002")
    decide(client, "CLM-1002", "approve", 1350.0)


def assert_nothing_recorded(client, called, resumed):
    assert called == []
    assert resumed == []
    assert client.get("/api/dispatches/latest").json() is None
    assert client.get("/api/evaluations").json() == []
    claim = client.get("/api/claims/CLM-1002").json()
    assert claim["status"] == "waiting_for_sign_off"
    assert claim["decision"]["signed_off_by"] is None


def test_seeding_stores_each_handlers_email_and_who_may_approve():
    with engine().connect() as db:
        rows = db.execute(select(handlers).order_by(handlers.c.handler_id)).all()
    assert [(row.name, row.email, row.can_approve_over_limit) for row in rows] == [
        ("Dana Whitfield", DANA, True),
        ("Marcus Oyelaran", MARCUS, False),
        ("Priya Raman", "priya.raman@undercover.example", False),
    ]


def test_the_signed_in_handler_is_found_by_their_token(client):
    response = client.get("/api/me", headers=signed_in())
    assert response.status_code == 200
    assert response.json() == {
        "handler_id": "HND-01",
        "name": "Dana Whitfield",
        "role": "Senior Claims Handler",
        "email": DANA,
        "can_approve_over_limit": True,
    }


@pytest.mark.usefixtures("held")
@pytest.mark.parametrize(("path", "body"), ACTIONS)
def test_an_action_needs_a_token(client, called, resumed, path, body):
    assert client.post(path, json=body).status_code == 401
    assert_nothing_recorded(client, called, resumed)


@pytest.mark.usefixtures("held")
@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("bad", BAD_TOKENS)
def test_an_action_refuses_a_bad_token(client, called, resumed, action, bad):
    path, body = action
    headers = {"Authorization": f"Bearer {BAD_TOKENS[bad]()}"}
    assert client.post(path, json=body, headers=headers).status_code == 401
    assert_nothing_recorded(client, called, resumed)


@pytest.mark.usefixtures("held")
@pytest.mark.parametrize(("path", "body"), ACTIONS)
def test_an_action_refuses_someone_who_is_no_handler(
    client, called, resumed, path, body
):
    headers = signed_in("someone@elsewhere.example")
    response = client.post(path, json=body, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "someone@elsewhere.example is not a claims handler"
    )
    assert_nothing_recorded(client, called, resumed)


def test_a_sign_off_records_the_signed_in_handler(client, held):
    response = client.post("/api/claims/CLM-1002/sign-off", headers=signed_in())
    assert response.json()["decision"]["signed_off_by"] == "Dana Whitfield"


def test_the_services_own_writes_need_no_token(client):
    dispatch = {"agents": 1, "model": "m", "reasoning_effort": "low"}
    run_id = client.post("/api/dispatches", json=dispatch).json()["run_id"]
    assert client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).status_code == (
        200
    )
    assert client.post(f"/api/runs/{run_id}/finish").status_code == 200
    evaluation = dispatch | {"eval_set": "evaluation", "tiny": True}
    assert client.post("/api/evaluations", json=evaluation).status_code == 200
    assert client.post("/api/runs/stop").status_code == 200


@pytest.mark.usefixtures("held")
def test_no_connection_is_held_while_calling_the_agents_service(client, monkeypatch):
    free = []

    def note_free_slots(*_):
        free.append(CONNECTION_SLOTS.value)

    for call in ("start_dispatch", "start_evaluation", "resume_claim"):
        monkeypatch.setattr(agent_service, call, note_free_slots)
    for path, body in ACTIONS:
        assert client.post(path, json=body, headers=signed_in()).is_success
    assert free == [CONNECTIONS] * 3
