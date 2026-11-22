"""The judge's grades in the records: what it needs for a run, and what it gave."""

from sqlalchemy import Connection, insert, select

from backend.database import claim_grades, claims, decisions, handler_decisions, runs
from backend.models import ClaimGrade, ClaimToGrade


def claims_to_grade(db: Connection, run_id: int) -> list[ClaimToGrade]:
    """Return an evaluation's copies with the handler's answer beside the agent's."""
    labels = (handler_decisions.c.claim_id == claims.c.source_id) & (
        handler_decisions.c.eval_set == runs.c.eval_set
    )
    rows = db.execute(
        select(
            claims.c.claim_id,
            handler_decisions.c.decision.label("handler_decision"),
            handler_decisions.c.reason.label("handler_reason"),
            handler_decisions.c.reference.label("handler_reference"),
            decisions.c.decision,
            decisions.c.reason,
            decisions.c.section,
        )
        .join_from(claims, runs, runs.c.run_id == claims.c.evaluation_id)
        .join(handler_decisions, labels)
        .outerjoin(decisions, decisions.c.claim_id == claims.c.claim_id)
        .where(claims.c.evaluation_id == run_id)
    ).mappings()
    return [ClaimToGrade(**row) for row in rows]


def record_grades(db: Connection, run_id: int, grades: list[ClaimGrade]) -> None:
    """Record the judge's grade on each of a run's claims."""
    if grades:
        db.execute(
            insert(claim_grades),
            [{"run_id": run_id, **grade.model_dump()} for grade in grades],
        )
