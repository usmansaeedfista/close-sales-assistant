# Close Sales Assistant

A chat UI and agent backend that answer questions about your Close CRM data.

The agent uses the **OpenAI Agents SDK** with **Google Gemini** as the model, and
gets all of its CRM capability from Close's **remote MCP server**. Access is
**read-only** (`mcp.read` scope), so the agent cannot create, update or delete.

| | |
|---|---|
| Model provider | Google Gemini |
| Model interface | OpenAI-compatible **Chat Completions** |
| Agent framework | OpenAI Agents SDK |
| CRM integration | Close remote MCP |
| Transport | Streamable HTTP |
| Close scope | `mcp.read` |

**The OpenAI Responses API is NOT used in this V1.** Gemini's OpenAI-compatible
layer does not implement a `/responses` endpoint; see [Limitations](#limitations).

## Architecture

```text
Browser
   ↓
Next.js UI  →  /api/chat (Next route, server-side proxy)
   ↓
Python backend (FastAPI)
   ↓
OpenAI Agents SDK  →  Gemini
   ↓
Close MCP  →  Close CRM
```

The browser only ever talks to `POST /api/chat` on the Next.js server. Both API
keys and the Close MCP connection live in the Python backend and are never sent
to the client.

The agent defines no tools of its own — every Close tool is discovered at
runtime from the MCP server. Close controls that tool surface, so the number of
tools can change without any change here.

## Layout

```text
close-agent/
├── backend/        Python agent (HTTP API + CLI), managed with uv
│   ├── main.py             ASGI entrypoint -- `uvicorn main:app`
│   ├── app/
│   │   ├── agent.py            agent, model and Close MCP configuration
│   │   ├── api.py              FastAPI app, POST /api/chat + GET /api/health
│   │   └── cli.py              terminal client
│   ├── tests/              offline unit tests
│   ├── verify_mcp.py       live MCP verification suite
│   ├── seed_close_data.py  demo-data seeder (Close REST, dev only)
│   ├── pyproject.toml      dependencies and pins
│   ├── uv.lock             resolved versions (committed)
│   └── .env                GEMINI_API_KEY, CLOSE_API_KEY
└── frontend/       Next.js + TypeScript + Tailwind chat UI
    ├── app/            pages and API routes
    ├── components/chat/
    └── lib/
```

## Setup

### Backend

Dependencies are managed with [uv](https://docs.astral.sh/uv/). Install it once
if you do not have it:

```powershell
winget install --id=astral-sh.uv -e
```

Then, from the repository:

```powershell
cd backend
uv sync
```

`uv sync` creates `.venv` and installs the exact versions from `uv.lock` — there
is no separate virtualenv or `pip install` step. Add `--no-dev` to skip the test
dependencies.

Create `backend/.env` (copy `backend/.env.example`):

```env
GEMINI_API_KEY=...
CLOSE_API_KEY=...
GEMINI_MODEL=
```

`GEMINI_MODEL` is optional and defaults to `gemini-3.5-flash-lite`, chosen for
its free-tier allowance. Each model has its **own separate daily quota**, so if
you exhaust one, switching to another gives you a fresh allowance. Models
verified working on a free key: `gemini-3.5-flash-lite`, `gemini-3.5-flash`,
`gemini-3.1-flash-lite`, `gemini-flash-lite-latest`. Note `gemini-2.5-flash` and
`gemini-2.5-flash-lite` are retired for new keys and return 404.

Run the API:

```powershell
uv run uvicorn main:app --reload
```

That serves on `http://127.0.0.1:8000`, which is what the frontend expects, and
reloads on save. `uv run` syncs the environment first, so it is the only command
you need.

Or use the terminal-only CLI instead:

```powershell
uv run python -m app.cli
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:3000

`frontend/.env.local` sets `BACKEND_URL` (defaults to `http://127.0.0.1:8000`).
It is server-side only — never prefix it with `NEXT_PUBLIC_`.

## Verifying it works

Start the backend and frontend, then check each layer in turn. Each step isolates
a different part of the stack, so a failure tells you where the problem is.

**1. Backend is up and MCP connected.** The backend log should show
`Tools discovered: <n>` followed by `Agent ready.` Any non-zero count means
discovery worked; it was 57 when this was written, but that is an observed
value, not a guarantee — Close may add or remove tools at any time.

```powershell
curl http://127.0.0.1:8000/api/health      # {"status":"ok"}
```

**2. Agent reaches real Close data** (bypasses the frontend entirely):

```powershell
curl -X POST http://127.0.0.1:8000/api/chat -H "Content-Type: application/json" `
  -d '{"message":"What is my Close organization name?","conversation":[]}'
```

A correct answer here proves Gemini + Close MCP + Close CRM all work.

**3. Frontend proxy works** (same call through the Next.js server):

```powershell
curl -X POST http://127.0.0.1:3000/api/chat -H "Content-Type: application/json" `
  -d '{"message":"What is my Close organization name?","conversation":[]}'
```

**4. In the browser** at http://localhost:3000, confirm:

- the empty state shows four clickable prompts, and clicking one sends it
- Enter sends, Shift+Enter adds a newline, Send is disabled while empty
- a "Thinking..." indicator appears, then a markdown-formatted answer
- follow-up questions resolve references ("how many are there?" after a list)
- writes are refused: ask "Create a new lead for John Smith"

**5. Secrets never reach the browser.** Open DevTools → Network, and confirm the
only request is to `/api/chat` on localhost:3000 — no request to Google or Close,
and no API key in any payload.

### Running the tests

```powershell
cd backend
uv run pytest
```

These cover the deterministic logic only — request validation, the
`ChatResponse` error contract, rate-limit classification, and the guarantee that
exception text never reaches the caller. They run offline: no Gemini key, no
Close key, no MCP server, no network. For proof that the live integration works,
use `verify_mcp.py` below instead.

### Adding demo data to an empty Close account

A new Close org has nothing to query, so the assistant will correctly answer
"no leads found". To populate it:

```powershell
cd backend
uv run python seed_close_data.py          # dry run - shows what it would create
uv run python seed_close_data.py --yes    # create the records
uv run python seed_close_data.py --undo   # remove exactly what it created
```

It creates 6 leads with contacts, 5 opportunities spanning every pipeline stage,
notes, and 4 tasks (one deliberately overdue so follow-up questions have an
answer). Created ids are stored in `seeded_ids.json`, which is what makes `--undo`
safe - it deletes only those records.

This script uses the Close **REST API**, unlike the agent, which reads through
MCP under a read-only scope and cannot write. Keeping seeding separate is what
preserves that guarantee.

### Proving Close MCP is really being used

A convincing answer is not proof — the model could in principle invent it. Run
the verification suite, which is built to FAIL if MCP were bypassed:

```powershell
cd backend
uv run python verify_mcp.py
```

It checks six things (reported as `7/7 checks passed` — one test records two
assertions): tools are discovered from the remote server; the read-only
scope exposes no write tools; the agent's run contains actual MCP tool calls
(read from the run's audit trail, not the wording of the answer); the answer
contains the exact value Close returned when queried directly; the same question
asked **without** MCP cannot be answered; and a deliberately invalid Close key is
rejected.

The last two matter most. Together they rule out the two ways a passing test
could lie: the model already knowing the answer, and the connection not really
being authenticated.

The backend also logs the tools behind every answer, so you can watch it live:

```text
INFO: Close MCP tools used: org_info, org_users
```

If that line says `No CRM tools were needed`, the answer did not come from Close.

**Reading failures:** the UI deliberately shows short, non-technical messages.
The real cause is always in the backend terminal, which logs the full exception
while returning only a safe message to the browser.

## Example prompts

```text
Show me my recent leads.
What opportunities are currently open?
Summarize my sales pipeline.
Which leads need follow-up?
```

## Limitations

- **Read-only.** Requests to create, update or delete records are refused. Under
  the `mcp.read` scope Close exposes no write tools at all.
- **Chat Completions, not the Responses API.** Gemini does not expose a
  `/responses` endpoint, so the Agents SDK's `OpenAIResponsesModel` cannot be
  used. Verified against Google's compatibility docs, by direct HTTP probes to
  `/v1beta/openai/responses` and `/v1/openai/responses` (both 404), and by
  observing `OpenAIResponsesModel` issue `POST .../responses` and receive 404.
  Using the Responses API would require switching the provider to OpenAI.
- **Gemini free-tier quota is the practical constraint.** Each agent turn costs
  one model request, and the free tier limits both requests/minute and
  requests/day *per model*. The UI distinguishes the two cases: a short throttle
  says "too many requests" and is retried once automatically, while an exhausted
  daily quota says the daily limit is reached and suggests switching model.
  Switching `GEMINI_MODEL` gives a fresh daily allowance.
