from sqlalchemy import insert

from backend.database import ROOT, configuration_versions, engine, recipe_versions
from backend.diffs import line_diff
from backend.seed import seed
from backend.tests.test_runs import create_dispatch

WHEN = "2026-11-22T10:00:00+00:00"


def add_version(version, instructions, model, effort, status="kept"):
    """Add a version of the configuration, as an approved proposal will."""
    with engine().begin() as db:
        db.execute(
            insert(configuration_versions).values(
                version=version,
                instructions=instructions,
                model=model,
                reasoning_effort=effort,
                based_on=1,
                reason="A better rule",
                proposed_by="Improver",
                approved_by="Dana Whitfield",
                approved_at=WHEN,
                round_id=1,
                status=status,
            )
        )


def add_recipe(version, recipe):
    """Add a version of the recipe, as an approved proposal will."""
    with engine().begin() as db:
        db.execute(
            insert(recipe_versions).values(
                version=version,
                recipe=recipe,
                based_on=version - 1,
                reason="A better recipe",
                proposed_by="Improver",
                approved_by="Dana Whitfield",
                approved_at=WHEN,
                round_id=1,
            )
        )


def kinds(lines):
    return [(line.kind, line.text) for line in lines]


def test_seeding_makes_version_1_of_the_configuration_and_recipe(client):
    instructions = (ROOT / "backend/instructions/claim.md").read_text(encoding="utf-8")
    recipe = (ROOT / "backend/instructions/recipe.md").read_text(encoding="utf-8")
    current = client.get("/api/configuration/current").json()
    assert current == {
        "version": 1,
        "instructions": instructions,
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
    }
    [version] = client.get("/api/versions").json()
    assert version["status"] == "kept"
    assert version["current"] is True
    assert version["based_on"] is None
    [first] = client.get("/api/recipes").json()
    assert first["version"] == 1
    assert first["recipe"] == recipe


def test_seeding_again_returns_everything_to_version_1(client):
    add_version(2, "Newer", "openai/gpt-6-luna", "low")
    add_recipe(2, "A newer recipe")
    seed()
    assert [v["version"] for v in client.get("/api/versions").json()] == [1]
    assert [r["version"] for r in client.get("/api/recipes").json()] == [1]


def test_with_model_name_set_a_version_runs_on_that_model(client, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    current = client.get("/api/configuration/current").json()
    assert (current["model"], current["reasoning_effort"]) == (
        "openrouter/free",
        "default",
    )


def test_a_dispatch_and_an_evaluation_record_their_version(client):
    run_id = create_dispatch(client)
    dispatch = client.get("/api/dispatches/latest").json()
    assert dispatch["run_id"] == run_id
    assert dispatch["version"] == 1
    assert dispatch["model"] == "openai/gpt-6-luna"
    assert dispatch["reasoning_effort"] == "low"
    body = {
        "agents": 5,
        "eval_set": "evaluation",
        "tiny": True,
        "version": 1,
        "round_id": None,
    }
    evaluation = client.post("/api/evaluations", json=body).json()
    assert evaluation["version"] == 1
    assert evaluation["round_id"] is None
    assert evaluation["model"] == "openai/gpt-6-luna"


def test_a_dispatch_or_scoreboard_evaluation_must_use_the_current_version(client):
    add_version(2, "Newer", "openai/gpt-6-luna", "low")
    dispatch = client.post("/api/dispatches", json={"agents": 3, "version": 1})
    assert dispatch.status_code == 409
    body = {
        "agents": 5,
        "eval_set": "evaluation",
        "tiny": True,
        "version": 1,
        "round_id": None,
    }
    assert client.post("/api/evaluations", json=body).status_code == 409


def test_a_runs_configuration_is_the_version_it_used(client):
    run_id = create_dispatch(client)
    add_version(2, "Newer", "google/gemini-3.5-flash-lite", "minimal")
    found = client.get(f"/api/runs/{run_id}/configuration").json()
    assert found["version"] == 1
    assert found["model"] == "openai/gpt-6-luna"
    assert client.get("/api/configuration/current").json()["version"] == 2


def test_the_configuration_the_agent_reads_holds_no_score(client):
    run_id = create_dispatch(client)
    fields = {"version", "instructions", "model", "reasoning_effort"}
    assert set(client.get("/api/configuration/current").json()) == fields
    assert set(client.get(f"/api/runs/{run_id}/configuration").json()) == fields


def test_a_version_shows_what_it_changed(client):
    original = client.get("/api/configuration/current").json()["instructions"]
    add_version(2, f"{original}A new rule.", "google/gemini-3.5-flash-lite", "minimal")
    found = client.get("/api/versions/2").json()
    assert found["current"] is True
    assert found["reason"] == "A better rule"
    assert found["approved_by"] == "Dana Whitfield"
    assert found["model_before"] == "openai/gpt-6-luna"
    assert found["reasoning_effort_before"] == "low"
    assert [line for line in found["diff"] if line["kind"] != "unchanged"] == [
        {"kind": "added", "text": "A new rule."}
    ]
    first = client.get("/api/versions/1").json()
    assert first["current"] is False
    assert first["model_before"] is None
    assert {line["kind"] for line in first["diff"]} == {"added"}


def test_a_recipe_version_shows_what_it_changed(client):
    add_recipe(2, "1. Read the results.\n2. Think first.")
    found = client.get("/api/recipes/2").json()
    assert {"kind": "added", "text": "2. Think first."} in found["diff"]
    assert any(line["kind"] == "removed" for line in found["diff"])
    assert [r["version"] for r in client.get("/api/recipes").json()] == [2, 1]


def test_an_unknown_version_or_recipe_is_not_found(client):
    assert client.get("/api/versions/9").status_code == 404
    assert client.get("/api/recipes/9").status_code == 404


def test_a_diff_marks_added_removed_and_unchanged_lines():
    before = "keep one\nchange me\nkeep two\ndrop me"
    after = "keep one\nchanged\nkeep two\nadded at the end"
    assert kinds(line_diff(before, after)) == [
        ("unchanged", "keep one"),
        ("removed", "change me"),
        ("added", "changed"),
        ("unchanged", "keep two"),
        ("removed", "drop me"),
        ("added", "added at the end"),
    ]


def test_a_diff_of_equal_or_empty_texts():
    assert kinds(line_diff("same", "same")) == [("unchanged", "same")]
    assert kinds(line_diff("", "new")) == [("added", "new")]
    assert kinds(line_diff("old", "")) == [("removed", "old")]
