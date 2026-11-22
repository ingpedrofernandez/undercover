"""The rule that keeps or rolls back a new version, as in labs/week2day5.ipynb."""

from backend.models import Scores, SettingsValues

RULE = (
    "A new version is kept when it meets the objectives, at least one measure"
    " improves by more than its noise and none gets worse by more than its"
    " tolerance. A version without a grade is rolled back."
)
DIFFERENCES = ("accuracy", "grade")
FRACTIONS = ("cost_per_claim", "seconds_per_claim")
PLACES = 9


def above(value: float, limit: float) -> bool:
    """True when value is past limit, so a value exactly on it never counts."""
    return round(value - limit, PLACES) > 0


def compare(
    new: Scores, old: Scores, settings: SettingsValues
) -> tuple[list[str], list[str]]:
    """Which measures got better by more than the noise, and which got worse by
    more than the tolerance. A grade missing on either side is neither."""
    better, worse = [], []
    for name in DIFFERENCES:
        after, before = getattr(new, name), getattr(old, name)
        if after is None or before is None:
            continue
        if above(after, before + getattr(settings.noise, name)):
            better.append(name)
        if above(before - getattr(settings.tolerance, name), after):
            worse.append(name)
    for name in FRACTIONS:
        after, before = getattr(new, name), getattr(old, name)
        if above(before * (1 - getattr(settings.noise, name)), after):
            better.append(name)
        if above(after, before * (1 + getattr(settings.tolerance, name))):
            worse.append(name)
    return better, worse


def keep_or_roll_back(
    new: Scores, old: Scores, settings: SettingsValues
) -> tuple[bool, str]:
    """Decide whether to keep a new version, and say why."""
    if new.grade is None:
        return False, "it has no grade"
    floors = settings.objectives
    missed = [
        name
        for name, value, floor in (
            ("accuracy", new.accuracy, floors.accuracy),
            ("grade", new.grade, floors.grade),
        )
        if above(floor, value)
    ]
    if missed:
        return False, f"it missed the objectives on {', '.join(missed)}"
    better, worse = compare(new, old, settings)
    if worse:
        return False, f"{', '.join(worse)} got worse"
    if not better:
        return False, "no measure improved by more than the noise"
    return True, f"{', '.join(better)} improved"
