import asyncio
import json
import time

import pytest
from sqlalchemy import event, select

from backend import judge
from backend.database import (
    CONNECTION_SLOTS,
    CONNECTIONS,
    ROOT,
    engine,
    handler_decisions,
)
from backend.tests.stub_judge import JUDGE_COST, answer
from backend.tests.test_evaluations import create_evaluation
from backend.tests.test_runs import create_dispatch
from backend.tests.test_workflow import decide, start


def play(client, tiny=True, eval_set="evaluation", decided=True):
    """Create an evaluation and have the agent decide its first claim, or none."""
    run_id = create_evaluation(client, eval_set=eval_set, tiny=tiny)
    claim_id = client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).json()[0]
    if decided:
        start(client, claim_id)
        decide(client, claim_id, "decline", 0)
    return run_id, claim_id


def finish(client, run_id):
    response = client.post(f"/api/runs/{run_id}/finish")
    assert response.status_code == 200
    return client.get(f"/api/evaluations/{run_id}").json()


def by_id(evaluation, claim_id):
    return next(c for c in evaluation["claims"] if c["claim_id"] == claim_id)


def test_seeding_stores_a_reason_and_reference_for_every_decision():
    with engine().connect() as db:
        rows = db.execute(select(handler_decisions)).mappings().all()
    assert len(rows) == 50
    assert all(row["reason"] and row["reference"] for row in rows)


def test_nothing_in_the_agent_reads_the_handlers_decisions():
    for path in (ROOT / "agent").glob("*.py"):
        assert "handler_decisions" not in path.read_text(encoding="utf-8")


def test_the_judge_gets_both_answers_and_the_three_questions(
    client, stub_judge, monkeypatch
):
    monkeypatch.setenv("JUDGE_URL", "http://judge.example")
    run_id, claim_id = play(client)
    finish(client, run_id)
    [call] = stub_judge.calls
    source = claim_id.rsplit("-", 1)[0]
    key = {
        d["claim_id"]: d
        for d in json.loads(
            (ROOT / "data/evals/decisions.json").read_text(encoding="utf-8")
        )
    }[source]
    assert call["state"] == {
        "handler": {
            "decision": key["decision"],
            "reason": key["reason"],
            "reference": key["reference"],
        },
        "agent": {
            "decision": "decline",
            "rationale": "The delay was covered.",
            "section": "Section 3, Trip Delay",
        },
    }
    assert set(call["questions"]) == {"grade", "same_grounds", "same_section"}
    assert "agent.section" in call["questions"]["same_section"]["instructions"]
    assert call["model"] == "typesafe/jev-1.13"
    assert call["retries"] is None
    assert call["timeout_ms"] == 10_000
    assert call["server_url"] == "http://judge.example"
    assert judge.JUDGE_SECONDS == 10


def test_the_address_defaults_to_openrouter(client, stub_judge):
    run_id, _ = play(client)
    finish(client, run_id)
    assert stub_judge.calls[0]["server_url"] == "https://openrouter.ai"


def test_the_score_is_jevs_and_the_letter_the_most_likely_level(client, stub_judge):
    async def rounds_to_c(_):
        return answer(score=1.4, probabilities={"0": 0.5, "1": 0.3, "2": 0.1, "3": 0.1})

    stub_judge.reply = rounds_to_c
    run_id, claim_id = play(client)
    found = by_id(finish(client, run_id), claim_id)
    assert found["grade"] == 1.4
    assert found["letter"] == "F"


def test_the_checks_are_kept_as_probabilities(client):
    run_id, claim_id = play(client)
    found = by_id(finish(client, run_id), claim_id)
    assert found["same_grounds"] == 0.9
    assert found["same_section"] == 0.2


def test_an_undecided_claim_gets_an_f_without_asking_the_judge(client, stub_judge):
    run_id, claim_id = play(client, decided=False)
    found = by_id(finish(client, run_id), claim_id)
    assert (found["grade"], found["letter"]) == (0, "F")
    assert (found["same_grounds"], found["same_section"]) == (0, 0)
    assert stub_judge.calls == []


def test_a_failed_call_is_not_graded_and_left_out_of_the_average(client, stub_judge):
    async def fails_on_the_second(_):
        if len(stub_judge.calls) == 2:
            raise RuntimeError("The endpoint failed")
        return answer(score=3, probabilities={"3": 1.0})

    stub_judge.reply = fails_on_the_second
    run_id = create_evaluation(client)
    taken = client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).json()
    for claim_id in taken[:2]:
        start(client, claim_id)
        decide(client, claim_id, "decline", 0)
    found = finish(client, run_id)
    graded = [c for c in found["claims"] if c["letter"] == "A"]
    missing = [c for c in found["claims"] if c["letter"] is None]
    assert len(graded) == 1
    assert len(missing) == 1
    assert missing[0]["grade"] is None
    assert found["measures"]["grade"] == pytest.approx((3 + 0 + 0 + 0) / 4)


def test_a_run_with_no_graded_claims_has_no_grade(client, stub_judge):
    async def fails(_):
        raise RuntimeError("The endpoint failed")

    stub_judge.reply = fails
    run_id = create_evaluation(client)
    taken = client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).json()
    for claim_id in taken:
        start(client, claim_id)
        decide(client, claim_id, "decline", 0)
    assert finish(client, run_id)["measures"]["grade"] is None


def test_with_model_name_set_no_claim_is_graded(client, stub_judge, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    run_id, _ = play(client)
    found = finish(client, run_id)
    assert stub_judge.calls == []
    assert all(c["letter"] is None for c in found["claims"])
    assert found["measures"]["grade"] is None


def test_a_judge_that_never_answers_doesnt_hold_up_finishing(
    client, stub_judge, monkeypatch
):
    monkeypatch.setattr(judge, "JUDGE_SECONDS", 0.2)
    free = []

    async def never(_):
        free.append(CONNECTION_SLOTS.value)
        await asyncio.sleep(60)

    stub_judge.reply = never
    run_id = create_evaluation(client, tiny=False, agents=25)
    taken = client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).json()
    assert len(taken) == 25
    for claim_id in taken:
        start(client, claim_id)
        decide(client, claim_id, "decline", 0)
    started = time.monotonic()
    found = finish(client, run_id)
    assert time.monotonic() - started < 2
    assert free == [CONNECTIONS] * 25
    assert all(c["letter"] is None for c in found["claims"])


def test_the_judges_cost_is_apart_from_the_claim_agents(client):
    run_id, claim_id = play(client)
    client.post(
        f"/api/claims/{claim_id}/model-calls",
        json={"run_id": run_id, "input_tokens": 10, "output_tokens": 5, "cost": 0.01},
    )
    found = finish(client, run_id)
    assert found["judge_cost"] == pytest.approx(JUDGE_COST)
    assert found["measures"]["cost_per_claim"] == pytest.approx(0.01 / 5)


@pytest.mark.parametrize("eval_set", ["evaluation", "held_out"])
def test_an_evaluation_holds_no_handlers_reason_or_reference(client, eval_set):
    run_id, _ = play(client, eval_set=eval_set)
    text = json.dumps(finish(client, run_id))
    name = "decisions.json" if eval_set == "evaluation" else "held_out_decisions.json"
    labels = json.loads((ROOT / "data/evals" / name).read_text(encoding="utf-8"))
    for label in labels:
        assert label["reason"] not in text
        assert label["reference"] not in text


def test_a_dispatch_is_not_graded(client, stub_judge):
    run_id = create_dispatch(client)
    assert client.post(f"/api/runs/{run_id}/finish").status_code == 200
    assert stub_judge.calls == []


def test_a_stopped_run_is_not_graded(client, stub_judge):
    run_id, _ = play(client)
    client.post(f"/api/runs/{run_id}/stop", json={"reason": "Stopped by a test"})
    assert client.post(f"/api/runs/{run_id}/finish").status_code == 409
    assert stub_judge.calls == []
    found = client.get(f"/api/evaluations/{run_id}").json()
    assert found["status"] == "stopped"
    assert found["stopped_because"] == "Stopped by a test"
    assert found["measures"]["grade"] is None


def count_queries(client):
    seen = []

    def note(_conn, _cursor, statement, *_):
        seen.append(statement)

    event.listen(engine(), "before_cursor_execute", note)
    client.get("/api/evaluations")
    event.remove(engine(), "before_cursor_execute", note)
    return len(seen)


def test_the_scoreboard_makes_the_same_queries_for_one_evaluation_as_ten(client):
    create_evaluation(client)
    one = count_queries(client)
    for _ in range(9):
        create_evaluation(client)
    assert count_queries(client) == one
    assert len(client.get("/api/evaluations").json()) == 10
