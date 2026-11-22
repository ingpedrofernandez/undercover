"""The settings a senior handler can change, and the models allowed."""

import json

from fastapi import APIRouter
from sqlalchemy import insert

from backend.auth import SeniorHandler
from backend.database import Database, now, settings
from backend.models import AllowedModel, Settings, SettingsValues
from backend.settings import allowed_models, current_settings

router = APIRouter(prefix="/api")


@router.get("/settings", operation_id="get_settings")
def get_settings(db: Database) -> Settings:
    """Get the settings in force, with who last changed them and when."""
    return current_settings(db)


@router.put("/settings", operation_id="update_settings")
def update_settings(
    request: SettingsValues, handler: SeniorHandler, db: Database
) -> Settings:
    """Record new settings as the signed-in senior handler."""
    db.execute(
        insert(settings).values(
            record=json.dumps(request.model_dump()),
            changed_by=handler.name,
            changed_at=now(),
        )
    )
    return current_settings(db)


@router.get("/models", operation_id="list_models")
def list_models() -> list[AllowedModel]:
    """List the models the claim agent may use, with their efforts and prices."""
    return allowed_models()
