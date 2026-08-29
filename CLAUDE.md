# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A read-only Close CRM chat assistant. Two services: a Python agent backend
(`backend/`) and a Next.js chat UI (`frontend/`).

Specs, in build order — read the relevant one before changing behavior; the notes
below summarize binding constraints rather than replacing them:

| Version | Backend | Frontend |
|---|---|---|
| V1 (built, working) | [v1.md](v1.md) | [frontend/v1-frontend.md](frontend/v1-frontend.md) |
| V2 (specified, not built) | [v2-backend.md](v2-backend.md) | [frontend/v2-frontend.md](frontend/v2-frontend.md) |

[v2.md](v2.md) is the V2 product brief. The two V2 specs are derived from it and
correct three things it gets wrong about the current codebase — read the derived
specs, not v2.md alone, before implementing.

**Divergences from v1.md, both at the user's direction:**
- The model provider is **Google Gemini**, not OpenAI. `GEMINI_API_KEY` replaces
  `OPENAI_API_KEY`; there is no OpenAI key. The OpenAI *Agents SDK* stays.
- **FastAPI is now used**, which v1.md §3 deferred "unless necessary later". The
  frontend spec's `POST /api/chat` requirement made it necessary.

`frontend/CLAUDE.md` is a single `@AGENTS.md` import, and `frontend/AGENTS.md`
holds a block that `next dev` writes and re-adds on every run. Do not delete it
to clean a diff — it comes straight back; commit it with your work. It points at
`frontend/node_modules/next/dist/docs/`, which is the authority for this Next
version (16.3) over recollection.

## Commands

```powershell
# Backend (from backend/) -- uv owns the venv; never pip install here
uv sync                                    # create/refresh .venv from uv.lock
uv run uvicorn main:app --reload           # HTTP API on :8000
uv run python -m app.cli                   # terminal CLI instead
uv run pytest                              # offline unit tests
uv run pytest tests/test_api.py::test_classify_rate_limit         # one test
uv run python verify_mcp.py                # MCP integration checks (live, costs quota)

# Frontend (from frontend/)
npm run dev            # :3000
npm run build          # production build
npm run lint           # eslint (flat config, eslint.config.mjs)
npx tsc --noEmit       # type-check
```

`backend/seed_close_data.py` populates an empty Close org with demo data via the
Close REST API (`uv run python seed_close_data.py`; dry-run by default; `--yes`
writes, `--undo` reverts using the
ids in `seeded_ids.json`). It is developer tooling and deliberately does NOT go
through MCP -- the agent's read-only guarantee depends on writes never entering
the MCP path. `seeded_ids.json` is gitignored, so `--undo` only works on the
machine that ran `--yes`; without it there is no safe way to identify which
records were seeded.

`backend/verify_mcp.py` is the closest thing to a test suite: six checks that
prove Close MCP is genuinely integrated (tool discovery, read-only scope, the
run's tool-call audit trail, answer-vs-raw-Close-data grounding, a no-MCP
negative control, and a bad-key falsification). Run it after touching the MCP
layer. Checks 3 and 4 run the agent and therefore spend two model requests from
the daily quota; the rest call Close directly and are free. Beyond that,
verification is manual via `POST /api/chat` or the UI.

`backend/tests/` holds the offline unit tests (`pytest`, in the `dev` dependency
group of `pyproject.toml`). They import `app.api` directly — which is safe
because the MCP handshake happens in the FastAPI lifespan, not at import — and
need no credentials, no network and no MCP server. `verify_mcp.py` is the opposite: it
is live, all-or-nothing, and spends real quota. The frontend has no test runner.

## Architecture

```text
Browser → Next /api/chat (server-side proxy) → FastAPI → Agents SDK → Gemini
                                                            ↓
                                                    Close MCP → Close CRM
```

Two boundaries matter, and both are security boundaries:

1. **The browser only ever calls `/api/chat` on the Next server.** `BACKEND_URL`
   is server-side only — never `NEXT_PUBLIC_*`. No key, no Close MCP URL, and no
   Gemini URL may reach client code.
2. **`Close-Scope: mcp.read`** is what actually prevents writes. Under it Close
   exposes no create/update/delete tools at all, so refusal is structural rather
   than the model choosing to decline. Never raise it to `mcp.write_safe` or
   `mcp.write_destructive`.

The agent defines no tools of its own — every one comes from MCP discovery (57
at the time of writing; Close owns that surface, so never assert a fixed count
in code or docs). Never hand-write Close tools or call the Close REST API
directly.

Backend module layout, and why it is shaped this way:

```text
main.py        ASGI entrypoint -- `from app.api import app`, nothing else
app/agent.py   the ONLY source of agent config (AGENT_INSTRUCTIONS, build_model,
               load_credentials, MCP URL/scope/timeouts)
app/api.py     FastAPI app, lifespan, routes, request/response models
app/cli.py     terminal client
```

`app/api.py`, `app/cli.py` and `verify_mcp.py` all do
`from app import agent as config` rather than restating any configuration, so the
API, the CLI and the verification suite cannot drift. **Change agent behavior in
`app/agent.py` only.**

`main.py` stays a bare re-export. The documented run command is
`uv run uvicorn main:app --reload`, so `main` must expose `app`; putting routes or
config there would split the API across two files and give `--reload` a second
place to watch.

The MCP connection is opened **once** in the FastAPI lifespan and reused across
requests, not per request.

Conversation context is replayed by the frontend: it posts the prior turns and
the backend rebuilds the run input from them. The agent itself is stateless.

`GET /api/health` exists solely to drive the header's connection dot, and is
proxied the same way as chat. It reports `starting` while the MCP handshake is in
flight and `down` when the backend is unreachable, so it must never leak
diagnostic detail.

On the UI side `ChatPage.tsx` is the only stateful component — messages, input,
loading, error, and the abort/retry refs all live there, and everything else in
`components/chat/` is presentational. Add UI state there rather than introducing
a second owner.

## Constraints that will otherwise be violated by instinct

- **Chat Completions is not a preference, it is the only option.** Gemini's
  compatibility layer implements `/chat/completions`, `/embeddings`, `/images`,
  `/videos` and `/models` — not the Responses API. `OpenAIResponsesModel` sends
  `POST /v1beta/openai/responses` and gets 404 (verified on the wire; also 404 on
  the `/v1` path). Do not "upgrade" `build_model` to it.
- **Dependencies are managed by uv, not pip.** `pyproject.toml` holds the pins
  and `uv.lock` the resolved versions; both are committed. Use `uv add` / `uv sync`,
  never `pip install` into `backend/.venv` — the next `uv sync` would undo it.
- **The version pins in `backend/pyproject.toml` are load-bearing.**
  `openai-agents` 0.14.6 is broken against `openai` >= 2.54 — every turn died
  with a pydantic `ValidationError` on `InputTokensDetails.cache_write_tokens`.
  0.22.0 fixes it. That bug is invisible at startup; it only fires on the first
  question. `openai` is pinned alongside it (3.5.0); bump the two together or not
  at all.
- **Model availability is per-key and shifts.** `gemini-2.5-flash` and
  `gemini-2.5-flash-lite` are retired for new keys (404). Default is
  `gemini-3.5-flash-lite`. Verified working: `gemini-3.5-flash-lite`,
  `gemini-3.5-flash`, `gemini-3.1-flash-lite`, `gemini-flash-lite-latest`.
  Always probe against the live `/models` list rather than assuming.
- **Free-tier quota is per-model and has two dimensions**: requests/minute AND
  requests/day (as low as 20/day on preview-grade models). One agent turn costs
  one request. `classify_rate_limit` in `app/api.py` splits the two by `quotaId`:
  a per-minute throttle is retried once after the provider's `retryDelay`, while
  per-day exhaustion is never retried because waiting cannot help. Switching
  `GEMINI_MODEL` grants a fresh daily allowance. `MAX_TURNS` is modest for the
  same reason.
- **`ChatResponse.kind` is load-bearing.** The backend answers HTTP 200 even for
  handled failures, so `kind` is the only signal distinguishing a real answer
  from an error. If it is dropped anywhere in the chain (`app/api.py` ->
  `app/api/chat/route.ts` -> `lib/api.ts`), error text renders as a normal
  assistant message and the user loses the retry affordance.
- **`MAX_MESSAGE_CHARS = 4000` is declared three times independently** —
  `app/api.py`, `app/api/chat/route.ts`, and `ChatComposer.tsx` (which also
  derives its character counter from it). The three layers validate separately on
  purpose; changing the limit means changing all three, or the composer will
  cheerfully accept text that a later layer rejects.
- Keep it minimal: no LangChain/LangGraph, database, Redis, Docker, custom MCP
  server, RAG, memory layer, multi-agent orchestration, or CRM dashboard UI.
- Never return backend exception text to the browser. `app/api.py` logs detail
  server-side and returns fixed user-safe strings.
- **Every error response uses the `ChatResponse` shape, including schema errors.**
  A body that fails pydantic validation never reaches `chat()`, so
  `handle_validation_error` in `app/api.py` catches `RequestValidationError` and answers
  `400 {"message": "Invalid request.", "kind": "invalid"}` rather than FastAPI's
  default 422, which names internal field paths and echoes the submitted body.
- **There is deliberately no CORS middleware.** The browser reaches this API only
  through the Next.js server-side proxy, so no page needs cross-origin access to
  it. Do not add one back to "fix" a request that should have gone via the proxy.
