"""A round's records: finding it, changing it, and building what the API returns."""

import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, select, update

from backend.database import (
    configuration_versions,
    recipe_versions,
    round_proposals,
    rounds,
)
from backend.diffs import line_diff
from backend.models import Proposal, Round, Scores, SettingsValues, VersionScores
from backend.spending import spent_by_round
from backend.version_scores import all_version_scores

CLOSED = ("finished", "stopped")
WORKING = ("first_evaluations", "improving", "evaluating", "verdict")
EVALUATIONS = 3


def find_round(db: Connection, round_id: int) -> RowMapping:
    """Return one round's row, or raise a 404."""
    row = (
        db.execute(select(rounds).where(rounds.c.round_id == round_id))
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, f"Round {round_id} not found")
    return row


def open_round(db: Connection, round_id: int) -> RowMapping:
    """Return a round that is still open, or refuse anything it would record."""
    row = find_round(db, round_id)
    if row["stage"] in CLOSED:
        raise HTTPException(409, f"Round {round_id} is {row['stage']}")
    return row


def check_none_open(db: Connection) -> None:
    """Refuse, with a 409, while a round is open."""
    found = db.execute(
        select(rounds.c.round_id).where(rounds.c.stage.not_in(CLOSED))
    ).first()
    if found is not None:
        raise HTTPException(409, f"Round {found.round_id} is still open")


def set_round(db: Connection, round_id: int, **values: Any) -> None:
    """Change a round's record."""
    db.execute(update(rounds).where(rounds.c.round_id == round_id).values(**values))


def round_settings(row: RowMapping) -> SettingsValues:
    """Return the settings a round works to, as they stood when it started."""
    return SettingsValues(**json.loads(row["settings"]))


def stored_scores(text: str | None) -> Scores | None:
    """Read scores saved on a round."""
    return None if text is None else Scores(**json.loads(text))


def to_proposal(
    row: RowMapping,
    base: RowMapping,
    recipe: str,
) -> Proposal:
    """Build a proposal with what it would change."""
    record = json.loads(row["record"])
    fields = {name: row[name] for name in Proposal.model_fields if name in row}
    if row["kind"] == "recipe":
        return Proposal(
            **fields,
            model=None,
            reasoning_effort=None,
            model_before=None,
            reasoning_effort_before=None,
            diff=line_diff(recipe, record["recipe"]),
        )
    return Proposal(
        **fields,
        model=record["model"],
        reasoning_effort=record["reasoning_effort"],
        model_before=base["model"],
        reasoning_effort_before=base["reasoning_effort"],
        diff=line_diff(base["instructions"], record["instructions"]),
    )


def evaluations_done(row: RowMapping, scores: dict[int, VersionScores]) -> int:
    """Count the evaluations finished on the version the round is working on."""
    version = row["tried_version"] or row["base_version"]
    found = scores.get(version)
    if found is None:
        return 0
    return min(EVALUATIONS, found.evaluation_runs + found.held_out_runs)


def to_rounds(db: Connection, rows: list[RowMapping]) -> list[Round]:
    """Build rounds with their proposals and costs, in a few queries for them all."""
    versions = {
        row["version"]: row
        for row in db.execute(select(configuration_versions)).mappings()
    }
    recipes = {
        row["version"]: row["recipe"]
        for row in db.execute(select(recipe_versions)).mappings()
    }
    proposals: dict[int, list[RowMapping]] = {row["round_id"]: [] for row in rows}
    for proposal in db.execute(
        select(round_proposals).order_by(round_proposals.c.proposal_id)
    ).mappings():
        if proposal["round_id"] in proposals:
            proposals[proposal["round_id"]].append(proposal)
    costs = spent_by_round(db)
    scores = all_version_scores(db)
    return [
        Round(
            **{name: row[name] for name in Round.model_fields if name in row}
            | {
                "settings": round_settings(row),
                "scores_before": stored_scores(row["scores_before"]),
                "scores_after": stored_scores(row["scores_after"]),
            },
            cost=costs.get(row["round_id"], 0),
            evaluations_done=evaluations_done(row, scores),
            proposals=[
                to_proposal(
                    proposal,
                    versions[row["base_version"]],
                    recipes[row["recipe_version"]],
                )
                for proposal in proposals[row["round_id"]]
            ],
        )
        for row in rows
    ]


def round_detail(db: Connection, round_id: int) -> Round:
    """Return one round in full."""
    return to_rounds(db, [find_round(db, round_id)])[0]
