import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.dashboard import serve_dashboard
from backend.main import health

PAGE = "<title>UnderCover</title>"
BROWSER = {"Accept": "text/html"}


@pytest.fixture
def build(tmp_path):
    """Stand in for the dashboard's build."""
    folder = tmp_path / "dist"
    (folder / "assets").mkdir(parents=True)
    (folder / "index.html").write_text(PAGE, encoding="utf-8")
    (folder / "assets" / "index.js").write_text("run()", encoding="utf-8")
    return folder


def client_for(build):
    """Return a client for an app with one API route and the given build."""
    app = FastAPI()
    app.get("/api/health")(health)
    serve_dashboard(app, build)
    return TestClient(app)


@pytest.mark.parametrize("path", ["/", "/claims/CLM-1001", "/scoreboard"])
def test_every_page_gets_the_dashboard(build, path):
    response = client_for(build).get(path, headers=BROWSER)
    assert response.status_code == 200
    assert response.text == PAGE


def test_a_file_is_served_at_its_own_path(build):
    assert client_for(build).get("/assets/index.js").text == "run()"


def test_the_api_comes_before_the_dashboard(build):
    client = client_for(build)
    assert client.get("/api/health", headers=BROWSER).json() == {"status": "ok"}
    unknown = client.get("/api/unknown")
    assert unknown.status_code == 404
    assert unknown.json() == {"detail": "Not Found"}


def test_without_a_build_there_is_no_dashboard(tmp_path):
    client = client_for(tmp_path / "missing")
    assert client.get("/", headers=BROWSER).status_code == 404
    assert client.get("/api/health").status_code == 200
