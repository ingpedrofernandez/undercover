import ast
import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.runnables.config import var_child_runnable_config

from agent import harness, improver, improver_api, rounds, service, stop, work
from agent.api import ApiError
from agent.tests.test_agent import ClaimAgent, StubModel, script
from agent.tests.test_tracing import SESSION, TAGS, named
from backend import agent_service
from backend.database import ROOT
from backend.tests.rounds_helpers import (
    BETTER,
    create_round,
    get_round,
    play_all_three,
    play_run,
    to_improving,
)
from backend.tests.tokens import signed_in

LUNA = "openai/gpt-6-luna"
NEW_RECIPE = "1. Read the results.\n2. Propose one general rule."


def tool_call(name, **args):
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": f"call-{uuid.uuid4()}"}],
    )


def change(instructions=BETTER, model=LUNA, effort="low", reason="A general rule"):
    return tool_call(
        "propose_change",
        instructions=instructions,
        model=model,
        reasoning_effort=effort,
        reason=reason,
    )


def new_recipe():
    return tool_call("propose_recipe", recipe=NEW_RECIPE, reason="It went well")


class Improver(StubModel):
    """A scripted improver that keeps the settings it was bound with."""

    bound: list = []

    def bind_tools(self, tools, **kwargs):
        self.bound.append(kwargs)
        return self


def scripted(*replies):
    return Improver(messages=iter([*replies, AIMessage("Done.")]), bound=[], prompts=[])


@pytest.fixture
def evaluations(client, monkeypatch):
    """Play a version's evaluations out quickly, noting how each was called."""
    rights = {1: 15, 2: 24}
    calls = []

    def evaluate(agents, eval_set, version, round_id):
        calls.append(
            {
                "agents": agents,
                "eval_set": eval_set,
                "version": version,
                "config": var_child_runnable_config.get(),
                "locked": service.ONE_RUN_AT_A_TIME.locked(),
            }
        )
        play_run(client, round_id, version, eval_set, rights.get(version, 15))

    monkeypatch.setattr(work, "evaluate_in_round", evaluate)
    return calls


def waiting_proposal(client, round_id):
    return next(
        p for p in get_round(client, round_id)["proposals"] if p["status"] == "waiting"
    )


def answer(client, round_id, model, decision="approve", reason=""):
    proposal = waiting_proposal(client, round_id)
    rounds.record_decision(
        round_id, proposal["proposal_id"], decision, reason, "Dana Whitfield"
    )
    rounds.resume(round_id, decision, reason, model)


def begin(model):
    round_id = rounds.open_round("Dana Whitfield")
    rounds.begin_work(round_id, model)
    return round_id


def imports_of(name):
    tree = ast.parse((ROOT / "agent" / name).read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            found |= {alias.name for alias in node.names} | {node.module}
        elif isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
    return found


def tool_messages(model):
    return [m for m in model.prompts[-1] if isinstance(m, ToolMessage)]


def test_the_improvers_tools_are_the_labs_four():
    assert [t.name for t in improver.IMPROVER_TOOLS] == [
        "read_results",
        "propose_change",
        "run_evaluation",
        "propose_recipe",
    ]


def test_only_the_improvers_side_reaches_its_client():
    users = {
        path.name
        for path in (ROOT / "agent").glob("*.py")
        if "improver_api" in imports_of(path.name)
    }
    assert users == {"improver.py", "rounds.py"}
    for name in ("tools.py", "harness.py", "dispatcher.py"):
        assert not {"improver", "improver_api", "rounds"} & imports_of(name)


def test_the_improvers_model(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    luna = improver.improver_model()
    assert (luna.model_name, luna.reasoning_effort) == (LUNA, "medium")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    free = improver.improver_model()
    assert (free.model_name, free.reasoning_effort) == ("openrouter/free", None)


def test_the_improvers_replies_hold_one_tool_call(client, evaluations):
    model = scripted(tool_call("read_results"))
    begin(model)
    assert all(bound["parallel_tool_calls"] is False for bound in model.bound)


def test_its_instructions_wrap_the_recipe_and_set_the_limits():
    text = improver.INSTRUCTIONS.format(recipe="THE RECIPE")
    assert text.endswith("THE RECIPE\n")
    for words in (
        "policy wording",
        "claims manual",
        "earlier claims",
        "working out a payout",
        "never names a claim",
    ):
        assert words in " ".join(text.split())


def test_a_whole_round(client, evaluations):
    model = scripted(
        tool_call("read_results"), change(), tool_call("run_evaluation"), new_recipe()
    )
    round_id = begin(model)
    assert [c["version"] for c in evaluations] == [1, 1, 1]
    found = get_round(client, round_id)
    assert found["stage"] == "waiting_for_change"
    assert found["scores_before"]["accuracy"] == pytest.approx(15 / 25)
    assert client.get("/api/versions").json()[0]["version"] == 1

    answer(client, round_id, model)
    assert [c["version"] for c in evaluations[3:]] == [2, 2, 2]
    assert [c["eval_set"] for c in evaluations[3:]] == [
        "evaluation",
        "held_out",
        "held_out",
    ]
    assert all(c["config"] is None for c in evaluations[3:])
    assert all(c["agents"] == 25 for c in evaluations)
    found = get_round(client, round_id)
    assert found["stage"] == "waiting_for_recipe"
    assert found["verdict"] == "kept"
    assert client.get("/api/configuration/current").json()["version"] == 2

    answer(client, round_id, model)
    found = get_round(client, round_id)
    assert found["stage"] == "finished"
    assert found["recipe_version"] == 1
    assert found["settings"]["round_agents"] == 25
    assert found["tried_version"] == 2
    assert found["reason"] == "A general rule"
    assert found["scores_after"]["accuracy"] == pytest.approx(24 / 25)
    assert found["why"] == "accuracy improved"
    assert [p["decided_by"] for p in found["proposals"]] == ["Dana Whitfield"] * 2
    assert found["cost"] > 0
    assert client.get("/api/recipes").json()[0]["recipe"] == NEW_RECIPE


def test_a_version_with_scores_needs_no_first_evaluations(client, evaluations):
    first = create_round(client)
    play_all_three(client, first, 1, right=15)
    to_improving(client, first)
    client.post(f"/api/rounds/{first}/finish")
    round_id = begin(scripted())
    assert evaluations == []
    assert get_round(client, round_id)["stage"] == "finished"


def test_a_rejections_reason_reaches_the_improver(client, evaluations):
    model = scripted(change(), change(instructions="A narrower rule."))
    round_id = begin(model)
    answer(client, round_id, model, "reject", "This rule is too broad")
    [message] = tool_messages(model)
    assert "This rule is too broad" in message.text
    found = get_round(client, round_id)
    assert found["stage"] == "waiting_for_change"
    assert [p["status"] for p in found["proposals"]] == ["rejected", "waiting"]
    assert found["proposals"][0]["rejection"] == "This rule is too broad"


def test_a_proposal_outside_the_models_goes_back_to_the_improver(client, evaluations):
    model = scripted(change(model="anthropic/some-model"), change())
    round_id = begin(model)
    found = get_round(client, round_id)
    assert found["stage"] == "waiting_for_change"
    [proposal] = found["proposals"]
    assert proposal["model"] == LUNA
    [refusal] = tool_messages(model)
    assert "anthropic/some-model at low isn't allowed" in refusal.text


def test_an_improver_that_proposes_nothing_finishes_with_no_version(
    client, evaluations
):
    round_id = begin(scripted(tool_call("read_results")))
    found = get_round(client, round_id)
    assert found["stage"] == "finished"
    assert found["tried_version"] is None
    assert found["verdict"] is None


def test_an_improver_that_ends_without_evaluating_has_its_version_rolled_back(
    client, evaluations
):
    model = scripted(change())
    round_id = begin(model)
    answer(client, round_id, model)
    found = get_round(client, round_id)
    assert found["stage"] == "finished"
    assert found["verdict"] == "rolled_back"
    assert found["why"] == "it was approved but never evaluated"
    assert client.get("/api/configuration/current").json()["version"] == 1


def test_an_approval_while_a_dispatch_runs_is_refused(client, evaluations):
    model = scripted(change())
    round_id = begin(model)
    proposal = waiting_proposal(client, round_id)
    agent = TestClient(service.app)
    service.take("A dispatch")
    try:
        response = agent.post(
            f"/api/rounds/{round_id}/proposals/{proposal['proposal_id']}/decide",
            json={"decision": "approve", "reason": "", "handler": "Dana Whitfield"},
        )
    finally:
        service.release()
    assert response.status_code == 409
    assert response.json()["detail"] == "A dispatch is already running"
    found = get_round(client, round_id)
    assert found["stage"] == "waiting_for_change"
    assert found["proposals"][0]["status"] == "waiting"
    assert len(client.get("/api/versions").json()) == 1


def test_the_backend_passes_on_a_refused_decision(client, monkeypatch, evaluations):
    model = scripted(change())
    round_id = begin(model)
    proposal = waiting_proposal(client, round_id)
    monkeypatch.setattr(agent_service, "client", lambda: TestClient(service.app))
    monkeypatch.setattr(harness, "pool", lambda: None)
    service.take("A dispatch")
    try:
        response = client.post(
            f"/api/rounds/{round_id}/proposals/{proposal['proposal_id']}/decide",
            json={"decision": "approve", "reason": ""},
            headers=signed_in(),
        )
    finally:
        service.release()
    assert response.status_code == 409
    assert response.json()["detail"] == "A dispatch is already running"


def test_a_decision_through_the_service_resumes_the_improver(
    client, monkeypatch, evaluations
):
    model = scripted(change())
    monkeypatch.setattr(improver, "improver_model", lambda: model)
    agent = TestClient(service.app)
    assert (
        agent.post("/api/rounds", json={"started_by": "Dana Whitfield"}).status_code
        == 202
    )
    [found] = client.get("/api/rounds").json()
    assert found["started_by"] == "Dana Whitfield"
    assert found["stage"] == "waiting_for_change"
    assert not service.ONE_RUN_AT_A_TIME.locked()
    proposal = found["proposals"][0]["proposal_id"]
    response = agent.post(
        f"/api/rounds/{found['round_id']}/proposals/{proposal}/decide",
        json={"decision": "approve", "reason": "", "handler": "Dana Whitfield"},
    )
    assert response.status_code == 202
    assert not service.ONE_RUN_AT_A_TIME.locked()
    assert get_round(client, found["round_id"])["stage"] == "finished"


def test_a_stale_decision_through_the_service_is_refused(client, evaluations):
    model = scripted(change())
    round_id = begin(model)
    proposal = waiting_proposal(client, round_id)["proposal_id"]
    client.post(f"/api/rounds/{round_id}/stop", headers=signed_in())
    response = TestClient(service.app).post(
        f"/api/rounds/{round_id}/proposals/{proposal}/decide",
        json={"decision": "approve", "reason": "", "handler": "Dana Whitfield"},
    )
    assert response.status_code == 409
    assert not service.ONE_RUN_AT_A_TIME.locked()


def test_a_second_open_round_is_refused_by_the_service(client, evaluations):
    begin(scripted(change()))
    response = TestClient(service.app).post(
        "/api/rounds", json={"started_by": "Dana Whitfield"}
    )
    assert response.status_code == 409
    assert "is still open" in response.json()["detail"]
    assert not service.ONE_RUN_AT_A_TIME.locked()


def test_a_dispatch_can_run_while_a_round_waits(client, agents, evaluations):
    begin(scripted(change()))
    agent = TestClient(service.app)
    assert agent.post("/api/dispatches", json={"agents": 3}).status_code == 202
    assert client.get("/api/dispatches/latest").json()["status"] == "finished"


def test_a_start_during_a_stretch_is_refused_naming_the_round(client):
    round_id = create_round(client)
    service.take(service.round_name(round_id))
    try:
        response = TestClient(service.app).post("/api/dispatches", json={"agents": 3})
    finally:
        service.release()
    assert response.status_code == 409
    assert response.json()["detail"] == f"Round {round_id} is already running"


def test_the_improvers_evaluations_run_inside_its_stretch(
    client, monkeypatch, evaluations
):
    model = scripted()
    monkeypatch.setattr(improver, "improver_model", lambda: model)
    agent = TestClient(service.app)
    assert (
        agent.post("/api/rounds", json={"started_by": "Dana Whitfield"}).status_code
        == 202
    )
    assert [c["locked"] for c in evaluations] == [True, True, True]


class StoppingAgent(ClaimAgent):
    """A claim agent's model that stops the round on its fourth call."""

    tally: Any = None
    halt: Any = None

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        self.tally["calls"] += 1
        if self.tally["calls"] == 4:
            self.halt()
        return super()._generate(messages, stop, run_manager, **kwargs)


def test_a_stop_during_an_evaluation_starts_no_more_work(
    client, agents, monkeypatch, capsys
):
    settings = client.get("/api/settings").json() | {"round_agents": 1}
    client.put("/api/settings", json=settings, headers=signed_in())
    monkeypatch.setattr(agent_service, "stop_round", lambda _: stop.signal())
    tally = {"calls": 0}
    round_id = {}

    def halt():
        client.post(f"/api/rounds/{round_id['id']}/stop", headers=signed_in())

    monkeypatch.setattr(
        harness,
        "model",
        lambda *_: StoppingAgent(
            messages=iter([]), plan=agents, tally=tally, halt=halt
        ),
    )
    stop.clear()
    round_id["id"] = rounds.open_round("Dana Whitfield")
    rounds.begin_work(round_id["id"], scripted())
    stop.clear()

    assert tally["calls"] == 4
    found = get_round(client, round_id["id"])
    assert found["stage"] == "stopped"
    assert client.get("/api/configuration/current").json()["version"] == 1
    [evaluation] = client.get("/api/evaluations").json()
    assert evaluation["status"] == "stopped"
    assert evaluation["stopped_because"] == "The round was stopped"
    assert not service.ONE_RUN_AT_A_TIME.locked()


def test_a_stop_reaches_only_the_round_at_work(client):
    round_id = create_round(client)
    agent = TestClient(service.app)
    stop.clear()
    agent.post(f"/api/rounds/{round_id}/stop")
    assert not stop.is_stopped()
    service.take(service.round_name(round_id))
    try:
        agent.post(f"/api/rounds/{round_id}/stop")
        assert stop.is_stopped()
    finally:
        service.release()
        stop.clear()


def test_a_round_waiting_for_approval_survives_a_restart(
    client, monkeypatch, evaluations, capsys
):
    model = scripted(change(), tool_call("run_evaluation"))
    round_id = begin(model)
    monkeypatch.setattr(harness, "pool", lambda: None)
    with TestClient(service.app):
        pass
    assert get_round(client, round_id)["stage"] == "waiting_for_change"
    answer(client, round_id, model)
    found = get_round(client, round_id)
    assert found["stage"] == "finished"
    assert found["verdict"] == "kept"


def test_a_round_that_was_working_is_stopped_by_a_restart(client, monkeypatch, capsys):
    round_id = create_round(client)
    monkeypatch.setattr(harness, "pool", lambda: None)
    with TestClient(service.app):
        pass
    found = get_round(client, round_id)
    assert found["stage"] == "stopped"
    assert found["stopped_by"] == "a restart"
    assert f"Round {round_id} was stopped by a restart" in capsys.readouterr().out


def test_an_evaluation_refused_for_its_estimate_runs_no_claim(client, evaluations):
    model = scripted(change(), tool_call("run_evaluation"))
    round_id = begin(model)
    spent = get_round(client, round_id)["cost"]
    client.post(
        f"/api/rounds/{round_id}/improver-calls",
        json={"input_tokens": 1, "output_tokens": 1, "cost": 0.49 - spent},
    )
    before = len(evaluations)
    answer(client, round_id, model)
    assert len(evaluations) == before
    found = get_round(client, round_id)
    assert found["verdict"] == "rolled_back"
    assert "could cost about" in found["why"]
    assert any("Refused:" in m.text for m in tool_messages(model))


def test_each_round_has_its_own_thread_and_evaluations_save_nothing_there(
    client, evaluations, checkpointer
):
    model = scripted()
    first = begin(model)
    second = begin(scripted())
    one, two = get_round(client, first), get_round(client, second)
    assert one["thread_id"] != two["thread_id"]
    saved = list(checkpointer.list({"configurable": {"thread_id": one["thread_id"]}}))
    assert saved
    namespaces = {c.config["configurable"]["checkpoint_ns"] for c in saved}
    assert namespaces == {""}


def test_a_real_evaluation_in_a_round_saves_nothing_in_the_improvers_thread(
    client, agents, checkpointer, capsys
):
    settings = client.get("/api/settings").json() | {"round_agents": 5}
    client.put("/api/settings", json=settings, headers=signed_in())
    model = scripted(tool_call("read_results"))
    round_id = begin(model)
    found = get_round(client, round_id)
    assert found["stage"] == "finished"
    assert found["evaluations_done"] == 3
    saved = list(checkpointer.list({"configurable": {"thread_id": found["thread_id"]}}))
    assert all("work_claim" not in (c.metadata.get("writes") or {}) for c in saved)
    assert client.get("/api/evaluations").json()[0]["round_id"] == round_id


def test_the_improvers_work_is_in_one_session_named_after_the_round(
    client, evaluations, spans
):
    model = scripted(change())
    round_id = begin(model)
    answer(client, round_id, model)
    traced = spans()
    thread_id = get_round(client, round_id)["thread_id"]
    stretches = named(traced, "improver-round")
    assert len(stretches) == 2
    assert {s.attributes[SESSION] for s in stretches} == {
        f"improvement-round-{round_id}:{thread_id}"
    }


def test_a_claim_in_a_round_is_tagged_with_its_run_and_round(client, spans):
    round_id = create_round(client)
    run_id = client.post(
        "/api/evaluations",
        json={
            "agents": 1,
            "eval_set": "evaluation",
            "tiny": True,
            "version": 1,
            "round_id": round_id,
        },
    ).json()["run_id"]
    claim_id = client.post(f"/api/runs/{run_id}/claims", json={"skip": []}).json()[0]
    harness.work_claim(
        claim_id,
        run_id,
        script(claim_id, "POL-2001", "CUS-3001", "decline", 0),
        round_id=round_id,
    )
    [agent] = named(spans(), "claim-agent")
    assert set(agent.attributes[TAGS]) == {f"run-{run_id}", f"round-{round_id}"}


def test_a_broken_stretch_stops_the_round(client, evaluations, capsys):
    class Broken(Improver):
        def _generate(self, messages, stop=None, run_manager=None, **kwargs):
            raise RuntimeError("The improver broke")

    round_id = begin(Broken(messages=iter([]), bound=[], prompts=[]))
    found = get_round(client, round_id)
    assert found["stage"] == "stopped"
    assert f"Round {round_id} stopped after an error" in capsys.readouterr().out


def test_a_proposal_the_backend_refuses_goes_back_to_the_improver(client, evaluations):
    model = scripted(new_recipe(), tool_call("read_results"))
    round_id = begin(model)
    assert get_round(client, round_id)["stage"] == "finished"
    assert any("after the verdict" in m.text for m in tool_messages(model))


def test_the_improver_doesnt_call_the_model_after_the_limit(client, evaluations):
    model = scripted(tool_call("read_results"), tool_call("read_results"))
    round_id = rounds.open_round("Dana Whitfield")
    play_all_three(client, round_id, 1, right=15)
    to_improving(client, round_id)
    spent = get_round(client, round_id)["cost"]
    client.post(
        f"/api/rounds/{round_id}/improver-calls",
        json={"input_tokens": 1, "output_tokens": 1, "cost": 0.5 - spent},
    )
    rounds.advance(round_id, {"messages": [HumanMessage("Go")]}, model)
    assert model.prompts == []
    assert get_round(client, round_id)["stage"] == "finished"


def test_a_refused_tool_call_goes_back_as_a_message(client, evaluations):
    model = scripted(tool_call("run_evaluation"))
    round_id = begin(model)
    assert get_round(client, round_id)["stage"] == "finished"
    assert any("no new version" in m.text for m in tool_messages(model))


def test_the_improvers_client_reports_a_refusal(client):
    with pytest.raises(ApiError) as refused:
        improver_api.get_round(99)
    assert refused.value.status == 404
    assert refused.value.detail == "Round 99 not found"
