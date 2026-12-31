import pytest
from fastapi.testclient import TestClient

from backend import agent_service, auth, judge
from backend.main import app
from backend.seed import seed
from backend.tests.stub_judge import StubJudge
from backend.tests.tokens import AGENT_KEY, StubKeys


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
    """Return a client that sends the agent's key, as the agent does."""
    return TestClient(app, headers={"X-API-Key": AGENT_KEY})


@pytest.fixture(autouse=True)
def agent_key(monkeypatch):
    """Give the backend and the agent the tests' own key."""
    monkeypatch.setenv("UNDERCOVER_API_KEY", AGENT_KEY)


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


@pytest.fixture(autouse=True)
def stub_judge(monkeypatch):
    """Stand in for Jev, so no test calls the judge."""
    monkeypatch.delenv("MODEL_NAME", raising=False)
    stub = StubJudge()
    monkeypatch.setattr(judge, "open_client", lambda: stub)
    return stub
