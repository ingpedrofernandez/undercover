"""A round's outcome: testing a version, the verdict, and closing the round.

A version becomes current only in record_verdict, in one transaction.
"""

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, update

from backend.database import configuration_versions as versions
from backend.database import now
from backend.improvement_rule import keep_or_roll_back
from backend.models import EvaluationPermit, Scores, VerdictResult
from backend.proposals import withdraw_waiting
from backend.round_records import (
    find_round,
    open_round,
    round_settings,
    set_round,
    stored_scores,
)
from backend.settings import allowed_models
from backend.spending import evaluation_estimate, spent
from backend.version_scores import missing_evaluations, version_scores
from backend.versions import (
    current_version,
    find_version,
    model_and_effort,
    to_configuration,
)

SET_CLAIMS = 25
WHOLE_EVALUATION = 3 * SET_CLAIMS
NEVER_EVALUATED = "it was approved but never evaluated"
EVALUATIONS_STOPPED = "its evaluations were stopped"


def set_version_status(db: Connection, version: int, status: str) -> None:
    """Change a version's state."""
    db.execute(
        update(versions).where(versions.c.version == version).values(status=status)
    )


def roll_back(db: Connection, row: RowMapping, why: str) -> None:
    """Roll back the version a round tried, saying why."""
    set_version_status(db, row["tried_version"], "rolled_back")
    set_round(db, row["round_id"], verdict="rolled_back", why=why, stage="verdict")


def version_on_trial(db: Connection, row: RowMapping, version: int) -> RowMapping:
    """Return the version a round is testing, or refuse."""
    found = find_version(db, version)
    if row["tried_version"] != version or found["status"] != "testing":
        raise HTTPException(409, f"Version {version} is not being tested in this round")
    return found


def begin_evaluations(db: Connection, round_id: int, version: int) -> EvaluationPermit:
    """Allow a version's evaluations, or roll it back if the round can't afford them."""
    row = open_round(db, round_id)
    tried = version_on_trial(db, row, version)
    settings = round_settings(row)
    left = settings.round_spending_limit - spent(db, round_id)
    model = model_and_effort(tried)[0]
    current_model = model_and_effort(current_version(db))[0]
    estimate = evaluation_estimate(
        db, WHOLE_EVALUATION, model, current_model, allowed_models()
    )
    if estimate > left:
        why = (
            f"the evaluation could cost about ${estimate:.4f} and ${left:.4f} of the"
            " round's limit is left"
        )
        roll_back(db, row, why)
        return EvaluationPermit(allowed=False, why=why, configuration=None, missing=[])
    set_round(db, round_id, stage="evaluating")
    return EvaluationPermit(
        allowed=True,
        why="",
        configuration=to_configuration(tried),
        missing=missing_evaluations(version_scores(db, version)),
    )


def result(db: Connection, round_id: int) -> VerdictResult:
    """Return a round's verdict as it stands in the records."""
    row = find_round(db, round_id)
    return VerdictResult(
        verdict=row["verdict"],
        why=row["why"],
        version=row["tried_version"],
        current_version=current_version(db)["version"],
        before=stored_scores(row["scores_before"]),
        after=stored_scores(row["scores_after"]),
    )


def record_verdict(db: Connection, round_id: int) -> VerdictResult:
    """Keep or roll back the version a round tried, by the rule on its settings."""
    row = open_round(db, round_id)
    if row["tried_version"] is None:
        raise HTTPException(409, f"Round {round_id} has no version to judge")
    version = row["tried_version"]
    version_on_trial(db, row, version)
    scores = version_scores(db, version)
    after = scores.held_out
    if missing_evaluations(scores) or after is None:
        roll_back(db, row, EVALUATIONS_STOPPED)
        return result(db, round_id)
    before = stored_scores(row["scores_before"])
    if before is None:
        raise HTTPException(409, f"Round {round_id} has no scores to compare with")
    keep, why = keep_or_roll_back(after, before, round_settings(row))
    set_version_status(db, version, "kept" if keep else "rolled_back")
    set_round(
        db,
        round_id,
        scores_after=after.model_dump_json(),
        verdict="kept" if keep else "rolled_back",
        why=why,
        stage="verdict",
    )
    return result(db, round_id)


def record_scores_before(db: Connection, row: RowMapping) -> Scores | None:
    """Save the base version's held-out scores on the round, once it has them."""
    scores = version_scores(db, row["base_version"])
    if missing_evaluations(scores) or scores.held_out is None:
        return None
    set_round(db, row["round_id"], scores_before=scores.held_out.model_dump_json())
    return scores.held_out


def finish_round(db: Connection, round_id: int) -> None:
    """Finish a round, rolling back a version it approved but never evaluated."""
    row = open_round(db, round_id)
    version = row["tried_version"]
    if version is not None and find_version(db, version)["status"] == "testing":
        roll_back(db, row, NEVER_EVALUATED)
    withdraw_waiting(db, round_id)
    set_round(db, round_id, stage="finished", finished_at=now())


def stop_round(db: Connection, round_id: int, stopped_by: str) -> None:
    """Stop a round. A version still being tested never becomes current, and one
    already kept stays kept."""
    row = open_round(db, round_id)
    version = row["tried_version"]
    if version is not None and find_version(db, version)["status"] == "testing":
        set_version_status(db, version, "stopped")
    withdraw_waiting(db, round_id)
    set_round(db, round_id, stage="stopped", stopped_by=stopped_by, finished_at=now())
