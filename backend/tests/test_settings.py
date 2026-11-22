import pytest
from sqlalchemy import func, select

from backend.database import engine, settings
from backend.tests.test_workflow import decide, pay, sign_off, start
from backend.tests.tokens import MARCUS, signed_in


def current(client):
    return client.get("/api/settings").json()


def values(client, **changes):
    found = current(client)
    del found["changed_by"], found["changed_at"]
    return found | changes


def rows():
    with engine().connect() as db:
        return db.execute(select(func.count()).select_from(settings)).scalar_one()


def test_seeding_gives_the_labs_settings(client):
    assert values(client) == {
        "approval_limit": 1000.0,
        "objectives": {"accuracy": 0.6, "grade": 1.0},
        "noise": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 0.15,
            "seconds_per_claim": 0.15,
        },
        "tolerance": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 1.0,
            "seconds_per_claim": 0.25,
        },
        "round_spending_limit": 0.5,
        "round_agents": 25,
    }
    assert current(client)["changed_by"] is None


def test_a_senior_handler_changes_a_setting(client):
    body = values(client, round_spending_limit=0.75)
    response = client.put("/api/settings", json=body, headers=signed_in())
    assert response.status_code == 200
    found = current(client)
    assert found["round_spending_limit"] == 0.75
    assert found["changed_by"] == "Dana Whitfield"
    assert found["changed_at"]
    assert rows() == 2


def test_anyone_else_cannot_change_a_setting(client):
    body = values(client, approval_limit=5000)
    response = client.put("/api/settings", json=body, headers=signed_in(MARCUS))
    assert response.status_code == 403
    assert "Marcus Oyelaran" in response.json()["detail"]
    assert client.put("/api/settings", json=body).status_code == 401
    assert current(client)["approval_limit"] == 1000
    assert rows() == 1


@pytest.mark.parametrize(
    "change",
    [
        {"approval_limit": -1},
        {"round_spending_limit": 0},
        {"round_agents": 0},
        {"round_agents": 26},
        {"objectives": {"accuracy": 1.5, "grade": 1}},
        {"objectives": {"accuracy": 0.6, "grade": 3.5}},
        {
            "noise": {
                "accuracy": -0.1,
                "grade": 0.15,
                "cost_per_claim": 0.15,
                "seconds_per_claim": 0.15,
            }
        },
    ],
)
def test_a_setting_out_of_range_is_refused(client, change):
    body = values(client, **change)
    response = client.put("/api/settings", json=body, headers=signed_in())
    assert response.status_code == 422
    assert rows() == 1


def test_the_models_allowed_have_numeric_prices(client, monkeypatch):
    monkeypatch.delenv("MODEL_NAME", raising=False)
    models = client.get("/api/models").json()
    assert [m["model"] for m in models] == [
        "openai/gpt-6-luna",
        "google/gemini-3.5-flash-lite",
        "deepseek/deepseek-v4.1-flash",
    ]
    assert models[0] == {
        "model": "openai/gpt-6-luna",
        "reasoning_efforts": ["none", "low", "medium"],
        "input_price": 0.1,
        "output_price": 0.5,
    }


def test_with_model_name_set_that_model_is_the_only_one(client, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert client.get("/api/models").json() == [
        {
            "model": "openrouter/free",
            "reasoning_efforts": ["default"],
            "input_price": 0,
            "output_price": 0,
        }
    ]


def test_a_new_limit_applies_to_decisions_after_it(client):
    start(client, "CLM-1002")
    decide(client, "CLM-1002", "approve", 1500.0)
    body = values(client, approval_limit=2000)
    client.put("/api/settings", json=body, headers=signed_in())

    start(client, "CLM-1003")
    assert decide(client, "CLM-1003", "approve", 1500.0).json()["status"] == (
        "in_progress"
    )
    assert pay(client, "CLM-1003", 1500.0).json()["status"] == "decided"

    held = client.get("/api/claims/CLM-1002").json()
    assert held["status"] == "waiting_for_sign_off"
    refused = pay(client, "CLM-1002", 1500.0)
    assert refused.status_code == 403
    assert refused.json()["detail"] == (
        "A payout over $1,000.00 needs a handler's sign-off"
    )
    marcus = sign_off(client, "CLM-1002", MARCUS)
    assert marcus.json()["detail"] == (
        "Marcus Oyelaran can't sign off payouts over $1,000.00"
    )
