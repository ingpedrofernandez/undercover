"""Reading the claim agent's configuration versions: one version, the current one,
and what a run records from the version it uses."""

import os
from typing import Any

from fastapi import HTTPException
from sqlalchemy import Connection, RowMapping, select

from backend.database import configuration_versions as versions
from backend.models import RunConfiguration


def find_version(db: Connection, version: int) -> RowMapping:
    """Return one version's row, or raise a 404."""
    row = (
        db.execute(select(versions).where(versions.c.version == version))
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(404, f"Version {version} not found")
    return row


def current_version(db: Connection) -> RowMapping:
    """Return the current version: the newest one kept."""
    return (
        db.execute(
            select(versions)
            .where(versions.c.status == "kept")
            .order_by(versions.c.version.desc())
            .limit(1)
        )
        .mappings()
        .one()
    )


def model_and_effort(row: RowMapping) -> tuple[str, str]:
    """Return what a version runs on: its own, or MODEL_NAME at default if set."""
    name = os.getenv("MODEL_NAME")
    return (name, "default") if name else (row["model"], row["reasoning_effort"])


def run_values(row: RowMapping) -> dict[str, Any]:
    """Return what a run records about the version it uses."""
    model, effort = model_and_effort(row)
    return {"version": row["version"], "model": model, "reasoning_effort": effort}


def to_configuration(row: RowMapping) -> RunConfiguration:
    """Build what the claim agents are built from. It holds no scores."""
    return RunConfiguration(instructions=row["instructions"], **run_values(row))
