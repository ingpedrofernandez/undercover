"""Evaluations: the agent works copies of a labelled set, and the backend scores
them against the handlers' decisions from its own records."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, RowMapping, insert, select

from backend import agent_service
from backend.auth import AGENT_ONLY, SignedIn
from backend.database import (
    Database,
    claims,
    handler_decisions,
    held_out_claims,
    runs,
)
from backend.models import (
    CreateEvaluationRequest,
    EvalSet,
    Evaluation,
    EvaluationSummary,
    Run,
    ScoredClaim,
    StartEvaluationRequest,
)
from backend.round_records import open_round
from backend.run_records import create_run, find_run, run_seconds, to_run
from backend.scored_runs import scored_by_run
from backend.scoring import measures
from backend.versions import current_version, find_version, run_values

router = APIRouter(prefix="/api/evaluations")


def sources(db: Connection, eval_set: EvalSet, tiny: bool) -> list[RowMapping]:
    """Return the claims of a labelled set, all or only its five tiny ones: the
    queue's claims for the evaluation set, the held-out claims for the other."""
    labelled = select(handler_decisions.c.claim_id).where(
        handler_decisions.c.eval_set == eval_set
    )
    if tiny:
        labelled = labelled.where(handler_decisions.c.tiny)
    table = claims if eval_set == "evaluation" else held_out_claims
    rows = db.execute(
        select(table.c.claim_id, table.c.customer_id, table.c.record)
        .where(table.c.claim_id.in_(labelled))
        .order_by(table.c.claim_id)
    )
    return list(rows.mappings())


def copy(source: RowMapping, run_id: int) -> dict[str, Any]:
    """Return a waiting copy of a claim for an evaluation, with a new id written
    into its record too."""
    claim_id = f"{source['claim_id']}-{run_id}"
    record = json.loads(source["record"]) | {"claim_id": claim_id}
    return {
        "claim_id": claim_id,
        "customer_id": source["customer_id"],
        "record": json.dumps(record),
        "status": "waiting",
        "evaluation_id": run_id,
        "source_id": source["claim_id"],
    }


def to_summary(row: RowMapping, scored: list[ScoredClaim]) -> EvaluationSummary:
    """Build an evaluation's line on the scoreboard from its row and its claims."""
    return EvaluationSummary(
        **to_run(row).model_dump(),
        claim_count=len(scored),
        judge_cost=sum(claim.judge_cost for claim in scored),
        measures=measures(scored, run_seconds(row)),
    )


@router.post("/start", operation_id="start_evaluation", status_code=202)
def start_evaluation(request: StartEvaluationRequest, _: SignedIn) -> dict[str, str]:
    """Ask the agent's service to start an evaluation of a labelled set."""
    agent_service.start_evaluation(request.agents, request.eval_set, request.tiny)
    return {"status": "started"}


@router.post("", operation_id="create_evaluation", dependencies=AGENT_ONLY)
def create_evaluation(request: CreateEvaluationRequest, db: Database) -> Run:
    """Record a new evaluation of a labelled set, with a copy of each of its claims."""
    version = find_version(db, request.version)
    if request.round_id is not None:
        open_round(db, request.round_id)
    elif request.version != current_version(db)["version"]:
        raise HTTPException(409, f"Version {request.version} is not current")
    row = create_run(
        db,
        kind="evaluation",
        agents=request.agents,
        eval_set=request.eval_set,
        tiny=request.tiny,
        round_id=request.round_id,
        **run_values(version),
    )
    copies = [
        copy(s, row["run_id"]) for s in sources(db, request.eval_set, request.tiny)
    ]
    db.execute(insert(claims), copies)
    return to_run(row)


@router.get("", operation_id="list_evaluations")
def list_evaluations(db: Database) -> list[EvaluationSummary]:
    """List the evaluations, newest first, each with its measures."""
    rows = (
        db.execute(
            select(runs)
            .where(runs.c.kind == "evaluation")
            .order_by(runs.c.run_id.desc())
        )
        .mappings()
        .all()
    )
    scored = scored_by_run(db, [row["run_id"] for row in rows])
    return [to_summary(row, scored[row["run_id"]]) for row in rows]


@router.get("/{run_id}", operation_id="get_evaluation")
def get_evaluation(run_id: int, db: Database) -> Evaluation:
    """Get an evaluation with its measures and each claim scored."""
    row = find_run(db, run_id)
    if row["kind"] != "evaluation":
        raise HTTPException(404, f"Evaluation {run_id} not found")
    scored = scored_by_run(db, [run_id])[run_id]
    return Evaluation(**to_summary(row, scored).model_dump(), claims=scored)
