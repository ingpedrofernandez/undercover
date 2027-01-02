"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import inspect

from backend import (
    claims,
    configuration,
    documents,
    evaluations,
    payouts,
    records,
    rounds,
    runs,
    seed_router,
    settings_router,
    usage,
)
from backend.auth import KNOWN_CALLER
from backend.dashboard import serve_dashboard
from backend.database import engine
from backend.seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Seed the database on startup if it has no claims yet."""
    if not inspect(engine()).has_table("claims"):
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)
for module in (
    claims,
    usage,
    records,
    payouts,
    documents,
    runs,
    evaluations,
    configuration,
    settings_router,
    rounds,
    seed_router,
):
    app.include_router(module.router, dependencies=KNOWN_CALLER)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


serve_dashboard(app)
