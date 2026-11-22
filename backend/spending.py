"""What rounds have spent, and what an evaluation is likely to cost."""

from sqlalchemy import Connection, func, select, union_all

from backend.database import claim_grades, claims, improver_calls, model_calls, runs
from backend.models import AllowedModel


def spent_by_round(db: Connection) -> dict[int, float]:
    """Return what each round has spent: its improver's calls and all its
    evaluations' model calls and judge calls."""
    costs = union_all(
        select(improver_calls.c.round_id, improver_calls.c.cost),
        select(runs.c.round_id, model_calls.c.cost)
        .join_from(model_calls, runs, model_calls.c.run_id == runs.c.run_id)
        .where(runs.c.round_id.is_not(None)),
        select(runs.c.round_id, claim_grades.c.cost)
        .join_from(claim_grades, runs, claim_grades.c.run_id == runs.c.run_id)
        .where(runs.c.round_id.is_not(None)),
    ).subquery()
    rows = db.execute(
        select(costs.c.round_id, func.sum(costs.c.cost)).group_by(costs.c.round_id)
    )
    return {round_id: total for round_id, total in rows}


def spent(db: Connection, round_id: int) -> float:
    """Return what one round has spent."""
    return spent_by_round(db).get(round_id, 0)


def highest_cost_per_claim(db: Connection, model: str) -> float | None:
    """Return the highest cost per claim of any finished evaluation on a model."""
    counts = (
        select(claims.c.evaluation_id.label("run_id"), func.count().label("copies"))
        .where(claims.c.evaluation_id.is_not(None))
        .group_by(claims.c.evaluation_id)
        .subquery()
    )
    costs = (
        select(model_calls.c.run_id, func.sum(model_calls.c.cost).label("cost"))
        .group_by(model_calls.c.run_id)
        .subquery()
    )
    rows = db.execute(
        select(costs.c.cost, counts.c.copies)
        .join_from(runs, counts, counts.c.run_id == runs.c.run_id)
        .join(costs, costs.c.run_id == runs.c.run_id)
        .where(
            runs.c.kind == "evaluation",
            runs.c.status == "finished",
            runs.c.model == model,
        )
    )
    return max((cost / copies for cost, copies in rows), default=None)


def price_ratio(new: AllowedModel, current: AllowedModel) -> float:
    """Return the larger of the ratios of two models' input and output prices."""
    return max(
        new.input_price / current.input_price,
        new.output_price / current.output_price,
    )


def evaluation_estimate(
    db: Connection,
    claim_count: int,
    model: str,
    current_model: str,
    models: list[AllowedModel],
) -> float:
    """Estimate an evaluation: its claims times the highest cost per claim on its
    model, or the current model's scaled by price, or 0 with no runs to go on."""
    own = highest_cost_per_claim(db, model)
    if own is not None:
        return claim_count * own
    current = highest_cost_per_claim(db, current_model)
    if current is None:
        return 0
    prices = {allowed.model: allowed for allowed in models}
    return claim_count * current * price_ratio(prices[model], prices[current_model])
