"""A client for the agent's service that sends its key, as the backend does."""

from fastapi.testclient import TestClient

from agent import service
from backend.tests.tokens import AGENT_KEY


def service_client() -> TestClient:
    """Return a client that may start work on the agent's service."""
    return TestClient(service.app, headers={"X-API-Key": AGENT_KEY})
