"""Every call the improver's side makes to the backend. The claim agent's client,
agent/api.py, has no way to the scores or the handlers' decisions."""

from typing import Any

from agent.api import call


def list_models() -> list[dict[str, Any]]:
    """List the models the claim agent may use."""
    return call("GET", "/api/models")


def create_round(thread_id: str, started_by: str) -> dict[str, Any]:
    """Open a round, unless another is open."""
    body = {"thread_id": thread_id, "started_by": started_by}
    return call("POST", "/api/rounds", body)


def get_round(round_id: int) -> dict[str, Any]:
    """Get one round."""
    return call("GET", f"/api/rounds/{round_id}")


def get_round_brief(round_id: int) -> dict[str, Any]:
    """Get what the improver starts from: its recipe and the version it improves."""
    return call("GET", f"/api/rounds/{round_id}/brief")


def get_improver_view(round_id: int) -> dict[str, Any]:
    """Get what the improver may read."""
    return call("GET", f"/api/rounds/{round_id}/view")


def list_missing_evaluations(round_id: int, version: int) -> list[str]:
    """List the evaluations a version still needs."""
    return call("GET", f"/api/rounds/{round_id}/versions/{version}/missing")


def record_round_stage(round_id: int, stage: str) -> dict[str, Any]:
    """Record the stage a round has reached."""
    return call("POST", f"/api/rounds/{round_id}/stage", {"stage": stage})


def record_improver_call(
    round_id: int, input_tokens: int, output_tokens: int, cost: float
) -> dict[str, Any]:
    """Record the tokens and cost of one of the improver's model calls."""
    body = {"input_tokens": input_tokens, "output_tokens": output_tokens, "cost": cost}
    return call("POST", f"/api/rounds/{round_id}/improver-calls", body)


def record_proposal(round_id: int, body: dict[str, Any]) -> dict[str, Any]:
    """Record a proposal waiting for a handler."""
    return call("POST", f"/api/rounds/{round_id}/proposals", body)


def record_proposal_decision(
    round_id: int, proposal_id: int, decision: str, reason: str, handler: str
) -> dict[str, Any]:
    """Record a handler's decision on a proposal."""
    body = {"decision": decision, "reason": reason, "handler": handler}
    path = f"/api/rounds/{round_id}/proposals/{proposal_id}/decision"
    return call("POST", path, body)


def begin_version_evaluations(round_id: int, version: int) -> dict[str, Any]:
    """Ask whether a version may be evaluated within the round's limit."""
    return call("POST", f"/api/rounds/{round_id}/versions/{version}/begin")


def record_verdict(round_id: int) -> dict[str, Any]:
    """Have the backend keep or roll back the version the round tried."""
    return call("POST", f"/api/rounds/{round_id}/verdict")


def finish_round(round_id: int) -> dict[str, Any]:
    """Finish a round."""
    return call("POST", f"/api/rounds/{round_id}/finish")


def stop_working_rounds() -> list[int]:
    """Stop the rounds that were working, and return them."""
    return call("POST", "/api/rounds/stop-working")
