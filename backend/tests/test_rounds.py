import json

import pytest
from sqlalchemy import func, select

from backend import agent_service
from backend.database import configuration_versions, engine, recipe_versions, rounds
from backend.tests.rounds_helpers import (
    BETTER,
    approved_change,
    change_body,
    create_round,
    decide,
    get_round,
    labels,
    play_all_three,
    play_out,
    play_run,
    propose,
    recipe_body,
    round_with_scores,
    start_run,
    to_improving,
)
from backend.tests.stub_judge import JUDGE_COST
from backend.tests.tokens import MARCUS, signed_in


def count(table):
    with engine().connect() as db:
        return db.execute(select(func.count()).select_from(table)).scalar_one()


def version(client, number):
    return client.get(f"/api/versions/{number}").json()


def current(client):
    return client.get("/api/configuration/current").json()["version"]


def missing(client, round_id, number):
    return client.get(f"/api/rounds/{round_id}/versions/{number}/missing").json()


def view(client, round_id):
    return client.get(f"/api/rounds/{round_id}/view").json()


def begin(client, round_id, number):
    return client.post(f"/api/rounds/{round_id}/versions/{number}/begin")


def verdict(client, round_id):
    return client.post(f"/api/rounds/{round_id}/verdict")


def stop(client, round_id):
    return client.post(f"/api/rounds/{round_id}/stop", headers=signed_in())


@pytest.fixture(autouse=True)
def service_calls(monkeypatch):
    """Record what the backend tells the agent's service about rounds."""
    calls = []
    monkeypatch.setattr(
        agent_service, "start_round", lambda *args: calls.append(("start", *args))
    )
    monkeypatch.setattr(
        agent_service, "stop_round", lambda *args: calls.append(("stop", *args))
    )
    monkeypatch.setattr(
        agent_service,
        "decide_proposal",
        lambda *args: calls.append(("decide", *args)),
    )
    return calls


def test_a_versions_scores_count_only_whole_set_evaluations_its_rounds_ran(client):
    client.post(
        "/api/evaluations",
        json={
            "agents": 5,
            "eval_set": "held_out",
            "tiny": False,
            "version": 1,
            "round_id": None,
        },
    )
    round_id = create_round(client)
    tiny = start_run(client, round_id, 1, "held_out", tiny=True)
    play_out(client, tiny, "held_out", right=5)
    stopped = start_run(client, round_id, 1, "held_out")
    client.post(f"/api/runs/{stopped}/stop", json={"reason": "Stopped"})
    assert missing(client, round_id, 1) == ["evaluation", "held_out", "held_out"]

    play_run(client, round_id, 1, "held_out", right=20)
    play_run(client, round_id, 1, "held_out", right=10)
    [found] = client.get("/api/versions").json()
    assert found["held_out"]["accuracy"] == pytest.approx((20 / 25 + 10 / 25) / 2)
    assert found["held_out"]["cost_per_claim"] == pytest.approx(0.001)


def test_the_evaluations_a_new_version_still_needs(client):
    round_id = create_round(client)
    assert missing(client, round_id, 1) == ["evaluation", "held_out", "held_out"]
    play_run(client, round_id, 1, "held_out")
    assert missing(client, round_id, 1) == ["evaluation", "held_out"]
    play_run(client, round_id, 1, "evaluation")
    assert missing(client, round_id, 1) == ["held_out"]
    play_run(client, round_id, 1, "held_out")
    assert missing(client, round_id, 1) == []


def test_the_improvers_view_holds_what_it_needs(client):
    round_id = round_with_scores(client, right=15)
    found = view(client, round_id)
    assert found["current_version"]["version"] == 1
    assert found["current_version"]["model"] == "openai/gpt-6-luna"
    assert found["scores"]["evaluation"]["accuracy"] == pytest.approx(15 / 25)
    assert found["scores"]["held_out"]["accuracy"] == pytest.approx(15 / 25)
    claims = found["evaluation_set"]
    assert len([c for c in claims if c["result"] == "wrong"]) == 10
    assert len([c for c in claims if c["result"] == "right"]) == 5
    first = claims[0]
    label = labels("evaluation")[first["claim"]]
    assert first["handler"]["reason"] == label["reason"]
    assert first["handler"]["reference"] == label["reference"]
    assert first["agent"]["reason"] == "The agent's reason."
    assert first["agent"]["section"] == "Section 3, Trip Delay"
    assert first["judge"] == {
        "letter": "B",
        "grade": 2.1,
        "same_grounds": 0.9,
        "same_section": 0.2,
    }
    assert found["objectives_on_the_held_out_set"] == {"accuracy": 0.6, "grade": 1.0}
    assert found["noise"]["accuracy"] == 0.1
    assert found["tolerance"]["seconds_per_claim"] == 0.25
    assert "noise" in found["rule"]
    assert found["spending_limit_left"] == pytest.approx(
        0.5 - 75 * (0.001 + JUDGE_COST), abs=1e-4
    )
    assert [m["model"] for m in found["models_allowed"]][0] == "openai/gpt-6-luna"
    assert found["earlier_rounds"] == []


def test_the_view_shows_earlier_rounds(client):
    first = round_with_scores(client)
    client.post(f"/api/rounds/{first}/finish")
    second = create_round(client, thread_id="thread-2")
    [earlier] = view(client, second)["earlier_rounds"]
    assert earlier["round"] == first
    assert earlier["held_out_before"]["accuracy"] == pytest.approx(15 / 25)


def test_the_view_holds_nothing_from_the_held_out_set_but_its_scores(client):
    round_id = round_with_scores(client)
    found = view(client, round_id)
    text = json.dumps(found)
    # Some references are plain section names both sets cite.
    own = " ".join(label["reference"] for label in labels("evaluation").values())
    held_out = labels("held_out")
    only_held_out = [
        label["reference"]
        for label in held_out.values()
        if label["reference"] not in own
    ]
    assert only_held_out
    for reference in only_held_out:
        assert reference not in text
    for claim_id, label in held_out.items():
        assert claim_id not in text
        assert label["reason"] not in text
    assert found["scores"]["held_out"] is not None
    assert all(c["claim"] in labels("evaluation") for c in found["evaluation_set"])


def test_a_round_keeps_the_settings_it_started_with(client):
    round_id = create_round(client)
    settings = client.get("/api/settings").json()
    settings["round_spending_limit"] = 9
    settings["objectives"]["accuracy"] = 0.95
    client.put("/api/settings", json=settings, headers=signed_in())
    found = get_round(client, round_id)
    assert found["settings"]["round_spending_limit"] == 0.5
    assert found["settings"]["objectives"]["accuracy"] == 0.6
    assert client.get(f"/api/rounds/{round_id}/brief").json()["agents"] == 25


def test_only_one_round_is_open(client):
    round_id = create_round(client)
    response = client.post(
        "/api/rounds", json={"thread_id": "t-2", "started_by": "Dana Whitfield"}
    )
    assert response.status_code == 409
    assert response.json()["detail"] == f"Round {round_id} is still open"
    assert count(rounds) == 1


def test_a_round_on_a_version_with_scores_starts_improving(client):
    first = round_with_scores(client)
    client.post(f"/api/rounds/{first}/finish")
    second = create_round(client, thread_id="thread-2")
    found = get_round(client, second)
    assert found["stage"] == "improving"
    assert found["scores_before"]["accuracy"] == pytest.approx(15 / 25)


def test_a_proposal_changes_nothing_until_it_is_approved(client):
    round_id = round_with_scores(client)
    response = propose(client, round_id)
    assert response.status_code == 200
    assert get_round(client, round_id)["stage"] == "waiting_for_change"
    assert count(configuration_versions) == 1
    assert current(client) == 1
    [waiting] = get_round(client, round_id)["proposals"]
    assert waiting["status"] == "waiting"
    assert waiting["model_before"] == "openai/gpt-6-luna"
    assert {"kind": "added", "text": BETTER} in waiting["diff"]


@pytest.mark.parametrize(
    ("model", "effort"),
    [("openai/gpt-6-luna", "minimal"), ("anthropic/some-model", "low")],
)
def test_a_proposal_outside_the_models_allowed_is_refused(client, model, effort):
    round_id = round_with_scores(client)
    response = propose(client, round_id, change_body(model=model, effort=effort))
    assert response.status_code == 422
    assert get_round(client, round_id)["proposals"] == []
    assert get_round(client, round_id)["stage"] == "improving"


def test_approving_a_change_creates_the_version_with_who_and_when(client):
    round_id = round_with_scores(client)
    proposal = propose(client, round_id).json()["proposal_id"]
    decided = decide(client, round_id, proposal).json()
    assert decided["stage"] == "evaluating"
    assert decided["tried_version"] == 2
    assert decided["reason"] == "A rule"
    assert decided["proposals"][0]["decided_by"] == "Dana Whitfield"
    assert decided["proposals"][0]["decided_at"]
    found = version(client, 2)
    assert found["status"] == "testing"
    assert found["approved_by"] == "Dana Whitfield"
    assert found["proposed_by"] == "Improver"
    assert found["based_on"] == 1
    assert current(client) == 1


def test_a_rejection_records_its_reason_and_changes_nothing(client):
    round_id = round_with_scores(client)
    proposal = propose(client, round_id).json()["proposal_id"]
    decided = decide(client, round_id, proposal, "reject", "Too broad").json()
    assert decided["stage"] == "improving"
    assert decided["proposals"][0]["status"] == "rejected"
    assert decided["proposals"][0]["rejection"] == "Too broad"
    assert count(configuration_versions) == 1


def test_a_rejection_needs_a_reason(client):
    round_id = round_with_scores(client)
    proposal = propose(client, round_id).json()["proposal_id"]
    assert decide(client, round_id, proposal, "reject", " ").status_code == 422


def test_deciding_twice_or_a_stale_proposal_is_refused(client):
    round_id = round_with_scores(client)
    first = propose(client, round_id).json()["proposal_id"]
    decide(client, round_id, first, "reject", "No")
    assert decide(client, round_id, first).status_code == 409
    second = propose(client, round_id).json()["proposal_id"]
    stop(client, round_id)
    assert decide(client, round_id, second).status_code == 409
    assert decide(client, round_id, 99).status_code == 409
    assert count(configuration_versions) == 1


def test_an_unknown_proposal_is_not_found(client):
    round_id = round_with_scores(client)
    assert decide(client, round_id, 99).status_code == 404


def test_approving_a_recipe_creates_its_version(client):
    round_id = approved_change(client)
    play_all_three(client, round_id, 2, right=22)
    verdict(client, round_id)
    proposal = propose(client, round_id, recipe_body()).json()["proposal_id"]
    assert get_round(client, round_id)["stage"] == "waiting_for_recipe"
    assert count(recipe_versions) == 1
    decide(client, round_id, proposal)
    [newest, _] = client.get("/api/recipes").json()
    assert newest["version"] == 2
    assert newest["recipe"] == "1. A better recipe."
    assert newest["approved_by"] == "Dana Whitfield"
    assert newest["round_id"] == round_id


def test_a_recipe_comes_after_the_verdict(client):
    round_id = round_with_scores(client)
    response = propose(client, round_id, recipe_body())
    assert response.status_code == 409


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("post", "/api/rounds/start", None),
        ("post", "/api/rounds/1/stop", None),
        (
            "post",
            "/api/rounds/1/proposals/1/decide",
            {"decision": "approve", "reason": ""},
        ),
    ],
)
def test_round_actions_need_a_senior_handler(client, service_calls, method, path, body):
    round_id = round_with_scores(client)
    propose(client, round_id)
    before = get_round(client, round_id)
    send = getattr(client, method)
    assert send(path, json=body).status_code == 401
    assert send(path, json=body, headers=signed_in(MARCUS)).status_code == 403
    assert service_calls == []
    assert get_round(client, round_id) == before


def test_starting_and_deciding_ask_the_agents_service(client, service_calls):
    assert client.post("/api/rounds/start", headers=signed_in()).status_code == 202
    response = client.post(
        "/api/rounds/4/proposals/7/decide",
        json={"decision": "reject", "reason": "Too broad"},
        headers=signed_in(),
    )
    assert response.status_code == 202
    assert service_calls == [
        ("start", "Dana Whitfield"),
        ("decide", 4, 7, "reject", "Too broad", "Dana Whitfield"),
    ]
    assert count(rounds) == 0


def test_a_rejection_with_no_reason_never_reaches_the_service(client, service_calls):
    response = client.post(
        "/api/rounds/4/proposals/7/decide",
        json={"decision": "reject", "reason": ""},
        headers=signed_in(),
    )
    assert response.status_code == 422
    assert service_calls == []


def test_an_evaluation_is_refused_over_the_estimate_and_rolled_back(client):
    round_id = approved_change(client)
    # 75 claims at the highest $0.001 per claim is $0.075. Only $0.05 is left.
    spend_until_left(client, round_id, 0.05)
    response = begin(client, round_id, 2)
    assert response.json()["allowed"] is False
    assert "could cost about $0.0750" in response.json()["why"]
    found = get_round(client, round_id)
    assert found["verdict"] == "rolled_back"
    assert found["stage"] == "verdict"
    assert version(client, 2)["status"] == "rolled_back"
    assert current(client) == 1


def spend_until_left(client, round_id, left):
    spent = get_round(client, round_id)["cost"]
    client.post(
        f"/api/rounds/{round_id}/improver-calls",
        json={"input_tokens": 1, "output_tokens": 1, "cost": 0.5 - left - spent},
    )


def test_an_evaluation_within_the_estimate_is_allowed(client):
    round_id = approved_change(client)
    spend_until_left(client, round_id, 0.08)
    found = begin(client, round_id, 2).json()
    assert found["allowed"] is True
    assert found["missing"] == ["evaluation", "held_out", "held_out"]
    assert found["configuration"]["version"] == 2
    assert found["configuration"]["instructions"] == BETTER


def test_a_model_with_no_runs_is_estimated_by_the_larger_price_ratio(client):
    # Gemini is 3 times Luna's input price and 5 times its output price, so 75
    # claims at $0.001 scale to 75 * 0.001 * 5 = $0.375.
    round_id = approved_change(
        client, model="google/gemini-3.5-flash-lite", effort="low"
    )
    spend_until_left(client, round_id, 0.37)
    response = begin(client, round_id, 2).json()
    assert response["allowed"] is False
    assert "could cost about $0.3750" in response["why"]


def test_a_model_with_no_runs_and_within_the_scaled_estimate(client):
    round_id = approved_change(
        client, model="google/gemini-3.5-flash-lite", effort="low"
    )
    spend_until_left(client, round_id, 0.38)
    assert begin(client, round_id, 2).json()["allowed"] is True


def test_what_a_round_spent(client):
    round_id = create_round(client)
    run_id = start_run(client, round_id, 1, "evaluation")
    play_out(client, run_id, "evaluation", right=25, cost=0.002)
    client.post(
        f"/api/rounds/{round_id}/improver-calls",
        json={"input_tokens": 500, "output_tokens": 50, "cost": 0.01},
    )
    assert get_round(client, round_id)["cost"] == pytest.approx(
        25 * 0.002 + 25 * JUDGE_COST + 0.01
    )


def may_start(client, run_id):
    return client.get(f"/api/runs/{run_id}/may-start-claim").json()["may_start"]


def test_a_run_outside_a_round_may_always_start_a_claim(client):
    run_id = client.post("/api/dispatches", json={"agents": 1, "version": 1}).json()[
        "run_id"
    ]
    assert may_start(client, run_id) is True


def test_a_round_run_may_not_start_a_claim_once_the_limit_is_spent(client):
    round_id = create_round(client)
    run_id = start_run(client, round_id, 1, "evaluation")
    assert may_start(client, run_id) is True
    spend_until_left(client, round_id, 0)
    assert may_start(client, run_id) is False


def test_a_round_run_may_not_start_a_claim_once_the_round_has_stopped(client):
    round_id = create_round(client)
    run_id = start_run(client, round_id, 1, "evaluation")
    stop(client, round_id)
    assert may_start(client, run_id) is False


def test_an_evaluation_cut_short_by_the_limit_is_stopped(client, stub_judge):
    round_id = approved_change(client)
    run_id = start_run(client, round_id, 2, "evaluation")
    client.post(f"/api/runs/{run_id}/claims", json={"skip": []})
    spend_until_left(client, round_id, 0)
    stub_judge.calls.clear()
    assert client.post(f"/api/runs/{run_id}/finish").json()["status"] == "stopped"
    found = client.get(f"/api/evaluations/{run_id}").json()
    assert found["stopped_because"] == "The round's spending limit was reached"
    assert stub_judge.calls == []
    assert all(claim["letter"] is None for claim in found["claims"])
    result = verdict(client, round_id).json()
    assert result["verdict"] == "rolled_back"
    assert result["why"] == "its evaluations were stopped"
    assert version(client, 2)["status"] == "rolled_back"
    assert current(client) == 1


def test_a_stopped_round_refuses_everything_but_a_cost(client):
    round_id = approved_change(client)
    assert stop(client, round_id).json()["stage"] == "stopped"
    refused = [
        client.post(f"/api/rounds/{round_id}/stage", json={"stage": "improving"}),
        propose(client, round_id),
        begin(client, round_id, 2),
        verdict(client, round_id),
        client.post(f"/api/rounds/{round_id}/finish"),
        client.post(
            "/api/evaluations",
            json={
                "agents": 5,
                "eval_set": "evaluation",
                "tiny": True,
                "version": 2,
                "round_id": round_id,
            },
        ),
    ]
    assert [response.status_code for response in refused] == [409] * 6
    before = get_round(client, round_id)["cost"]
    response = client.post(
        f"/api/rounds/{round_id}/improver-calls",
        json={"input_tokens": 1, "output_tokens": 1, "cost": 0.01},
    )
    assert response.status_code == 200
    assert get_round(client, round_id)["cost"] == pytest.approx(before + 0.01)


def test_a_round_stopped_before_its_verdict_leaves_the_current_version(client):
    round_id = approved_change(client)
    play_all_three(client, round_id, 2, right=24)
    stop(client, round_id)
    assert version(client, 2)["status"] == "stopped"
    assert current(client) == 1
    assert get_round(client, round_id)["stopped_by"] == "Dana Whitfield"


def test_a_round_stopped_after_its_verdict_keeps_the_version(client):
    round_id = approved_change(client)
    play_all_three(client, round_id, 2, right=24)
    assert verdict(client, round_id).json()["verdict"] == "kept"
    stop(client, round_id)
    assert version(client, 2)["status"] == "kept"
    assert current(client) == 2


def test_the_verdict_keeps_a_better_version(client):
    round_id = approved_change(client, right=15)
    play_all_three(client, round_id, 2, right=24)
    result = verdict(client, round_id).json()
    assert result["verdict"] == "kept"
    assert result["why"] == "accuracy improved"
    assert result["current_version"] == 2
    assert result["before"]["accuracy"] == pytest.approx(15 / 25)
    assert result["after"]["accuracy"] == pytest.approx(24 / 25)
    found = get_round(client, round_id)
    assert found["stage"] == "verdict"
    assert found["scores_after"]["accuracy"] == pytest.approx(24 / 25)


def test_the_verdict_rolls_back_a_version_no_better(client):
    round_id = approved_change(client, right=15)
    play_all_three(client, round_id, 2, right=15)
    result = verdict(client, round_id).json()
    assert result["verdict"] == "rolled_back"
    assert result["current_version"] == 1
    assert version(client, 2)["status"] == "rolled_back"


def test_a_verdict_needs_a_version(client):
    round_id = round_with_scores(client)
    assert verdict(client, round_id).status_code == 409


def test_finishing_rolls_back_a_version_never_evaluated(client):
    round_id = approved_change(client)
    found = client.post(f"/api/rounds/{round_id}/finish").json()
    assert found["stage"] == "finished"
    assert found["verdict"] == "rolled_back"
    assert found["why"] == "it was approved but never evaluated"
    assert version(client, 2)["status"] == "rolled_back"


def test_a_round_that_proposes_nothing_finishes_with_no_version(client):
    round_id = round_with_scores(client)
    found = client.post(f"/api/rounds/{round_id}/finish").json()
    assert found["stage"] == "finished"
    assert found["tried_version"] is None
    assert found["verdict"] is None


def test_a_restart_stops_rounds_working_and_leaves_those_waiting(client):
    working = round_with_scores(client)
    assert client.post("/api/rounds/stop-working").json() == [working]
    assert get_round(client, working)["stage"] == "stopped"
    assert get_round(client, working)["stopped_by"] == "a restart"

    waiting = create_round(client, thread_id="thread-2")
    to_improving(client, waiting)
    propose(client, waiting)
    assert client.post("/api/rounds/stop-working").json() == []
    assert get_round(client, waiting)["stage"] == "waiting_for_change"


def test_the_rounds_are_listed_newest_first(client):
    first = round_with_scores(client)
    client.post(f"/api/rounds/{first}/finish")
    second = create_round(client, thread_id="thread-2")
    assert [r["round_id"] for r in client.get("/api/rounds").json()] == [second, first]
    assert client.get("/api/rounds/99").status_code == 404


def test_the_progress_counts_the_versions_evaluations(client):
    round_id = create_round(client)
    assert get_round(client, round_id)["evaluations_done"] == 0
    play_run(client, round_id, 1, "evaluation")
    assert get_round(client, round_id)["evaluations_done"] == 1


def test_a_change_waits_for_the_first_evaluations(client):
    round_id = create_round(client)
    assert propose(client, round_id).status_code == 409


@pytest.mark.parametrize("stage", ["finished", "stopped", "verdict", "evaluating"])
def test_the_stage_route_cant_close_a_round_or_skip_its_rules(client, stage):
    round_id = create_round(client)
    response = client.post(f"/api/rounds/{round_id}/stage", json={"stage": stage})
    assert response.status_code == 422
    assert get_round(client, round_id)["stage"] == "first_evaluations"
