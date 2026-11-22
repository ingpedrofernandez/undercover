"""The router for the improver's rounds and their proposals.

Handlers start and stop rounds and decide proposals here. The agent's service
records what a round does through the rest.
"""

from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import Connection, RowMapping, insert, select

from backend import agent_service, proposals, verdicts
from backend.auth import SeniorHandler
from backend.database import (
    Database,
    improver_calls,
    now,
    recipe_versions,
    rounds,
    with_connection,
)
from backend.improver_view import improver_view
from backend.models import (
    CreateRoundRequest,
    DecideRequest,
    EvalSet,
    EvaluationPermit,
    ImproverCallRequest,
    ProposalRequest,
    RecordDecisionRequest,
    Round,
    RoundBrief,
    RoundStageRequest,
    VerdictResult,
)
from backend.round_records import (
    CLOSED,
    WORKING,
    find_round,
    open_round,
    round_detail,
    round_settings,
    set_round,
    to_rounds,
)
from backend.settings import current_settings
from backend.version_scores import missing_evaluations, version_scores
from backend.versions import current_version, find_version, to_configuration

router = APIRouter(prefix="/api/rounds")


def newest_recipe(db: Connection) -> RowMapping:
    """Return the newest version of the recipe."""
    return (
        db.execute(
            select(recipe_versions).order_by(recipe_versions.c.version.desc()).limit(1)
        )
        .mappings()
        .one()
    )


def check_none_open(db: Connection) -> None:
    """Refuse a new round while another is open."""
    found = db.execute(
        select(rounds.c.round_id).where(rounds.c.stage.not_in(CLOSED))
    ).first()
    if found is not None:
        raise HTTPException(409, f"Round {found.round_id} is still open")


@router.post("/start", operation_id="start_round", status_code=202)
async def start_round(handler: SeniorHandler) -> dict[str, str]:
    """Ask the agent's service to start a round for the signed-in senior handler."""
    await run_in_threadpool(agent_service.start_round, handler.name)
    return {"status": "started"}


@router.post("/{round_id}/stop", operation_id="stop_round")
async def stop_round(round_id: int, handler: SeniorHandler) -> Round:
    """Mark a round stopped, then tell the agent's service."""
    await with_connection(lambda db: verdicts.stop_round(db, round_id, handler.name))
    await run_in_threadpool(agent_service.stop_round, round_id)
    return await with_connection(lambda db: round_detail(db, round_id))


@router.post(
    "/{round_id}/proposals/{proposal_id}/decide",
    operation_id="decide_proposal",
    status_code=202,
)
async def decide_proposal(
    round_id: int, proposal_id: int, request: DecideRequest, handler: SeniorHandler
) -> dict[str, str]:
    """Pass a senior handler's decision to the agent's service, or its refusal back."""
    await run_in_threadpool(
        agent_service.decide_proposal,
        round_id,
        proposal_id,
        request.decision,
        request.reason,
        handler.name,
    )
    return {"status": "accepted"}


@router.get("", operation_id="list_rounds")
def list_rounds(db: Database) -> list[Round]:
    """List the rounds, newest first."""
    rows = db.execute(select(rounds).order_by(rounds.c.round_id.desc())).mappings()
    return to_rounds(db, list(rows))


@router.get("/{round_id}", operation_id="get_round")
def get_round(round_id: int, db: Database) -> Round:
    """Get one round with its proposals, scores, verdict and cost."""
    return round_detail(db, round_id)


@router.post("", operation_id="create_round")
def create_round(request: CreateRoundRequest, db: Database) -> Round:
    """Open a round on a copy of the settings, unless another is open."""
    check_none_open(db)
    current = current_version(db)
    missing = missing_evaluations(version_scores(db, current["version"]))
    round_id = db.execute(
        insert(rounds)
        .values(
            thread_id=request.thread_id,
            stage="first_evaluations" if missing else "improving",
            recipe_version=newest_recipe(db)["version"],
            settings=current_settings(db).model_dump_json(
                exclude={"changed_by", "changed_at"}
            ),
            base_version=current["version"],
            started_by=request.started_by,
            started_at=now(),
        )
        .returning(rounds.c.round_id)
    ).scalar_one()
    if not missing:
        verdicts.record_scores_before(db, find_round(db, round_id))
    return round_detail(db, round_id)


@router.get("/{round_id}/brief", operation_id="get_round_brief")
def get_round_brief(round_id: int, db: Database) -> RoundBrief:
    """Get what the improver starts from: its recipe and the version it improves."""
    row = find_round(db, round_id)
    recipe = db.execute(
        select(recipe_versions.c.recipe).where(
            recipe_versions.c.version == row["recipe_version"]
        )
    ).scalar_one()
    return RoundBrief(
        round_id=round_id,
        thread_id=row["thread_id"],
        stage=row["stage"],
        recipe=recipe,
        agents=round_settings(row).round_agents,
        configuration=to_configuration(find_version(db, row["base_version"])),
    )


@router.get("/{round_id}/view", operation_id="get_improver_view")
def get_improver_view(round_id: int, db: Database) -> dict[str, Any]:
    """Get what the improver may read: from the held-out set, the scores only."""
    return improver_view(db, find_round(db, round_id))


@router.get(
    "/{round_id}/versions/{version}/missing", operation_id="list_missing_evaluations"
)
def list_missing_evaluations(
    round_id: int, version: int, db: Database
) -> list[EvalSet]:
    """List the evaluations a version still needs, one per set entry."""
    find_round(db, round_id)
    find_version(db, version)
    return missing_evaluations(version_scores(db, version))


@router.post("/{round_id}/stage", operation_id="record_round_stage")
def record_round_stage(
    round_id: int, request: RoundStageRequest, db: Database
) -> Round:
    """Record the stage a round has reached."""
    row = open_round(db, round_id)
    set_round(db, round_id, stage=request.stage)
    if request.stage == "improving" and row["scores_before"] is None:
        verdicts.record_scores_before(db, row)
    return round_detail(db, round_id)


@router.post("/{round_id}/improver-calls", operation_id="record_improver_call")
def record_improver_call(
    round_id: int, request: ImproverCallRequest, db: Database
) -> dict[str, int]:
    """Record one of the improver's model calls, even after the round has stopped."""
    find_round(db, round_id)
    call_id = db.execute(
        insert(improver_calls)
        .values(round_id=round_id, created_at=now(), **request.model_dump())
        .returning(improver_calls.c.call_id)
    ).scalar_one()
    return {"call_id": call_id}


@router.post("/{round_id}/proposals", operation_id="record_proposal")
def record_proposal(
    round_id: int, request: ProposalRequest, db: Database
) -> dict[str, int]:
    """Record a proposal waiting for a handler. It changes nothing yet."""
    return {"proposal_id": proposals.record_proposal(db, round_id, request)}


@router.post(
    "/{round_id}/proposals/{proposal_id}/decision",
    operation_id="record_proposal_decision",
)
def record_proposal_decision(
    round_id: int, proposal_id: int, request: RecordDecisionRequest, db: Database
) -> Round:
    """Record a handler's decision, creating the version or recipe if approved."""
    proposals.record_decision(db, round_id, proposal_id, request)
    return round_detail(db, round_id)


@router.post(
    "/{round_id}/versions/{version}/begin", operation_id="begin_version_evaluations"
)
def begin_version_evaluations(
    round_id: int, version: int, db: Database
) -> EvaluationPermit:
    """Allow a version's evaluations, or roll it back if they can't be afforded."""
    return verdicts.begin_evaluations(db, round_id, version)


@router.post("/{round_id}/verdict", operation_id="record_verdict")
def record_verdict(round_id: int, db: Database) -> VerdictResult:
    """Keep or roll back the version a round tried, by the rule on its settings."""
    return verdicts.record_verdict(db, round_id)


@router.post("/{round_id}/finish", operation_id="finish_round")
def finish_round(round_id: int, db: Database) -> Round:
    """Finish a round, rolling back a version approved but never evaluated."""
    verdicts.finish_round(db, round_id)
    return round_detail(db, round_id)


@router.post("/stop-working", operation_id="stop_working_rounds")
def stop_working_rounds(db: Database) -> list[int]:
    """Stop the rounds that were working; those waiting for a handler stay."""
    found = db.execute(
        select(rounds.c.round_id).where(rounds.c.stage.in_(WORKING))
    ).scalars()
    stopped = list(found)
    for round_id in stopped:
        verdicts.stop_round(db, round_id, "a restart")
    return stopped
