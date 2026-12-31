import inspect

import pytest

from agent import api, dispatcher, harness, service, work
from agent.tests.service_client import service_client
from agent.tests.test_agent import ClaimAgent, script
from backend.tests.test_configuration import add_version


def all_but(client, kept):
    return [
        c["claim_id"]
        for c in client.get("/api/claims").json()
        if c["claim_id"] not in kept
    ]


def test_a_runs_claim_agents_use_its_versions_model_and_effort(
    client, agents, monkeypatch
):
    add_version(2, "Newer rules", "google/gemini-3.5-flash-lite", "minimal")
    built = []

    def build(name, effort):
        built.append((name, effort))
        return ClaimAgent(messages=iter([]), plan=agents)

    monkeypatch.setattr(harness, "model", build)
    work.dispatch(3, all_but(client, ["CLM-1003"]))
    found = client.get("/api/dispatches/latest").json()
    assert found["version"] == 2
    assert found["model"] == "google/gemini-3.5-flash-lite"
    assert found["reasoning_effort"] == "minimal"
    assert set(built) == {("google/gemini-3.5-flash-lite", "minimal")}


def test_a_claim_agent_gets_its_versions_instructions(client):
    add_version(2, "Newer rules", "openai/gpt-6-luna", "low")
    stub = script("CLM-1003", "POL-2003", "CUS-3003", "refer", 0)
    harness.work_claim("CLM-1003", None, stub)
    assert stub.prompts[0][0].content == "Newer rules"


def test_an_older_version_can_be_run_while_another_is_current(client):
    older = client.get("/api/configuration/current").json()
    add_version(2, "Newer rules", "openai/gpt-6-luna", "low")
    stub = script("CLM-1003", "POL-2003", "CUS-3003", "refer", 0)
    harness.work_claim("CLM-1003", None, stub, configuration=older)
    assert stub.prompts[0][0].content == older["instructions"]
    assert client.get("/api/configuration/current").json()["version"] == 2


def test_the_agent_cant_read_the_scoreboard():
    names = {name for name, _ in inspect.getmembers(api, inspect.isfunction)}
    forbidden = ("evaluations", "score", "handler_decision", "start_dispatch")
    assert not [n for n in names if any(word in n for word in forbidden)]
    assert "list_evaluations" not in names
    assert "get_evaluation" not in names
    assert "start_evaluation" not in names


@pytest.mark.parametrize(
    ("run", "kind"),
    [
        (lambda: work.dispatch(3, []), "dispatch"),
        (lambda: work.evaluate(5, "evaluation", True), "evaluation"),
    ],
)
def test_a_run_whose_work_raises_is_stopped(client, monkeypatch, capsys, run, kind):
    def broken(*_):
        raise RuntimeError("The dispatcher broke")

    monkeypatch.setattr(dispatcher, "run", broken)
    run()
    path = "/api/dispatches/latest" if kind == "dispatch" else "/api/evaluations/1"
    found = client.get(path).json()
    assert found["status"] == "stopped"
    assert found["stopped_because"] == "RuntimeError: The dispatcher broke"
    assert "stopped: RuntimeError: The dispatcher broke" in capsys.readouterr().out


def test_the_one_run_lock_is_released_after_a_failed_run(client, monkeypatch, capsys):
    def broken(*_):
        raise RuntimeError("The dispatcher broke")

    monkeypatch.setattr(dispatcher, "run", broken)
    agent = service_client()
    assert agent.post("/api/dispatches", json={"agents": 3}).status_code == 202
    assert not service.ONE_RUN_AT_A_TIME.locked()
    assert client.get("/api/dispatches/latest").json()["status"] == "stopped"
