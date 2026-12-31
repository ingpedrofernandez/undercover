from agent.api import client
from backend.tests.tokens import AGENT_KEY


def test_the_agent_sends_its_key_on_every_request():
    with client() as backend:
        assert backend.headers["X-API-Key"] == AGENT_KEY


def test_the_backend_is_on_this_computer_unless_an_address_is_set(monkeypatch):
    monkeypatch.delenv("UNDERCOVER_API", raising=False)
    with client() as backend:
        assert backend.base_url == "http://127.0.0.1:8000"
    monkeypatch.setenv("UNDERCOVER_API", "https://undercover.example")
    with client() as backend:
        assert backend.base_url == "https://undercover.example"
