"""ASGI entrypoint for the Close Sales Assistant API.

Run:  uv run uvicorn main:app --reload

The application itself is assembled in app/api.py; this module exists so the run
command names a stable target. Keep it a re-export -- putting configuration or
routes here would split the API across two files and give `--reload` a second
place to watch.

For the terminal client instead:  uv run python -m app.cli
"""

from app.api import app

__all__ = ["app"]
