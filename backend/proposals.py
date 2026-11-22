"""The improver's proposals: recording one, and a handler's decision on it.

A version or a recipe is only ever created here, from a proposal waiting for
approval.
"""

import json
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, func, insert, select, update

from backend.database import (
    configuration_versions,
    now,
    recipe_versions,
    round_proposals,
)
from backend.models import ProposalRequest, RecordDecisionRequest
from backend.round_records import open_round, set_round
from backend.settings import allowed_models

IMPROVER = "Improver"
WAITING_STAGES = ("waiting_for_change", "waiting_for_recipe")


def check_allowed(model: str | None, effort: str | None) -> None:
    """Refuse a model or reasoning effort outside the models allowed."""
    for allowed in allowed_models():
        if allowed.model == model and effort in allowed.reasoning_efforts:
            return
    raise HTTPException(422, f"{model} at {effort} isn't allowed")


def has_approved(db: Connection, round_id: int, kind: str) -> bool:
    """Say whether a round already has an approved proposal of this kind."""
    found = db.execute(
        select(round_proposals.c.proposal_id).where(
            round_proposals.c.round_id == round_id,
            round_proposals.c.kind == kind,
            round_proposals.c.status == "approved",
        )
    )
    return found.first() is not None


def check_can_propose(
    db: Connection, row: RowMapping, request: ProposalRequest
) -> None:
    """Refuse a proposal the round can't take at this stage."""
    round_id = row["round_id"]
    if row["stage"] in WAITING_STAGES:
        raise HTTPException(409, f"Round {round_id} already has a proposal waiting")
    if has_approved(db, round_id, request.kind):
        raise HTTPException(409, f"Round {round_id} already has this approved")
    if request.kind == "recipe" and row["stage"] != "verdict":
        raise HTTPException(409, "A new recipe comes after the verdict")
    if request.kind == "change":
        if row["stage"] != "improving":
            raise HTTPException(409, "A change comes after the first evaluations")
        check_allowed(request.model, request.reasoning_effort)


def proposal_record(request: ProposalRequest) -> dict[str, Any]:
    """Return what a proposal would change."""
    if request.kind == "recipe":
        return {"recipe": request.recipe}
    return {
        "instructions": request.instructions,
        "model": request.model,
        "reasoning_effort": request.reasoning_effort,
    }


def record_proposal(db: Connection, round_id: int, request: ProposalRequest) -> int:
    """Record a proposal waiting for a handler. It changes nothing yet."""
    row = open_round(db, round_id)
    check_can_propose(db, row, request)
    proposal_id = db.execute(
        insert(round_proposals)
        .values(
            round_id=round_id,
            kind=request.kind,
            record=json.dumps(proposal_record(request)),
            reason=request.reason,
            status="waiting",
            created_at=now(),
        )
        .returning(round_proposals.c.proposal_id)
    ).scalar_one()
    stage = "waiting_for_change" if request.kind == "change" else "waiting_for_recipe"
    set_round(db, round_id, stage=stage)
    return proposal_id


def next_number(db: Connection, column: Any) -> int:
    """Return the next version number in a table."""
    return db.execute(select(func.max(column))).scalar_one() + 1


def create_version(
    db: Connection, row: RowMapping, proposal: RowMapping, handler: str
) -> None:
    """Create the version a handler approved, to be tested, and note it on the round."""
    record = json.loads(proposal["record"])
    version = next_number(db, configuration_versions.c.version)
    db.execute(
        insert(configuration_versions).values(
            version=version,
            instructions=record["instructions"],
            model=record["model"],
            reasoning_effort=record["reasoning_effort"],
            based_on=row["base_version"],
            reason=proposal["reason"],
            proposed_by=IMPROVER,
            approved_by=handler,
            approved_at=now(),
            round_id=row["round_id"],
            status="testing",
        )
    )
    set_round(
        db,
        row["round_id"],
        tried_version=version,
        reason=proposal["reason"],
        stage="evaluating",
    )


def create_recipe(
    db: Connection, row: RowMapping, proposal: RowMapping, handler: str
) -> None:
    """Create the recipe version a handler approved."""
    db.execute(
        insert(recipe_versions).values(
            version=next_number(db, recipe_versions.c.version),
            recipe=json.loads(proposal["record"])["recipe"],
            based_on=row["recipe_version"],
            reason=proposal["reason"],
            proposed_by=IMPROVER,
            approved_by=handler,
            approved_at=now(),
            round_id=row["round_id"],
        )
    )
    set_round(db, row["round_id"], stage="verdict")


def find_waiting(db: Connection, round_id: int, proposal_id: int) -> RowMapping:
    """Return a proposal still waiting for a decision, or raise a 404 or 409."""
    proposal = (
        db.execute(
            select(round_proposals).where(
                round_proposals.c.proposal_id == proposal_id,
                round_proposals.c.round_id == round_id,
            )
        )
        .mappings()
        .first()
    )
    if proposal is None:
        raise HTTPException(404, f"Proposal {proposal_id} not found")
    if proposal["status"] != "waiting":
        raise HTTPException(409, f"Proposal {proposal_id} is {proposal['status']}")
    return proposal


def record_decision(
    db: Connection, round_id: int, proposal_id: int, request: RecordDecisionRequest
) -> None:
    """Record a handler's decision, creating the version or recipe if approved."""
    row = open_round(db, round_id)
    proposal = find_waiting(db, round_id, proposal_id)
    approved = request.decision == "approve"
    db.execute(
        update(round_proposals)
        .where(round_proposals.c.proposal_id == proposal_id)
        .values(
            status="approved" if approved else "rejected",
            decided_by=request.handler,
            decided_at=now(),
            rejection=None if approved else request.reason,
        )
    )
    if approved:
        create = create_version if proposal["kind"] == "change" else create_recipe
        create(db, row, proposal, request.handler)
    else:
        stage = "improving" if proposal["kind"] == "change" else "verdict"
        set_round(db, round_id, stage=stage)


def withdraw_waiting(db: Connection, round_id: int) -> None:
    """Withdraw any proposal still waiting when a round closes."""
    db.execute(
        update(round_proposals)
        .where(
            round_proposals.c.round_id == round_id,
            round_proposals.c.status == "waiting",
        )
        .values(status="withdrawn")
    )
