"""UnderCover's settings, kept in the database with one row per change, and the
models the claim agent may use, from data/models.json."""

import json
import os

from sqlalchemy import Connection, select

from backend.database import ROOT, settings
from backend.models import AllowedModel, Settings


def current_settings(db: Connection) -> Settings:
    """Return the settings in force: the newest row."""
    row = (
        db.execute(select(settings).order_by(settings.c.setting_id.desc()).limit(1))
        .mappings()
        .one()
    )
    return Settings(
        **json.loads(row["record"]),
        changed_by=row["changed_by"],
        changed_at=row["changed_at"],
    )


def approval_limit(db: Connection) -> float:
    """Return the largest payout that can be paid without a handler's sign-off."""
    return current_settings(db).approval_limit


def needs_sign_off(db: Connection, payout: float) -> bool:
    """Say whether a payout is over the approval limit, so it needs a sign-off."""
    return payout > approval_limit(db)


def allowed_models() -> list[AllowedModel]:
    """Return the models allowed; with MODEL_NAME set, only that one, free."""
    if name := os.getenv("MODEL_NAME"):
        return [
            AllowedModel(
                model=name,
                reasoning_efforts=["default"],
                input_price=0,
                output_price=0,
            )
        ]
    text = (ROOT / "data" / "models.json").read_text(encoding="utf-8")
    return [AllowedModel(**model) for model in json.loads(text)]
