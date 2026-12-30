"""Rebuilding the records from data/ on the dashboard, as npm run seed does."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, select

from backend.auth import SeniorHandler
from backend.database import runs, with_connection
from backend.models import SeedCounts
from backend.round_records import check_none_open
from backend.seed import rebuild

router = APIRouter(prefix="/api")


def rebuild_when_idle(db: Connection) -> SeedCounts:
    """Rebuild the records, or raise a 409 while a run is running or a round open."""
    run = db.execute(select(runs.c.run_id).where(runs.c.status == "running")).first()
    if run is not None:
        raise HTTPException(409, f"Run {run.run_id} is still running")
    check_none_open(db)
    return SeedCounts(**rebuild(db))


@router.post("/reseed", operation_id="reseed")
async def reseed(_: SeniorHandler) -> SeedCounts:
    """Rebuild the records from data/ as a senior handler, while nothing runs."""
    return await with_connection(rebuild_when_idle)
