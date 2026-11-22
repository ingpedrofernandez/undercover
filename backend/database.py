"""The UnderCover database: its tables, the engine, and a connection for each request.

The records live in Supabase when DATABASE_URL is set, in the undercover schema,
and otherwise in SQLite. The same queries work on both.
"""

import os
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Annotated

from anyio import Semaphore
from fastapi import Depends
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import (
    Boolean,
    Column,
    Connection,
    Engine,
    Float,
    ForeignKey,
    Integer,
    MetaData,
    Table,
    Text,
    create_engine,
    make_url,
)
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "undercover"
CONNECTIONS = 4
CONNECTION_SLOTS = Semaphore(CONNECTIONS)

metadata = MetaData()

settings = Table(
    "settings",
    metadata,
    Column("setting_id", Integer, primary_key=True),
    Column("record", Text, nullable=False),
    Column("changed_by", Text),
    Column("changed_at", Text, nullable=False),
)
configuration_versions = Table(
    "configuration_versions",
    metadata,
    Column("version", Integer, primary_key=True),
    Column("instructions", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=False),
    Column("based_on", Integer),
    Column("reason", Text, nullable=False),
    Column("proposed_by", Text, nullable=False),
    Column("approved_by", Text, nullable=False),
    Column("approved_at", Text, nullable=False),
    Column("round_id", Integer),
    Column("status", Text, nullable=False),
)
recipe_versions = Table(
    "recipe_versions",
    metadata,
    Column("version", Integer, primary_key=True),
    Column("recipe", Text, nullable=False),
    Column("based_on", Integer),
    Column("reason", Text, nullable=False),
    Column("proposed_by", Text, nullable=False),
    Column("approved_by", Text, nullable=False),
    Column("approved_at", Text, nullable=False),
    Column("round_id", Integer),
)
handlers = Table(
    "handlers",
    metadata,
    Column("handler_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("email", Text, nullable=False, unique=True),
    Column("can_approve_over_limit", Boolean, nullable=False),
)
customers = Table(
    "customers",
    metadata,
    Column("customer_id", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("record", Text, nullable=False),
)
policies = Table(
    "policies",
    metadata,
    Column("policy_id", Text, primary_key=True),
    Column("record", Text, nullable=False),
)
claims = Table(
    "claims",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("customer_id", Text, ForeignKey("customers.customer_id"), nullable=False),
    Column("record", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("thread_id", Text),
    Column("failures", Integer, nullable=False, server_default="0"),
    Column("evaluation_id", Integer, ForeignKey("runs.run_id")),
    Column("source_id", Text),
)
held_out_claims = Table(
    "held_out_claims",
    metadata,
    Column("claim_id", Text, primary_key=True),
    Column("customer_id", Text, ForeignKey("customers.customer_id"), nullable=False),
    Column("record", Text, nullable=False),
)
handler_decisions = Table(
    "handler_decisions",
    metadata,
    Column("eval_set", Text, primary_key=True),
    Column("claim_id", Text, primary_key=True),
    Column("decision", Text, nullable=False),
    Column("payout", Float, nullable=False),
    Column("tiny", Boolean, nullable=False),
    Column("reason", Text, nullable=False),
    Column("reference", Text, nullable=False),
)
decisions = Table(
    "decisions",
    metadata,
    Column("claim_id", Text, ForeignKey("claims.claim_id"), primary_key=True),
    Column("decision", Text, nullable=False),
    Column("payout", Float, nullable=False),
    Column("section", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("decided_at", Text, nullable=False),
    Column("approval_limit", Float, nullable=False),
    Column("signed_off_by", Text),
    Column("signed_off_at", Text),
)
payments = Table(
    "payments",
    metadata,
    Column("claim_id", Text, ForeignKey("claims.claim_id"), primary_key=True),
    Column("amount", Float, nullable=False),
    Column("paid_at", Text, nullable=False),
    Column("signed_off_by", Text),
    Column("signed_off_at", Text),
)
steps = Table(
    "steps",
    metadata,
    Column("step_id", Integer, primary_key=True),
    Column("claim_id", Text, ForeignKey("claims.claim_id"), nullable=False),
    Column("thread_id", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("content", Text, nullable=False),
    Column("created_at", Text, nullable=False),
)
runs = Table(
    "runs",
    metadata,
    Column("run_id", Integer, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("agents", Integer, nullable=False),
    Column("model", Text, nullable=False),
    Column("reasoning_effort", Text, nullable=False),
    Column("eval_set", Text),
    Column("tiny", Boolean),
    Column("status", Text, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("finished_at", Text),
    Column(
        "version",
        Integer,
        ForeignKey("configuration_versions.version"),
        nullable=False,
    ),
    Column("round_id", Integer, ForeignKey("rounds.round_id")),
    Column("stopped_because", Text),
)
run_claims = Table(
    "run_claims",
    metadata,
    Column("run_id", Integer, ForeignKey("runs.run_id"), primary_key=True),
    Column("claim_id", Text, ForeignKey("claims.claim_id"), primary_key=True),
    Column("position", Integer, nullable=False),
)
model_calls = Table(
    "model_calls",
    metadata,
    Column("call_id", Integer, primary_key=True),
    Column("claim_id", Text, ForeignKey("claims.claim_id"), nullable=False),
    Column("run_id", Integer, ForeignKey("runs.run_id")),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
    Column("created_at", Text, nullable=False),
)
work_times = Table(
    "work_times",
    metadata,
    Column("work_id", Integer, primary_key=True),
    Column("claim_id", Text, ForeignKey("claims.claim_id"), nullable=False),
    Column("run_id", Integer, ForeignKey("runs.run_id")),
    Column("started_at", Text, nullable=False),
    Column("seconds", Float, nullable=False),
)
rounds = Table(
    "rounds",
    metadata,
    Column("round_id", Integer, primary_key=True),
    Column("thread_id", Text, nullable=False),
    Column("stage", Text, nullable=False),
    Column(
        "recipe_version",
        Integer,
        ForeignKey("recipe_versions.version"),
        nullable=False,
    ),
    Column("settings", Text, nullable=False),
    Column(
        "base_version",
        Integer,
        ForeignKey("configuration_versions.version"),
        nullable=False,
    ),
    Column("tried_version", Integer, ForeignKey("configuration_versions.version")),
    Column("reason", Text),
    Column("scores_before", Text),
    Column("scores_after", Text),
    Column("verdict", Text),
    Column("why", Text),
    Column("started_by", Text, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("stopped_by", Text),
    Column("finished_at", Text),
)
round_proposals = Table(
    "round_proposals",
    metadata,
    Column("proposal_id", Integer, primary_key=True),
    Column("round_id", Integer, ForeignKey("rounds.round_id"), nullable=False),
    Column("kind", Text, nullable=False),
    Column("record", Text, nullable=False),
    Column("reason", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("decided_by", Text),
    Column("decided_at", Text),
    Column("rejection", Text),
    Column("created_at", Text, nullable=False),
)
improver_calls = Table(
    "improver_calls",
    metadata,
    Column("call_id", Integer, primary_key=True),
    Column("round_id", Integer, ForeignKey("rounds.round_id"), nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
    Column("created_at", Text, nullable=False),
)
claim_grades = Table(
    "claim_grades",
    metadata,
    Column("run_id", Integer, ForeignKey("runs.run_id"), primary_key=True),
    Column("claim_id", Text, ForeignKey("claims.claim_id"), primary_key=True),
    Column("score", Float),
    Column("letter", Text),
    Column("same_grounds", Float),
    Column("same_section", Float),
    Column("cost", Float, nullable=False),
)
sections = Table(
    "sections",
    metadata,
    Column("document", Text, primary_key=True),
    Column("section", Integer, primary_key=True),
    Column("title", Text, nullable=False),
    Column("text", Text, nullable=False),
)


def database_url() -> str:
    """Return DATABASE_URL, or SQLite at UNDERCOVER_DB or undercover.db at the root."""
    if url := os.getenv("DATABASE_URL"):
        return url
    return f"sqlite:///{os.getenv('UNDERCOVER_DB', ROOT / 'undercover.db')}"


def engine() -> Engine:
    """Return the engine for the database this process uses."""
    return engine_for(database_url())


@cache
def engine_for(url: str) -> Engine:
    """Build one engine per database: Supabase with a pool of four, or SQLite.

    SQLite opens the file for each request and closes it after, so the file can
    be replaced while the backend runs.
    """
    parsed = make_url(url)
    if parsed.drivername == "sqlite":
        return create_engine(parsed, poolclass=NullPool)
    return create_engine(
        parsed.set(drivername="postgresql+psycopg"),
        pool_size=CONNECTIONS,
        max_overflow=0,
        connect_args={"options": f"-c search_path={SCHEMA}"},
    )


async def connection_slot() -> AsyncIterator[None]:
    """Wait, without holding a thread, until one of the pool's connections is free.

    A request holds its connection across more than one of FastAPI's threads. If
    requests waited for a connection inside a thread, they could take every thread
    while the requests holding the connections wait for one to finish.
    """
    async with CONNECTION_SLOTS:
        yield


def database(
    _: Annotated[None, Depends(connection_slot, scope="function")],
) -> Iterator[Connection]:
    """Open a connection for one request and commit if the request succeeds.

    It commits as soon as the endpoint returns, before the response is sent and
    before any background task runs.
    """
    with engine().begin() as connection:
        yield connection


Database = Annotated[Connection, Depends(database, scope="function")]


def in_transaction[T](work: Callable[[Connection], T]) -> T:
    """Do one piece of work in a transaction of its own."""
    with engine().begin() as connection:
        return work(connection)


async def with_connection[T](work: Callable[[Connection], T]) -> T:
    """Do one piece of work on a connection held only while it runs, so a request
    can wait on something else, such as the agent's service, holding none."""
    async with CONNECTION_SLOTS:
        return await run_in_threadpool(in_transaction, work)


def now() -> str:
    """Return the current time in UTC, to the second."""
    return datetime.now(UTC).isoformat(timespec="seconds")
