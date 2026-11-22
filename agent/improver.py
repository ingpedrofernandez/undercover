"""The improver: a second agent that proposes better versions of the claim agent,
in the style of labs/week2day5.ipynb. Its instructions, tools, middleware and agent."""

import contextvars
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, cast

from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    ToolCallRequest,
)
from langchain.tools import ToolRuntime
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_deepseek import ChatDeepSeek

from agent import harness, improver_api, stop, work
from agent.api import ApiError

IMPROVER_MODEL = "openai/gpt-6-luna"
IMPROVER_EFFORT = "medium"
IMPROVER_RETRIES = 5
IMPROVER_TIMEOUT_SECONDS = 300
IMPROVER_MODEL_CALLS = 30
CLOSED = ("finished", "stopped")

INSTRUCTIONS = """You improve the configuration of UnderCover's claim agent, an AI
agent that decides travel insurance claims.

## Your goal

Find a change to the claim agent's instructions, model or reasoning effort that
generalizes to claims it hasn't seen, so that it decides and explains them better on
the held-out set, within the business objectives and what's left of the round's
spending limit. If the results show no change worth trying, finishing without a
proposal is a good outcome.

## What the claim agent works from

The claim agent has its instructions, which hold the contents of neither document,
and tools for reading the rest: the claim, the customer's policy and earlier claims,
searching and reading sections of the policy wording and the claims manual, and
working out a payout. A good change helps it use these well.

## Limits

- A change never names a claim, a customer or a specific case. It states a rule that
  holds for any claim.
- You see the held-out set's scores only, and the rule that keeps or rolls back a
  version is applied by code.
- Nothing you propose takes effect until a handler approves it. A rejection comes
  with the handler's reason, which your next proposal should answer.

# Your recipe

{recipe}
"""


@dataclass
class ImproverContext:
    """What the improver's tools know besides its messages."""

    round_id: int
    models_allowed: list[dict[str, Any]]


def is_allowed(
    model: str | None, effort: str | None, models: list[dict[str, Any]]
) -> bool:
    """Say whether a model and reasoning effort are among the models allowed."""
    return any(
        allowed["model"] == model and effort in allowed["reasoning_efforts"]
        for allowed in models
    )


@tool
def read_results(runtime: ToolRuntime[ImproverContext]) -> str:
    """Read the current version of the claim agent's configuration, its scores,
    its mistakes and weakest explanations on the evaluation set, the earlier rounds,
    the objectives, the spending limit left and the models allowed."""
    view = improver_api.get_improver_view(runtime.context.round_id)
    return json.dumps(view, indent=2)


@tool(parse_docstring=True)
def propose_change(
    instructions: str,
    model: str,
    reasoning_effort: str,
    reason: str,
    runtime: ToolRuntime[ImproverContext],
) -> str:
    """Propose a new version of the claim agent's configuration for a handler.

    Args:
        instructions: The claim agent's complete instructions
        model: One of the models allowed
        reasoning_effort: A reasoning level allowed for that model
        reason: Why this change should improve the scores
        runtime: The tool's runtime, filled in by the framework
    """
    context = runtime.context
    if not is_allowed(model, reasoning_effort, context.models_allowed):
        return (
            f"{model} at {reasoning_effort} isn't allowed. Choose from the models"
            " allowed."
        )
    version = improver_api.get_round(context.round_id)["tried_version"]
    return f"Approved as version {version}. Run the evaluation next."


def verdict_text(verdict: dict[str, Any]) -> str:
    """Word the backend's verdict for the improver."""
    kept = "Kept" if verdict["verdict"] == "kept" else "Rolled back"
    scores = {"held_out_before": verdict["before"], "held_out_after": verdict["after"]}
    return (
        f"{kept} version {verdict['version']}: {verdict['why']}. Version"
        f" {verdict['current_version']} is now the current version.\n"
        f"{json.dumps(scores, indent=2)}"
    )


@tool
def run_evaluation(runtime: ToolRuntime[ImproverContext]) -> str:
    """Run the approved version once on the evaluation set and twice on the
    held-out set, then have it kept or rolled back."""
    round_id = runtime.context.round_id
    version = improver_api.get_round(round_id)["tried_version"]
    if version is None:
        return "There's no new version to evaluate. Propose a change first."
    permit = improver_api.begin_version_evaluations(round_id, version)
    if not permit["allowed"]:
        return f"Refused: {permit['why']}. Version {version} was rolled back."
    agents = improver_api.get_round_brief(round_id)["agents"]
    for eval_set in permit["missing"]:
        # A graph compiled without a checkpointer would save into this thread.
        contextvars.Context().run(
            work.evaluate_in_round, agents, eval_set, version, round_id
        )
    return verdict_text(improver_api.record_verdict(round_id))


@tool(parse_docstring=True)
def propose_recipe(
    recipe: str, reason: str, runtime: ToolRuntime[ImproverContext]
) -> str:
    """Propose a new version of your recipe for a handler to review.

    Args:
        recipe: The complete new recipe
        reason: What this round showed, and why the new recipe should do better
        runtime: The tool's runtime, filled in by the framework
    """
    return f"Recipe approved for the rounds after round {runtime.context.round_id}."


IMPROVER_TOOLS = [read_results, propose_change, run_evaluation, propose_recipe]


def within_models(request: ToolCallRequest) -> bool:
    """Ask a handler only about a change within the models allowed."""
    args = request.tool_call["args"]
    context = cast(ImproverContext, request.runtime.context)
    return is_allowed(
        args.get("model"), args.get("reasoning_effort"), context.models_allowed
    )


def must_end(round_id: int) -> bool:
    """Say whether the round has stopped or spent its limit."""
    if stop.is_stopped():
        return True
    found = improver_api.get_round(round_id)
    limit = found["settings"]["round_spending_limit"]
    return found["stage"] in CLOSED or found["cost"] >= limit


class RoundGuard(AgentMiddleware):
    """Keeps the improver to its round: one tool call per reply, no model call
    after a stop or past the limit, and every reply's cost recorded."""

    def wrap_model_call(
        self,
        request: ModelRequest,
        handler: Callable[[ModelRequest], ModelResponse],
    ) -> Any:
        """Call the model unless the round's work has ended, and record the cost."""
        round_id = cast(ImproverContext, request.runtime.context).round_id
        if must_end(round_id):
            return ModelResponse(result=[AIMessage("The round's work has ended.")])
        settings = {**request.model_settings, "parallel_tool_calls": False}
        response = handler(request.override(model_settings=settings))
        usage = response.result[0].response_metadata["token_usage"]
        improver_api.record_improver_call(
            round_id, usage["prompt_tokens"], usage["completion_tokens"], usage["cost"]
        )
        return response

    def wrap_tool_call(self, request: ToolCallRequest, handler: Callable) -> Any:
        """Hand a backend refusal back to the improver."""
        try:
            return handler(request)
        except ApiError as error:
            return ToolMessage(
                content=f"Refused: {error.detail}",
                name=request.tool_call["name"],
                tool_call_id=request.tool_call["id"],
                status="error",
            )


def model_settings() -> tuple[str, str]:
    """Return the improver's model and effort: Luna at medium, or MODEL_NAME."""
    name = os.getenv("MODEL_NAME")
    return (name, "default") if name else (IMPROVER_MODEL, IMPROVER_EFFORT)


def improver_model() -> ChatDeepSeek:
    """Return the improver's model, through OpenRouter."""
    name, effort = model_settings()
    return harness.model(name, effort, IMPROVER_RETRIES, IMPROVER_TIMEOUT_SECONDS)


def improver(recipe: str, llm: BaseChatModel | None = None) -> harness.Agent:
    """Build the improver for a recipe, pausing at each proposal for a handler."""
    decisions: list[Any] = ["approve", "reject"]
    approval = HumanInTheLoopMiddleware(
        interrupt_on={
            "propose_change": {"allowed_decisions": decisions, "when": within_models},
            "propose_recipe": {"allowed_decisions": decisions},
        }
    )
    limit = ModelCallLimitMiddleware(
        thread_limit=IMPROVER_MODEL_CALLS, exit_behavior="end"
    )
    middleware: list[Any] = [RoundGuard(), approval, limit]
    return create_agent(
        model=llm or improver_model(),
        tools=IMPROVER_TOOLS,
        system_prompt=INSTRUCTIONS.format(recipe=recipe),
        middleware=middleware,
        context_schema=ImproverContext,
        checkpointer=harness.checkpointer(),
        name="improver",
    )
