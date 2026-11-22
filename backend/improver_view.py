"""What the improver may read. From the held-out set, it sees the scores only."""

import json
from typing import Any

from sqlalchemy import Connection, RowMapping, select

from backend.database import claims, decisions, handler_decisions, rounds, runs
from backend.improvement_rule import RULE
from backend.models import ScoredClaim
from backend.round_records import CLOSED, round_settings, stored_scores
from backend.scored_runs import scored_by_run
from backend.settings import allowed_models
from backend.spending import spent
from backend.version_scores import version_scores
from backend.versions import current_version

RIGHT_CLAIMS = 5


def latest_evaluation_run(db: Connection, version: int) -> int | None:
    """Return a version's newest counted run on the evaluation set."""
    return db.execute(
        select(runs.c.run_id)
        .where(
            runs.c.kind == "evaluation",
            runs.c.status == "finished",
            runs.c.round_id.is_not(None),
            runs.c.tiny.is_(False),
            runs.c.eval_set == "evaluation",
            runs.c.version == version,
        )
        .order_by(runs.c.run_id.desc())
        .limit(1)
    ).scalar_one_or_none()


def worth_reading(scored: list[ScoredClaim]) -> list[ScoredClaim]:
    """Return the wrong claims and the five right ones explained least well."""
    wrong = [claim for claim in scored if not claim.right]
    graded = [c for c in scored if c.right and c.grade is not None]
    weakest = sorted(graded, key=lambda claim: claim.grade or 0)[:RIGHT_CLAIMS]
    return wrong + weakest


def explanations(db: Connection, run_id: int) -> dict[str, RowMapping]:
    """Return the handler's reason and the agent's section for a run's copies, on
    the evaluation set only."""
    rows = db.execute(
        select(
            claims.c.claim_id,
            handler_decisions.c.reason.label("handler_reason"),
            handler_decisions.c.reference.label("handler_reference"),
            decisions.c.section,
        )
        .join_from(
            claims,
            handler_decisions,
            (handler_decisions.c.claim_id == claims.c.source_id)
            & (handler_decisions.c.eval_set == "evaluation"),
        )
        .outerjoin(decisions, decisions.c.claim_id == claims.c.claim_id)
        .where(claims.c.evaluation_id == run_id)
    ).mappings()
    return {row["claim_id"]: row for row in rows}


def claim_view(claim: ScoredClaim, found: RowMapping) -> dict[str, Any]:
    """Return one claim as the improver reads it."""
    return {
        "claim": claim.source_id,
        "result": "right" if claim.right else "wrong",
        "handler": {
            "decision": claim.handler_decision,
            "payout": claim.handler_payout,
            "reason": found["handler_reason"],
            "reference": found["handler_reference"],
        },
        "agent": {
            "decision": claim.decision,
            "payout": claim.payout,
            "section": found["section"],
            "reason": claim.reason,
        },
        "judge": {
            "letter": claim.letter,
            "grade": claim.grade,
            "same_grounds": claim.same_grounds,
            "same_section": claim.same_section,
        },
    }


def evaluation_claims(db: Connection, version: int) -> list[dict[str, Any]]:
    """Return what to learn from in the version's latest evaluation-set run."""
    run_id = latest_evaluation_run(db, version)
    if run_id is None:
        return []
    found = explanations(db, run_id)
    return [
        claim_view(claim, found[claim.claim_id])
        for claim in worth_reading(scored_by_run(db, [run_id])[run_id])
    ]


def earlier_rounds(db: Connection, round_id: int) -> list[dict[str, Any]]:
    """Return the rounds before this one: what each tried and how it went."""
    rows = db.execute(
        select(rounds)
        .where(rounds.c.round_id < round_id, rounds.c.stage.in_(CLOSED))
        .order_by(rounds.c.round_id)
    ).mappings()
    return [
        {
            "round": row["round_id"],
            "recipe_version": row["recipe_version"],
            "version_tried": row["tried_version"],
            "reason": row["reason"],
            "verdict": row["verdict"],
            "why": row["why"],
            "held_out_before": dumped(stored_scores(row["scores_before"])),
            "held_out_after": dumped(stored_scores(row["scores_after"])),
        }
        for row in rows
    ]


def dumped(scores: Any) -> dict[str, Any] | None:
    """Return scores as plain values, if there are any."""
    return None if scores is None else scores.model_dump()


def improver_view(db: Connection, row: RowMapping) -> dict[str, Any]:
    """Return everything the improver reads in a round."""
    settings = round_settings(row)
    current = current_version(db)
    scores = version_scores(db, current["version"])
    view = {
        "current_version": {
            "version": current["version"],
            "instructions": current["instructions"],
            "model": current["model"],
            "reasoning_effort": current["reasoning_effort"],
        },
        "scores": {
            "evaluation": dumped(scores.evaluation),
            "held_out": dumped(scores.held_out),
        },
        "evaluation_set": evaluation_claims(db, current["version"]),
        "earlier_rounds": earlier_rounds(db, row["round_id"]),
        "objectives_on_the_held_out_set": settings.objectives.model_dump(),
        "noise": settings.noise.model_dump(),
        "tolerance": settings.tolerance.model_dump(),
        "rule": RULE,
        "spending_limit_left": round(
            settings.round_spending_limit - spent(db, row["round_id"]), 4
        ),
        "models_allowed": [model.model_dump() for model in allowed_models()],
    }
    return json.loads(json.dumps(view))
