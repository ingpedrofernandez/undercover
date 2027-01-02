"""The dashboard's build, served by the backend."""

from pathlib import Path

from fastapi import FastAPI

from backend.database import ROOT

BUILD = ROOT / "dashboard" / "dist"


def serve_dashboard(app: FastAPI, build: Path = BUILD) -> None:
    """Serve the dashboard at / if it has been built, behind every API route."""
    if build.is_dir():
        app.frontend("/", directory=build, fallback="index.html")
