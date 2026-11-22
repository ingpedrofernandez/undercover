"""A version's scores: the averages of the whole-set evaluations its rounds ran."""

from collections import defaultdict
from statistics import mean

from sqlalchemy import Connection, RowMapping, select

from backend.database import runs
from backend.models import EvalSet, ScoredClaim, Scores, VersionScores
from backend.scored_runs import scored_by_run
from backend.scoring import measures


def counted_runs(db: Connection) -> list[RowMapping]:
    """Return the runs that count: finished, whole-set, run by a round."""
    return list(
        db.execute(
            select(runs.c.run_id, runs.c.version, runs.c.eval_set)
            .where(
                runs.c.kind == "evaluation",
                runs.c.status == "finished",
                runs.c.round_id.is_not(None),
                runs.c.tiny.is_(False),
            )
            .order_by(runs.c.run_id)
        ).mappings()
    )


def run_scores(claims: list[ScoredClaim]) -> Scores:
    """Return one run's scores; its grade is the mean of its graded claims."""
    found = measures(claims, None)
    return Scores(
        accuracy=found.accuracy,
        grade=found.grade,
        cost_per_claim=found.cost_per_claim,
        seconds_per_claim=found.seconds_per_claim,
    )


def average(scores: list[Scores]) -> Scores | None:
    """Return the mean of some runs' scores, the grade over the runs that have one."""
    if not scores:
        return None
    grades = [s.grade for s in scores if s.grade is not None]
    return Scores(
        accuracy=mean(s.accuracy for s in scores),
        grade=mean(grades) if grades else None,
        cost_per_claim=mean(s.cost_per_claim for s in scores),
        seconds_per_claim=mean(s.seconds_per_claim for s in scores),
    )


def all_version_scores(db: Connection) -> dict[int, VersionScores]:
    """Return the scores of every version that has counted runs."""
    rows = counted_runs(db)
    scored = scored_by_run(db, [row["run_id"] for row in rows])
    by_set: dict[tuple[int, str], list[Scores]] = defaultdict(list)
    for row in rows:
        by_set[row["version"], row["eval_set"]].append(
            run_scores(scored[row["run_id"]])
        )
    return {
        version: VersionScores(
            evaluation=average(by_set[version, "evaluation"]),
            held_out=average(by_set[version, "held_out"]),
            evaluation_runs=len(by_set[version, "evaluation"]),
            held_out_runs=len(by_set[version, "held_out"]),
        )
        for version in {row["version"] for row in rows}
    }


def no_scores() -> VersionScores:
    """The scores of a version with no counted runs."""
    return VersionScores(
        evaluation=None, held_out=None, evaluation_runs=0, held_out_runs=0
    )


def version_scores(db: Connection, version: int) -> VersionScores:
    """Return one version's scores."""
    return all_version_scores(db).get(version, no_scores())


def missing_evaluations(scores: VersionScores) -> list[EvalSet]:
    """Return the sets still to run: one on the evaluation set, two held out."""
    evaluation: list[EvalSet] = ["evaluation"]
    held_out: list[EvalSet] = ["held_out"]
    return evaluation * max(0, 1 - scores.evaluation_runs) + held_out * max(
        0, 2 - scores.held_out_runs
    )
