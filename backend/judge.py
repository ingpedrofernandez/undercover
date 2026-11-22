"""The judge: Jev grades the agent's explanations against the handlers' reasons,
as in labs/week2day5.ipynb.

This is the only place that calls OpenRouter's Decisions endpoint, which is in
alpha, and the only reader of its address.
"""

import asyncio
import logging
import os
from typing import Any

from openrouter import OpenRouter

from backend.models import ClaimGrade, ClaimToGrade, GradeLetter

JEV = "typesafe/jev-1.13"
JUDGE_URL = "https://openrouter.ai"
JUDGE_SECONDS = 10

# Jev numbers the grades by their position in the list, so F is 0 and A is 3.
RUBRIC: dict[GradeLetter, str] = {
    "F": "different grounds from the handler's reason, or it contradicts the"
    " handler's reason",
    "C": "partly the same as the handler's reason: one of the handler's grounds or"
    " the section is missing, or it adds a ground the handler did not give",
    "B": "the same grounds and the same section of the policy wording as the"
    " handler's reason",
    "A": "the same grounds and section as the handler's reason, and clearly better"
    " expressed: clearer for the customer, with the section and the figures,"
    " shorter, and no jargon",
}
GRADES = list(RUBRIC)

JUDGE_QUESTIONS: dict[str, Any] = {
    "grade": {
        "type": "score",
        "instructions": "An expert claims handler decided a travel insurance claim"
        " and gave `handler.reason`, resting on `handler.reference`. Grade how well"
        " `agent.rationale`, with the section in `agent.section`, explains the same"
        " decision.",
        "criteria": [f"{letter}: {text}" for letter, text in RUBRIC.items()],
    },
    "same_grounds": {
        "type": "noul",
        "instructions": "`agent.rationale` gives the same main grounds for the"
        " decision as `handler.reason`",
    },
    "same_section": {
        "type": "noul",
        "instructions": "`agent.section` refers to the same section of the policy"
        " wording as `handler.reference`",
    },
}

logger = logging.getLogger(__name__)


def open_client() -> OpenRouter:
    """Return an OpenRouter client for one batch of grading."""
    return OpenRouter(api_key=os.environ["OPENROUTER_API_KEY"])


def not_graded(claim_id: str) -> ClaimGrade:
    """A claim the judge couldn't grade, which is left out of the average."""
    return ClaimGrade(
        claim_id=claim_id,
        score=None,
        letter=None,
        same_grounds=None,
        same_section=None,
        cost=0,
    )


def undecided(claim_id: str) -> ClaimGrade:
    """A claim the agent didn't decide: an F, without asking the judge."""
    return ClaimGrade(
        claim_id=claim_id,
        score=0,
        letter="F",
        same_grounds=0,
        same_section=0,
        cost=0,
    )


def state_for(claim: ClaimToGrade) -> dict[str, Any]:
    """Return what the judge reads: the handler's answer beside the agent's."""
    return {
        "handler": {
            "decision": claim.handler_decision,
            "reason": claim.handler_reason,
            "reference": claim.handler_reference,
        },
        "agent": {
            "decision": claim.decision,
            "rationale": claim.reason,
            "section": claim.section,
        },
    }


def to_grade(claim_id: str, response: Any) -> ClaimGrade:
    """Read Jev's answers. The letter is the likeliest level, never a rounding."""
    answers = response.answers
    probabilities = answers["grade"].probabilities
    most_likely = max(probabilities, key=probabilities.get)
    return ClaimGrade(
        claim_id=claim_id,
        score=answers["grade"].score,
        letter=GRADES[int(most_likely)],
        same_grounds=answers["same_grounds"].noul,
        same_section=answers["same_section"].noul,
        cost=response.usage.cost or 0,
    )


async def grade_one(decisions: Any, claim: ClaimToGrade) -> ClaimGrade:
    """Grade one claim, with one try inside the time limit."""
    if claim.decision is None:
        return undecided(claim.claim_id)
    try:
        response = await asyncio.wait_for(
            decisions.create_async(
                model=JEV,
                state=state_for(claim),
                questions=JUDGE_QUESTIONS,
                retries=None,
                server_url=os.getenv("JUDGE_URL", JUDGE_URL),
                timeout_ms=JUDGE_SECONDS * 1000,
            ),
            JUDGE_SECONDS,
        )
        return to_grade(claim.claim_id, response)
    except Exception as error:  # one claim the judge can't grade never stops a run
        logger.warning("The judge did not grade %s: %r", claim.claim_id, error)
        return not_graded(claim.claim_id)


async def grade_claims(claims: list[ClaimToGrade]) -> list[ClaimGrade]:
    """Grade an evaluation's claims in parallel; with MODEL_NAME set, none are."""
    if os.getenv("MODEL_NAME"):
        return [not_graded(claim.claim_id) for claim in claims]
    if not claims:
        return []
    async with open_client() as client:
        graded = [grade_one(client.alpha.decisions, claim) for claim in claims]
        return list(await asyncio.gather(*graded))
