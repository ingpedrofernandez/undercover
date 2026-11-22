import pytest
from fastapi.testclient import TestClient

from backend import agent_service, auth
from backend.main import app
from backend.seed import seed
from backend.tests.tokens import StubKeys


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    """Give every test its own freshly seeded database."""
    path = tmp_path / "undercover.db"
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("UNDERCOVER_DB", str(path))
    seed()
    return path


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def resumed(monkeypatch):
    """Record the claims the backend asks the agent's service to resume."""
    claims = []
    monkeypatch.setattr(agent_service, "resume_claim", claims.append)
    return claims


@pytest.fixture(autouse=True)
def signing_keys(monkeypatch):
    """Check tokens against the tests' own key, so no test reaches Supabase."""
    monkeypatch.setattr(auth, "signing_keys", StubKeys)
