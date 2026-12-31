"""The backend's one client for the agent's service."""

import logging
import os
from typing import Any

import httpx
from fastapi import HTTPException
from httpx import codes

AGENT_URL = "http://127.0.0.1:8002"

logger = logging.getLogger(__name__)


def client() -> httpx.Client:
    """Return a client for the agent's service, at UNDERCOVER_AGENT or port 8002,
    sending the agent's key."""
    return httpx.Client(
        base_url=os.getenv("UNDERCOVER_AGENT", AGENT_URL),
        headers={"X-API-Key": os.environ["UNDERCOVER_API_KEY"]},
        timeout=10,
    )


def resume_claim(claim_id: str) -> None:
    """Ask the agent's service to pick a claim back up.

    A sign-off stands whether or not the service hears about it: the next
    dispatch carries on every claim in progress. So a failed call is only logged.
    """
    try:
        with client() as agent:
            agent.post(f"/api/claims/{claim_id}/resume").raise_for_status()
    except httpx.HTTPError as error:
        logger.warning("The agent's service did not pick up %s: %s", claim_id, error)


def start(path: str, body: dict[str, Any]) -> None:
    """Ask the agent's service to start something, passing on its refusal, or a
    503 when it isn't running or refuses the key. A 401 would sign the handler out."""
    try:
        with client() as agent:
            response = agent.post(path, json=body)
    except httpx.TransportError as error:
        raise HTTPException(503, "The agent's service isn't running") from error
    if response.status_code == codes.UNAUTHORIZED:
        raise HTTPException(503, "The agent's service refused the backend's key")
    if response.is_client_error:
        raise HTTPException(response.status_code, response.json()["detail"])
    response.raise_for_status()


def start_dispatch(agents: int) -> None:
    """Ask the agent's service to start a dispatch with agents claim agents at once."""
    start("/api/dispatches", {"agents": agents})


def start_evaluation(agents: int, eval_set: str, tiny: bool) -> None:
    """Ask the agent's service to start an evaluation of a labelled set."""
    start("/api/evaluations", {"agents": agents, "eval_set": eval_set, "tiny": tiny})


def start_round(started_by: str) -> None:
    """Ask the agent's service to start a round for a handler."""
    start("/api/rounds", {"started_by": started_by})


def decide_proposal(
    round_id: int, proposal_id: int, decision: str, reason: str, handler: str
) -> None:
    """Pass a handler's decision on a proposal to the agent's service."""
    start(
        f"/api/rounds/{round_id}/proposals/{proposal_id}/decide",
        {"decision": decision, "reason": reason, "handler": handler},
    )


def stop_round(round_id: int) -> None:
    """Tell the agent's service a round has stopped.

    The stop stands whether or not the service hears: the backend refuses
    anything more the round records. So a failed call is only logged.
    """
    try:
        with client() as agent:
            agent.post(f"/api/rounds/{round_id}/stop").raise_for_status()
    except httpx.HTTPError as error:
        logger.warning(
            "The agent's service did not hear round %s stop: %s", round_id, error
        )
