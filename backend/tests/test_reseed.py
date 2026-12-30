from backend.tests.rounds_helpers import create_round
from backend.tests.test_runs import create_dispatch
from backend.tests.test_workflow import start
from backend.tests.tokens import MARCUS, signed_in

COUNTS = {"claims": 25, "held_out": 25, "policies": 50, "customers": 49, "handlers": 3}


def status(client, claim_id):
    return client.get(f"/api/claims/{claim_id}").json()["status"]


def test_a_senior_handler_reseeds(client):
    start(client, "CLM-1001")
    response = client.post("/api/reseed", headers=signed_in())
    assert response.status_code == 200
    assert response.json() == COUNTS
    assert status(client, "CLM-1001") == "waiting"


def test_anyone_else_cannot_reseed(client):
    start(client, "CLM-1001")
    response = client.post("/api/reseed", headers=signed_in(MARCUS))
    assert response.status_code == 403
    assert "Marcus Oyelaran" in response.json()["detail"]
    assert client.post("/api/reseed").status_code == 401
    assert status(client, "CLM-1001") == "in_progress"


def test_reseeding_waits_for_a_running_run(client):
    run_id = create_dispatch(client)
    start(client, "CLM-1001")
    response = client.post("/api/reseed", headers=signed_in())
    assert response.status_code == 409
    assert response.json()["detail"] == f"Run {run_id} is still running"
    assert status(client, "CLM-1001") == "in_progress"
    client.post("/api/runs/stop")
    assert client.post("/api/reseed", headers=signed_in()).status_code == 200


def test_reseeding_waits_for_an_open_round(client):
    round_id = create_round(client)
    response = client.post("/api/reseed", headers=signed_in())
    assert response.status_code == 409
    assert response.json()["detail"] == f"Round {round_id} is still open"
