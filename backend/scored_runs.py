"""Evaluations' copies scored against the handlers' decisions."""

from sqlalchemy import Connection, RowMapping, func, select

from backend.database import (
    claim_grades,
    claims,
    decisions,
    handler_decisions,
    runs,
)
from backend.models import ScoredClaim
from backend.run_records import costs_in, times_in
from backend.scoring import Answer, counted, is_right, mistake_cost


def score(row: RowMapping) -> ScoredClaim:
    """Score a copy: the agent's answer against the handler's decision."""
    answer = counted(row["decision"], row["payout"])
    expected = Answer(row["handler_decision"], row["handler_payout"])
    return ScoredClaim(
        **row,
        right_decision=answer.decision == expected.decision,
        right=is_right(answer, expected),
        mistake_cost=mistake_cost(answer, expected),
    )


def scored_by_run(db: Connection, run_ids: list[int]) -> dict[int, list[ScoredClaim]]:
    """Return each evaluation's copies, scored, in one query for all of them."""
    if not run_ids:
        return {}
    times = times_in(*run_ids)
    costs = costs_in(*run_ids)
    labels = (handler_decisions.c.claim_id == claims.c.source_id) & (
        handler_decisions.c.eval_set == runs.c.eval_set
    )
    rows = db.execute(
        select(
            claims.c.evaluation_id,
            claims.c.claim_id,
            claims.c.source_id,
            claims.c.status,
            handler_decisions.c.decision.label("handler_decision"),
            handler_decisions.c.payout.label("handler_payout"),
            decisions.c.decision,
            decisions.c.payout,
            decisions.c.reason,
            func.coalesce(times.c.seconds, 0).label("seconds"),
            func.coalesce(costs.c.cost, 0).label("cost"),
            claim_grades.c.score.label("grade"),
            claim_grades.c.letter,
            claim_grades.c.same_grounds,
            claim_grades.c.same_section,
            func.coalesce(claim_grades.c.cost, 0).label("judge_cost"),
        )
        .join_from(claims, runs, runs.c.run_id == claims.c.evaluation_id)
        .join(handler_decisions, labels)
        .outerjoin(decisions, decisions.c.claim_id == claims.c.claim_id)
        .outerjoin(times, times.c.claim_id == claims.c.claim_id)
        .outerjoin(costs, costs.c.claim_id == claims.c.claim_id)
        .outerjoin(claim_grades, claim_grades.c.claim_id == claims.c.claim_id)
        .where(claims.c.evaluation_id.in_(run_ids))
        .order_by(claims.c.claim_id)
    ).mappings()
    scored: dict[int, list[ScoredClaim]] = {run_id: [] for run_id in run_ids}
    for row in rows:
        scored[row["evaluation_id"]].append(score(row))
    return scored
