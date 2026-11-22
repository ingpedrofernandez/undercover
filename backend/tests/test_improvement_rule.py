import pytest

from backend.improvement_rule import compare, keep_or_roll_back
from backend.models import Margins, Objectives, Scores, SettingsValues

SETTINGS = SettingsValues(
    approval_limit=1000,
    objectives=Objectives(accuracy=0.6, grade=1.0),
    noise=Margins(
        accuracy=0.1, grade=0.15, cost_per_claim=0.15, seconds_per_claim=0.15
    ),
    tolerance=Margins(
        accuracy=0.1, grade=0.15, cost_per_claim=1.0, seconds_per_claim=0.25
    ),
    round_spending_limit=0.5,
    round_agents=25,
)
OLD = Scores(accuracy=0.7, grade=2.0, cost_per_claim=0.002, seconds_per_claim=40)


def new(**changes):
    return OLD.model_copy(update=changes)


def test_a_version_is_kept_for_better_accuracy():
    assert keep_or_roll_back(new(accuracy=0.84), OLD, SETTINGS) == (
        True,
        "accuracy improved",
    )


def test_a_version_is_kept_for_a_lower_cost():
    # 15% of the old $0.002 is $0.0003, so anything under $0.0017 is better.
    assert keep_or_roll_back(new(cost_per_claim=0.0016), OLD, SETTINGS) == (
        True,
        "cost_per_claim improved",
    )


def test_a_version_below_a_floor_is_rolled_back():
    keep, why = keep_or_roll_back(
        new(accuracy=0.58, cost_per_claim=0.001), OLD, SETTINGS
    )
    assert not keep
    assert why == "it missed the objectives on accuracy"
    keep, why = keep_or_roll_back(new(grade=0.9), OLD, SETTINGS)
    assert not keep
    assert why == "it missed the objectives on grade"


def test_a_version_with_a_measure_worse_than_its_tolerance_is_rolled_back():
    # Time may grow by 25% of 40 seconds, to 50 seconds.
    keep, why = keep_or_roll_back(
        new(accuracy=0.84, seconds_per_claim=50.1), OLD, SETTINGS
    )
    assert not keep
    assert why == "seconds_per_claim got worse"


def test_a_version_with_nothing_better_than_its_noise_is_rolled_back():
    assert keep_or_roll_back(new(accuracy=0.75), OLD, SETTINGS) == (
        False,
        "no measure improved by more than the noise",
    )


def test_a_version_with_no_grade_is_rolled_back():
    assert keep_or_roll_back(new(accuracy=0.9, grade=None), OLD, SETTINGS) == (
        False,
        "it has no grade",
    )


def test_a_grade_missing_from_the_current_version_is_neither_better_nor_worse():
    old = OLD.model_copy(update={"grade": None})
    assert compare(new(grade=0.5), old, SETTINGS) == ([], [])
    assert keep_or_roll_back(new(grade=1.5, accuracy=0.84), old, SETTINGS)[0]


@pytest.mark.parametrize(
    ("change", "better"),
    [
        ({"accuracy": 0.8}, []),  # exactly 0.1 better is not more than the noise
        ({"accuracy": 0.81}, ["accuracy"]),
        ({"grade": 2.15}, []),
        ({"grade": 2.16}, ["grade"]),
        ({"cost_per_claim": 0.0017}, []),  # exactly 15% less
        ({"cost_per_claim": 0.00169}, ["cost_per_claim"]),
        ({"seconds_per_claim": 34}, []),  # exactly 15% less
        ({"seconds_per_claim": 33.9}, ["seconds_per_claim"]),
    ],
)
def test_the_noise_boundaries(change, better):
    assert compare(new(**change), OLD, SETTINGS)[0] == better


@pytest.mark.parametrize(
    ("change", "worse"),
    [
        ({"accuracy": 0.6}, []),  # exactly 0.1 worse is within the tolerance
        ({"accuracy": 0.59}, ["accuracy"]),
        ({"grade": 1.85}, []),
        ({"grade": 1.84}, ["grade"]),
        ({"cost_per_claim": 0.004}, []),  # exactly double, a tolerance of 100%
        ({"cost_per_claim": 0.00401}, ["cost_per_claim"]),
        ({"seconds_per_claim": 50}, []),  # exactly 25% more
        ({"seconds_per_claim": 50.1}, ["seconds_per_claim"]),
    ],
)
def test_the_tolerance_boundaries(change, worse):
    assert compare(new(**change), OLD, SETTINGS)[1] == worse


def test_a_value_exactly_on_a_floor_meets_it():
    keep, _ = keep_or_roll_back(
        Scores(accuracy=0.6, grade=1.0, cost_per_claim=0.001, seconds_per_claim=40),
        Scores(accuracy=0.6, grade=1.0, cost_per_claim=0.002, seconds_per_claim=40),
        SETTINGS,
    )
    assert keep
