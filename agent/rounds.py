"""A round of the improver from start to finish, and resuming after a decision.

Each piece here is one stretch of work: it runs until the improver waits for a
handler or ends. The service holds the one-run lock around each stretch.
"""

import traceback
import uuid
from collections.abc import Callable
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langfuse import get_client, propagate_attributes
from langgraph.types import Command

from agent import harness, improver, improver_api, stop, work
from agent.api import ApiError

START = "Follow your recipe for this round."
RECURSION_LIMIT = 5 * improver.IMPROVER_MODEL_CALLS


def open_round(started_by: str) -> int:
    """Open a round on a new thread, so a reseed never meets old checkpoints."""
    return improver_api.create_round(str(uuid.uuid4()), started_by)["round_id"]


def record_decision(
    round_id: int, proposal_id: int, decision: str, reason: str, handler: str
) -> None:
    """Record a handler's decision before the improver is resumed."""
    improver_api.record_proposal_decision(
        round_id, proposal_id, decision, reason, handler
    )


def stop_working() -> list[int]:
    """Stop the rounds that were working, and return them."""
    return improver_api.stop_working_rounds()


def proposal_body(action: dict[str, Any]) -> dict[str, Any]:
    """Return the backend's record of a proposal the improver is waiting on."""
    args = action["args"]
    if action["name"] == "propose_recipe":
        return {
            "kind": "recipe",
            "instructions": None,
            "model": None,
            "reasoning_effort": None,
            "recipe": args["recipe"],
            "reason": args["reason"],
        }
    return {
        "kind": "change",
        "instructions": args["instructions"],
        "model": args["model"],
        "reasoning_effort": args["reasoning_effort"],
        "recipe": None,
        "reason": args["reason"],
    }


def in_session(round_id: int, thread_id: str, stretch: Callable[[], None]) -> None:
    """Do one stretch of the improver's work in the round's Langfuse session."""
    session = f"improvement-round-{round_id}:{thread_id}"
    with (
        get_client().start_as_current_observation(
            name="improver-round", input=str(round_id)
        ),
        propagate_attributes(session_id=session),
    ):
        stretch()


def advance(round_id: int, start: Any, llm: Any = None) -> None:
    """Run the improver until it waits for a handler, or finish the round.

    A proposal the backend refuses goes back to the improver as a rejection.
    """
    brief = improver_api.get_round_brief(round_id)
    agent = improver.improver(brief["recipe"], llm)
    config = RunnableConfig(
        configurable={"thread_id": brief["thread_id"]},
        callbacks=[harness.tracing()],
        recursion_limit=RECURSION_LIMIT,
    )
    context = improver.ImproverContext(round_id, improver_api.list_models())
    while True:
        result = agent.invoke(start, config, context=context, durability="sync")
        if "__interrupt__" not in result:
            break
        action = result["__interrupt__"][0].value["action_requests"][0]
        try:
            improver_api.record_proposal(round_id, proposal_body(action))
            return
        except ApiError as refused:
            decision = {"type": "reject", "message": refused.detail}
            start = Command(resume={"decisions": [decision]})
    if improver_api.get_round(round_id)["stage"] not in improver.CLOSED:
        improver_api.finish_round(round_id)


def first_evaluations(round_id: int) -> bool:
    """Run what the current version still needs, and say whether it has it all."""
    brief = improver_api.get_round_brief(round_id)
    version = brief["configuration"]["version"]
    for eval_set in improver_api.list_missing_evaluations(round_id, version):
        if stop.is_stopped():
            return False
        work.evaluate_in_round(brief["agents"], eval_set, version, round_id)
    return not improver_api.list_missing_evaluations(round_id, version)


def stretch_safely(round_id: int, stretch: Callable[[], None]) -> None:
    """Do a stretch of work; a failure stops the round rather than leaving it open."""
    thread_id = improver_api.get_round_brief(round_id)["thread_id"]
    try:
        in_session(round_id, thread_id, stretch)
    except Exception:  # a broken stretch must not leave its round open forever
        traceback.print_exc()
        improver_api.stop_working_rounds()
        print(f"Round {round_id} stopped after an error", flush=True)


def begin_work(round_id: int, llm: Any = None) -> None:
    """Run a round's first evaluations if it needs them, then the improver."""

    def stretch() -> None:
        stage = improver_api.get_round_brief(round_id)["stage"]
        if stage == "first_evaluations":
            if not first_evaluations(round_id):
                closed = improver_api.get_round(round_id)["stage"] in improver.CLOSED
                if not closed:
                    improver_api.finish_round(round_id)
                return
            improver_api.record_round_stage(round_id, "improving")
        advance(round_id, {"messages": [HumanMessage(START)]}, llm)

    stretch_safely(round_id, stretch)


def resume(round_id: int, decision: str, reason: str, llm: Any = None) -> None:
    """Carry the improver on from its checkpoint with a handler's decision."""
    answer = (
        {"type": "approve"}
        if decision == "approve"
        else {"type": "reject", "message": reason}
    )
    command = Command(resume={"decisions": [answer]})
    stretch_safely(round_id, lambda: advance(round_id, command, llm))
