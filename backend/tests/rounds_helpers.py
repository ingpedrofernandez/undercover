"""Playing out rounds and their evaluations through the API, for the tests."""

import json

from sqlalchemy import insert, update

from backend.database import (
    ROOT,
    claims,
    decisions,
    engine,
    model_calls,
    work_times,
)

KEYS = {"evaluation": "decisions.json", "held_out": "held_out_decisions.json"}
BETTER = "Name the exclusion when declining."
WHEN = "2026-11-22T10:00:00+00:00"


def labels(eval_set):
    text = (ROOT / "data/evals" / KEYS[eval_set]).read_text(encoding="utf-8")
    return {label["claim_id"]: label for label in json.loads(text)}


def create_round(client, started_by="Dana Whitfield", thread_id="thread-1"):
    body = {"thread_id": thread_id, "started_by": started_by}
    response = client.post("/api/rounds", json=body)
    assert response.status_code == 200
    return response.json()["round_id"]


def answer_for(label, right):
    """Return the handler's answer, or one that is wrong."""
    if right:
        return label["decision"], label["payout"]
    wrong = "refer" if label["decision"] != "refer" else "decline"
    return wrong, 0


def start_run(client, round_id, version, eval_set, tiny=False):
    body = {
        "agents": 25,
        "eval_set": eval_set,
        "tiny": tiny,
        "version": version,
        "round_id": round_id,
    }
    response = client.post("/api/evaluations", json=body)
    assert response.status_code == 200, response.text
    return response.json()["run_id"]


def rows_for(claim_id, run_id, answer, cost):
    """Return the records of one copy the agent has decided."""
    decision, payout = answer
    return (
        {
            "claim_id": claim_id,
            "decision": decision,
            "payout": payout,
            "section": "Section 3, Trip Delay",
            "reason": "The agent's reason.",
            "decided_at": WHEN,
            "approval_limit": 1000,
        },
        {
            "claim_id": claim_id,
            "run_id": run_id,
            "input_tokens": 100,
            "output_tokens": 10,
            "cost": cost,
            "created_at": WHEN,
        },
        {"claim_id": claim_id, "run_id": run_id, "started_at": WHEN, "seconds": 40},
    )


def play_out(client, run_id, eval_set, right=20, cost=0.001):
    """Record a run's claims as decided, with right of them right, and finish it.

    It writes the records directly, as hundreds of requests would slow every test.
    """
    key = labels(eval_set)
    taken = client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).json()
    records = [
        rows_for(
            claim_id,
            run_id,
            answer_for(key[claim_id.rsplit("-", 1)[0]], position < right),
            cost,
        )
        for position, claim_id in enumerate(taken)
    ]
    with engine().begin() as db:
        db.execute(
            update(claims).where(claims.c.claim_id.in_(taken)).values(status="decided")
        )
        db.execute(insert(decisions), [row[0] for row in records])
        db.execute(insert(model_calls), [row[1] for row in records])
        db.execute(insert(work_times), [row[2] for row in records])
    assert client.post(f"/api/runs/{run_id}/finish").status_code == 200
    return run_id


def play_run(client, round_id, version, eval_set, right=20):
    """Run a whole evaluation with right claims right, and finish it."""
    run_id = start_run(client, round_id, version, eval_set)
    return play_out(client, run_id, eval_set, right)


def play_all_three(client, round_id, version, right=20):
    """Run a version's three evaluations: one on each set, then one more held out."""
    return [
        play_run(client, round_id, version, eval_set, right)
        for eval_set in ("evaluation", "held_out", "held_out")
    ]


def to_improving(client, round_id):
    response = client.post(f"/api/rounds/{round_id}/stage", json={"stage": "improving"})
    assert response.status_code == 200
    return response.json()


def change_body(
    instructions=BETTER, model="openai/gpt-6-luna", effort="low", reason="A rule"
):
    return {
        "kind": "change",
        "instructions": instructions,
        "model": model,
        "reasoning_effort": effort,
        "recipe": None,
        "reason": reason,
    }


def recipe_body(recipe="1. A better recipe.", reason="It went well"):
    return {
        "kind": "recipe",
        "instructions": None,
        "model": None,
        "reasoning_effort": None,
        "recipe": recipe,
        "reason": reason,
    }


def propose(client, round_id, body=None):
    return client.post(f"/api/rounds/{round_id}/proposals", json=body or change_body())


def decide(client, round_id, proposal_id, decision="approve", reason=""):
    return client.post(
        f"/api/rounds/{round_id}/proposals/{proposal_id}/decision",
        json={"decision": decision, "reason": reason, "handler": "Dana Whitfield"},
    )


def round_with_scores(client, right=15):
    """Open a round whose current version has its three evaluations."""
    round_id = create_round(client)
    play_all_three(client, round_id, 1, right)
    to_improving(client, round_id)
    return round_id


def approved_change(client, right=15, **change):
    """Open a round with its first evaluations done and a change approved."""
    round_id = round_with_scores(client, right)
    proposal = propose(client, round_id, change_body(**change)).json()["proposal_id"]
    assert decide(client, round_id, proposal).status_code == 200
    return round_id


def get_round(client, round_id):
    return client.get(f"/api/rounds/{round_id}").json()
