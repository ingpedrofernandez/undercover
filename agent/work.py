"""The UnderCover Agent's work: dispatches over the queue and evaluations of a
labelled set, from start to finish."""

from collections.abc import Callable
from functools import partial
from typing import Any

from agent import api, dispatcher, harness


def settle(run_id: int, name: str, work: Callable[[], Any]) -> None:
    """Do a run's work and finish it, or mark it stopped if the work fails."""
    try:
        work()
    except Exception as error:  # a failed run must not stay running
        reason = f"{type(error).__name__}: {error}".splitlines()[0]
        api.stop_run(run_id, reason)
        print(f"{name} {run_id} stopped: {reason}", flush=True)
        return
    finished = api.finish_run(run_id)
    print(f"{name} {run_id} {finished['status']}", flush=True)


def dispatch(agents: int, skip: list[str]) -> None:
    """Record a dispatch on the current version, work its claims with up to agents
    claim agents at once, leaving out skip, and finish it."""
    configuration = api.get_current_configuration()
    run_id = api.create_dispatch(agents, configuration["version"])["run_id"]
    print(f"Dispatch {run_id} started, {agents} claim agents at once", flush=True)
    settle(
        run_id,
        "Dispatch",
        partial(dispatcher.run, run_id, agents, skip, configuration),
    )


def work_copies(
    run_id: int,
    agents: int,
    configuration: dict[str, Any],
    round_id: int | None = None,
) -> None:
    """Work an evaluation's copies, then clear their saved progress.

    Nobody signs off a copy, so a copy held for sign-off counts as finished, and
    clearing its thread means nothing ever carries it on.
    """
    for claim_id in dispatcher.run(run_id, agents, [], configuration, round_id):
        thread_id = api.get_claim(claim_id)["thread_id"]
        if thread_id is not None:
            harness.clear_progress(thread_id)


def evaluate(agents: int, eval_set: str, tiny: bool) -> None:
    """Record an evaluation on the current version, work its copies with up to
    agents claim agents at once and finish it."""
    configuration = api.get_current_configuration()
    version = configuration["version"]
    run_id = api.create_evaluation(agents, eval_set, tiny, version, None)["run_id"]
    print(f"Evaluation {run_id} started, {agents} claim agents at once", flush=True)
    settle(run_id, "Evaluation", partial(work_copies, run_id, agents, configuration))


def evaluate_in_round(agents: int, eval_set: str, version: int, round_id: int) -> None:
    """Record a whole-set evaluation of a version in a round and work it."""
    run_id = api.create_evaluation(agents, eval_set, False, version, round_id)["run_id"]
    configuration = api.get_run_configuration(run_id)
    print(f"Evaluation {run_id} started, round {round_id}", flush=True)
    settle(
        run_id,
        "Evaluation",
        partial(work_copies, run_id, agents, configuration, round_id),
    )


def stop_unfinished_runs() -> None:
    """Mark every run an earlier process left running as stopped, and say so."""
    for run in api.stop_runs():
        print(f"Run {run['run_id']} was stopped before it finished", flush=True)
