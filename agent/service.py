"""The agent's web service: it starts dispatches, evaluations and the improver's
rounds, and carries a claim on as soon as a handler signs it off. It hands each
request on and does no work itself. Everything but the health check needs the
agent's key.

npm run dev starts it on port 8002, with .env.
"""

import threading
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import harness, rounds, stop, work
from agent.api import ApiError
from agent.auth import check_agent_key

ONE_CLAIM_AT_A_TIME = threading.Lock()
ONE_RUN_AT_A_TIME = threading.Lock()
SOMETHING = "A dispatch or evaluation"
RUNNING = {"what": SOMETHING}
RESUMING: set[str] = set()

Agents = Annotated[
    int, Field(ge=1, le=25, description="How many claim agents work at once")
]


class DispatchRequest(BaseModel):
    agents: Agents


class EvaluationRequest(BaseModel):
    agents: Agents
    eval_set: Literal["evaluation", "held_out"]
    tiny: bool = Field(description="True for just the set's five tiny claims")


class RoundRequest(BaseModel):
    started_by: str = Field(min_length=1, description="The handler who started it")


class DecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(description="Why, which a rejection must say")
    handler: str = Field(min_length=1, description="The handler who decided")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Open the pool, so the first claim doesn't wait for it, and stop any run or
    working round an earlier process left. A round waiting for a handler stays."""
    harness.pool()
    work.stop_unfinished_runs()
    for round_id in rounds.stop_working():
        print(f"Round {round_id} was stopped by a restart", flush=True)
    yield


app = FastAPI(title="UnderCover Agent", lifespan=lifespan)
router = APIRouter(dependencies=[Depends(check_agent_key)])


def resume(claim_id: str) -> None:
    """Carry a claim on, one claim at a time, and print its line."""
    try:
        with ONE_CLAIM_AT_A_TIME:
            print(harness.work_claim(claim_id, None), flush=True)
    finally:
        RESUMING.discard(claim_id)


def release() -> None:
    """Let the next run or stretch of work start."""
    RUNNING["what"] = SOMETHING
    ONE_RUN_AT_A_TIME.release()


def run_then_release(run: Callable[..., None], *args: object) -> None:
    """Do a run or a stretch of a round, then let the next one start."""
    try:
        run(*args)
    finally:
        release()


def take(what: str) -> None:
    """Take the one-run lock, or refuse with a 409 naming what is running."""
    if not ONE_RUN_AT_A_TIME.acquire(blocking=False):
        raise HTTPException(409, f"{RUNNING['what']} is already running")
    RUNNING["what"] = what


def round_name(round_id: int) -> str:
    """Name a round's stretch of work in a refusal."""
    return f"Round {round_id}"


@router.post(
    "/api/claims/{claim_id}/resume", operation_id="resume_claim", status_code=202
)
def resume_claim(claim_id: str, background: BackgroundTasks) -> dict[str, str]:
    """Carry a claim on from where it stopped, in the background."""
    RESUMING.add(claim_id)
    background.add_task(resume, claim_id)
    return {"status": "accepted"}


@router.post("/api/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(
    request: DispatchRequest, background: BackgroundTasks
) -> dict[str, str]:
    """Start a dispatch in the background, unless something is running."""
    take("A dispatch")
    background.add_task(
        run_then_release, work.dispatch, request.agents, sorted(RESUMING)
    )
    return {"status": "accepted"}


@router.post("/api/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(
    request: EvaluationRequest, background: BackgroundTasks
) -> dict[str, str]:
    """Start an evaluation in the background, unless something is running."""
    take("An evaluation")
    background.add_task(
        run_then_release,
        work.evaluate,
        request.agents,
        request.eval_set,
        request.tiny,
    )
    return {"status": "accepted"}


@router.post("/api/rounds", operation_id="start_round", status_code=202)
def start_round(request: RoundRequest, background: BackgroundTasks) -> dict[str, str]:
    """Open a round and start its work, unless something is running."""
    take("A round")
    try:
        round_id = rounds.open_round(request.started_by)
    except ApiError as refused:
        release()
        raise HTTPException(refused.status, refused.detail) from refused
    RUNNING["what"] = round_name(round_id)
    stop.clear()
    background.add_task(run_then_release, rounds.begin_work, round_id)
    return {"status": "accepted"}


@router.post(
    "/api/rounds/{round_id}/proposals/{proposal_id}/decide",
    operation_id="decide_proposal",
    status_code=202,
)
def decide_proposal(
    round_id: int,
    proposal_id: int,
    request: DecisionRequest,
    background: BackgroundTasks,
) -> dict[str, str]:
    """Record a decision and resume the improver, unless something is running."""
    take(round_name(round_id))
    try:
        rounds.record_decision(
            round_id, proposal_id, request.decision, request.reason, request.handler
        )
    except ApiError as refused:
        release()
        raise HTTPException(refused.status, refused.detail) from refused
    stop.clear()
    background.add_task(
        run_then_release, rounds.resume, round_id, request.decision, request.reason
    )
    return {"status": "accepted"}


@router.post("/api/rounds/{round_id}/stop", operation_id="stop_round", status_code=202)
def stop_round(round_id: int) -> dict[str, str]:
    """Start no more claims or model calls for a round that is at work."""
    if RUNNING["what"] == round_name(round_id):
        stop.signal()
    return {"status": "accepted"}


app.include_router(router)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the agent's service is running."""
    return {"status": "ok"}
