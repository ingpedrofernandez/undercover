"""The claim agent's configuration and the improver's recipe, in versions."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import Connection, RowMapping, select

from backend.database import Database, recipe_versions
from backend.database import configuration_versions as versions
from backend.diffs import line_diff
from backend.models import (
    ConfigurationVersion,
    RecipeVersion,
    RunConfiguration,
    VersionScores,
    VersionSummary,
)
from backend.run_records import find_run
from backend.version_scores import all_version_scores, no_scores
from backend.versions import current_version, find_version, to_configuration

router = APIRouter(prefix="/api")


def to_summary(
    row: RowMapping, current: int, scores: dict[int, VersionScores]
) -> VersionSummary:
    """Build a version's line from its row, with its held-out scores."""
    fields = {name: row[name] for name in VersionSummary.model_fields if name in row}
    held_out = scores.get(row["version"], no_scores()).held_out
    return VersionSummary(
        **fields, current=row["version"] == current, held_out=held_out
    )


def find_recipe(db: Connection, version: int) -> RowMapping:
    """Return one recipe version's row, or raise a 404."""
    row = (
        db.execute(select(recipe_versions).where(recipe_versions.c.version == version))
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, f"Recipe version {version} not found")
    return row


def to_recipe(db: Connection, row: RowMapping) -> RecipeVersion:
    """Build a recipe version with its diff from the one it was based on."""
    based_on = row["based_on"]
    before = "" if based_on is None else find_recipe(db, based_on)["recipe"]
    return RecipeVersion(**row, diff=line_diff(before, row["recipe"]))


@router.get("/configuration/current", operation_id="get_current_configuration")
def get_current_configuration(db: Database) -> RunConfiguration:
    """Get the current version's instructions, model and reasoning effort."""
    return to_configuration(current_version(db))


@router.get("/runs/{run_id}/configuration", operation_id="get_run_configuration")
def get_run_configuration(run_id: int, db: Database) -> RunConfiguration:
    """Get the instructions, model and reasoning effort of the version a run uses."""
    version = find_run(db, run_id)["version"]
    return to_configuration(find_version(db, version))


@router.get("/versions", operation_id="list_versions")
def list_versions(db: Database) -> list[VersionSummary]:
    """List every version of the configuration, newest first."""
    current = current_version(db)["version"]
    scores = all_version_scores(db)
    rows = db.execute(select(versions).order_by(versions.c.version.desc())).mappings()
    return [to_summary(row, current, scores) for row in rows.all()]


@router.get("/versions/{version}", operation_id="get_version")
def get_version(version: int, db: Database) -> ConfigurationVersion:
    """Get one version with what it changed from the version it was based on."""
    row = find_version(db, version)
    based_on = None
    if row["based_on"] is not None:
        based_on = find_version(db, row["based_on"])
    before = "" if based_on is None else based_on["instructions"]
    return ConfigurationVersion(
        **to_summary(
            row, current_version(db)["version"], all_version_scores(db)
        ).model_dump(),
        instructions=row["instructions"],
        model_before=None if based_on is None else based_on["model"],
        reasoning_effort_before=(
            None if based_on is None else based_on["reasoning_effort"]
        ),
        diff=line_diff(before, row["instructions"]),
    )


@router.get("/recipes", operation_id="list_recipes")
def list_recipes(db: Database) -> list[RecipeVersion]:
    """List every version of the improver's recipe, newest first, with its diff."""
    rows = db.execute(
        select(recipe_versions).order_by(recipe_versions.c.version.desc())
    ).mappings()
    return [to_recipe(db, row) for row in rows.all()]


@router.get("/recipes/{version}", operation_id="get_recipe")
def get_recipe(version: int, db: Database) -> RecipeVersion:
    """Get one version of the recipe with what it changed from the one before."""
    return to_recipe(db, find_recipe(db, version))
