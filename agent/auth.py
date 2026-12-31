"""Who may start the agent's work: only a caller with its key, as the backend has."""

import os
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader

agent_key = APIKeyHeader(name="X-API-Key", auto_error=False)


def check_agent_key(key: Annotated[str | None, Depends(agent_key)]) -> None:
    """Raise a 401 unless the request carries the agent's key, UNDERCOVER_API_KEY."""
    expected = os.environ["UNDERCOVER_API_KEY"]
    if key is None or not secrets.compare_digest(key.encode(), expected.encode()):
        raise HTTPException(401, "The agent's key is missing or wrong")
