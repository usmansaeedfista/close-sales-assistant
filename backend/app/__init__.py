"""Close Sales Assistant application package.

- `app.agent` — the single source of agent, model and Close MCP configuration.
- `app.api`   — the FastAPI application serving POST /api/chat.
- `app.cli`   — the terminal client, an alternative front door to the same agent.

The ASGI entrypoint lives in `main.py` beside this package, so the documented
run command stays `uv run uvicorn main:app --reload`.
"""
