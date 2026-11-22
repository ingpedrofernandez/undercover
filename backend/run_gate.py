"""Whether a run may start another claim, and why a round's run was cut short."""

from sqlalchemy import Connection, RowMapping, func, select

from backend.database import claims
from backend.round_records import CLOSED, find_round, round_settings
from backend.spending import spent

ROUND_STOPPED = "The round was stopped"
LIMIT_REACHED = "The round's spending limit was reached"


def over_limit(db: Connection, row: RowMapping) -> bool:
    """Say whether a round has spent its limit."""
    return spent(db, row["round_id"]) >= round_settings(row).round_spending_limit


def may_start(db: Connection, run: RowMapping) -> bool:
    """A run outside a round may always start a claim; one in a round may until the
    round closes or has spent its limit."""
    if run["round_id"] is None:
        return True
    row = find_round(db, run["round_id"])
    return row["stage"] not in CLOSED and not over_limit(db, row)


def cut_short_why(db: Connection, run: RowMapping) -> str | None:
    """Say why a round's run must stop rather than finish, if it must."""
    if run["round_id"] is None:
        return None
    row = find_round(db, run["round_id"])
    if row["stage"] in CLOSED:
        return ROUND_STOPPED
    left_waiting = db.execute(
        select(func.count())
        .select_from(claims)
        .where(claims.c.evaluation_id == run["run_id"], claims.c.status == "waiting")
    ).scalar_one()
    return LIMIT_REACHED if left_waiting and over_limit(db, row) else None
