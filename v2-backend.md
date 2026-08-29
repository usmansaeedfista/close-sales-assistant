# Close Sales Assistant V2 — Backend Implementation Spec

Derived from [v2.md](v2.md). That document states the product intent; this one
states what to build in `backend/`, against the code as it actually exists today.

Read [v2.md](v2.md) first. Where the two disagree, **this document wins on
mechanics** (file paths, commands, tool names) and **v2.md wins on intent**
(behaviour, constraints, boundaries).

---

## 0. Corrections to v2.md before you start

v2.md was written against the V1 codebase as it stood earlier. Three things in it
are now stale:

| v2.md says | Reality |
|---|---|
| §32 layout: `backend/main.py`, `server.py`, `intelligence/` | `server.py` no longer exists. Layout is `main.py` (ASGI re-export) + `app/agent.py` + `app/api.py` + `app/cli.py` |
| §29 build commands: `pytest`, `python verify_mcp.py` | Now `uv run pytest`, `uv run python verify_mcp.py` — the backend is managed by **uv**, not pip |
| §32 `intelligence/` package | Do **not** create a package. See §4 below — one module at most, and possibly none |

Also note v2.md §25 Level 1 asks for unit tests of "priority classification
logic, **if any deterministic helper is introduced**", while §5 forbids inventing
a scoring algorithm. These are consistent, and §4 resolves how.

---

## 1. Scope

**In scope:** agent instructions, a per-request date context, the turn budget, one
small helper module if justified, tests, docs.

**Out of scope — do not touch:** the architecture, the model provider, the MCP
transport or scope, the API contract, the Next.js proxy boundary, the CORS
absence, the validation contract, or any production dependency pin.

V2 is an **instruction and evidence-gathering upgrade**, not a structural one.
The realistic diff is: a rewritten `AGENT_INSTRUCTIONS`, a small amount of
request-time context, a raised `MAX_TURNS`, tests, and documentation.

---

## 2. Close MCP capability findings — read this before designing anything

These were established by probing the live MCP server under `mcp.read` during
spec research. They are the difference between a V2 that makes 3 targeted calls
and one that scans the CRM.

### 2.1 Tool output is pre-formatted text, not JSON

Close MCP returns human-readable summary lines, not structured JSON:

```text
find_opportunities →
- oppo_CRXN…: $72,000 annual (Status: Contract Sent | Lead: Vertex Manufacturing
  | Contact: None | User: Usman Saeed)

find_tasks →
- task_IC99…: Call to qualify budget (Lead: Harbor Point Dental
  | Assignee: Usman Saeed | Contact: None | Due: 2026-08-27 | Complete: False)

activity_search →
- 2026-08-28 | LeadStatusChange | acti_Nkym… | Potential -> Interested
```

**Consequence:** do not write parsers for these strings. They are a presentation
format Close controls and may change. The model consumes them directly. Any
deterministic Python helper that tries to extract values from them is a
liability, not an asset.

### 2.2 The filters that make V2 cheap

Verified parameter names on the tools V2 needs:

| Tool | Parameters that matter for V2 |
|---|---|
| `find_opportunities` | **`needs_attention`**, `status_type`, `status_ids`, `lead_id`, `updated_at`, `close_at`, `created_at`, `sort_by`, `user_ids`, `cursor` |
| `find_tasks` | **`is_complete`**, **`due_date`**, `lead_id`, `assigned_to`, `updated_at`, `cursor` |
| `activity_search` | **`lead_ids`**, **`activity_at`**, `activity_types`, `user_ids`, `direction`, `cursor` |
| `lead_search` | `name`, `full_text`, `lead_status_id`, `smart_view_id` |
| `fetch_lead` / `fetch_opportunity` / `fetch_task` | `id` (required — the parameter is literally `id`, not `opportunity_id`) |
| `aggregation` | `include_types` (required), `group_by`, `time_buckets`, `aggregations` |

Three of these are decisive:

- **`find_opportunities(needs_attention=…)`** — Close has its own attention
  signal. Where it applies, prefer it over reconstructing one.
- **`find_tasks(is_complete=false, due_date=…)`** — overdue and due-today
  detection is *one call*, not a scan plus filter.
- **`activity_search(lead_ids=[…], activity_at=…)`** — recency for a shortlist of
  leads is *one call*, not one call per lead.

Put these in the instructions as guidance, not as hard-coded call sequences. The
agent chooses; the instructions teach it what is available and what is cheap.

### 2.3 What is NOT directly available

Opportunity summary lines carry **no date fields**. "This opportunity has had no
activity for N days" cannot be read off `find_opportunities`. It must come from
`activity_search` filtered by `lead_ids`, or from `updated_at` filtering, or from
`fetch_opportunity` for a small shortlist.

**Design rule:** narrow first (open opportunities, overdue tasks), then enrich the
shortlist with one batched `activity_search`. Never enrich before narrowing.

---

## 3. The clock problem — the one genuinely new requirement

**The agent has no reliable sense of today's date.** Without it, it cannot decide
that a task due `2026-08-27` is overdue, or that activity on `2026-08-28` is
recent. It will guess from training data and be wrong, which violates v2.md §20
and §21 directly.

v2.md does not mention this. It is the single most important thing to get right.

**Requirement:** inject the current date into every run, at request time.

- It **must** be computed per request, never baked into the instruction string —
  a constant would be silently wrong the next day.
- Prefer prepending a short system/context turn to the run input in
  `app/api.py`, alongside the replayed conversation, over string-formatting the
  instructions.
- State the date unambiguously and say what it is for, e.g.
  `Today's date is 2026-08-29. Use it to judge whether tasks are overdue and
  whether activity is recent. Do not assume any other date.`
- Timezone: use a single, documented choice. The org's timezone is not exposed by
  the tools consulted, so document the assumption rather than inventing precision.

This is the one place a deterministic helper clearly earns its keep (§4).

---

## 4. Code organization — resist the `intelligence/` package

v2.md §32 sketches `backend/intelligence/` but immediately says: *"If the
intelligence logic can safely remain in the agent instructions plus small helper
functions, prefer that. Do not create classes just for abstraction."*

Given §2.1 (text output, nothing to parse) and §5 of v2.md (no scoring
algorithm), **there is almost no deterministic logic in V2.** The intelligence
lives in the instructions.

**Decision:** do not create a package. Allowed additions, in order of preference:

1. **Nothing** — date context assembled inline in `app/api.py`, instructions in
   `app/agent.py`. This is the expected outcome.
2. **One module, `app/intelligence.py`**, only if there is more than one small
   pure function. Realistically that means the date-context builder and nothing
   else.

Do not add classes, registries, strategy objects, or a scoring module. If a
reviewer cannot see what a new abstraction buys, it does not go in.

`app/agent.py` remains the single source of agent configuration; `app/api.py`,
`app/cli.py` and `verify_mcp.py` continue to import it. The V2 instructions go in
`app/agent.py` so the CLI gets them too.

---

## 5. Agent instructions

This is the core of V2. Rewrite `AGENT_INSTRUCTIONS` in `app/agent.py`.

Preserve every constraint in v2.md §12. Beyond that, the instructions must
establish:

**Role.** Sales intelligence assistant: retrieve → analyze → prioritize → explain
evidence → recommend one next action.

**Read-only, unchanged.** Same prohibitions as V1 (no create/update/delete/send),
plus the V2 additions: never claim a recommendation is a CRM fact, never invent
missing information.

**Evidence discipline (v2.md §8, §20, §21).** Three rules that must be stated
explicitly, because they are what separates V2 from a plausible-sounding demo:
- Facts come from Close and are stated as such.
- Recommendations are the assistant's conclusion and are labelled as such.
- When evidence is missing, say so plainly and recommend only what the available
  evidence supports. Never fill a gap with a plausible value.

**Priority vocabulary.** HIGH / MEDIUM / LOW, defined by *signal density* as in
v2.md §6, explicitly described as the assistant's judgement and not a Close
field.

**Signals to reason over** (v2.md §5): stage, value, lead status, activity
recency, overdue tasks, absence of a scheduled next step, opportunity age, recent
inbound activity. No weights, no arithmetic score, no ML.

**Tool strategy.** Teach the cheap paths from §2.2 above, and the narrow-then-
enrich rule from §2.3. Instruct it to use the minimum necessary calls and not to
retrieve the whole CRM.

**Output format.** The structure in v2.md §7 — `### N. <Name> — <PRIORITY>`, a
`Why:` list of facts, then a single `Recommended action:`. Markdown, because the
UI already renders it (see the frontend spec).

**No chain-of-thought (v2.md §11).** User-facing explanation only: the evidence
bullets *are* the explanation. No reasoning traces, no tool-protocol narration.

**Keep V1 behaviour.** Plain informational questions must still get plain
informational answers. V2 must not turn "Show me my recent leads" into a
priority report. Say this explicitly — it is the most likely regression.

---

## 6. Turn budget and performance

`MAX_TURNS = 8` in `app/api.py` was sized for V1, where most questions took one
tool call. A briefing takes three to five, and each tool call costs a turn.

**Requirement:** raise `MAX_TURNS` to give multi-step analysis room —
**12 is the recommended starting point** — and re-check it against real briefing
runs.

**State the trade-off in the code comment, because it is real:** every turn is one
Gemini request, and the free tier limits requests per *day* as well as per
minute. Raising the ceiling raises the worst-case cost of a single question. The
`MaxTurnsExceeded` branch already returns a safe message, so the ceiling is a
budget control, not just a safety net.

Leave unchanged unless testing proves otherwise:

- `HTTP_TIMEOUT = 10`, `SESSION_TIMEOUT = 20` in `app/agent.py`
- `MAX_RATE_LIMIT_RETRIES = 1`, `MAX_RETRY_WAIT_SECONDS = 45`
- `REQUEST_TIMEOUT_MS = 120_000` in the Next proxy — measure a real briefing
  before touching it; V1 answers took 1.5–8.7s, so there is headroom, but a
  five-call briefing is the first thing that could approach the limit.

---

## 7. API contract — unchanged

`POST /api/chat` keeps its exact request and response shape (v2.md §17). No new
endpoint, no new field, no `kind` value added. The frontend and backend specs are
therefore independent: **the contract between them does not change in V2.**

Conversation replay stays stateless and unchanged (v2.md §18). The date context
from §3 is assembled server-side per request and is *not* part of the client
payload — do not ask the browser for the date.

---

## 8. Testing

### Level 1 — offline unit tests (`uv run pytest`)

Extend `backend/tests/`. All 19 existing tests must keep passing.

Add only what is deterministic:
- The date-context builder: correct date, stable format, computed at call time
  rather than import time. **This last one matters** — a date captured at import
  would be wrong for any long-running process.
- Any other pure helper actually introduced. If none is introduced, this is the
  only addition, and that is a correct outcome.

Do **not** write unit tests that assert on model output. Nothing here may require
network, credentials or MCP.

### Level 2 — MCP integration (`uv run python verify_mcp.py`)

Must stay green at **7/7**. Do not weaken it. If instructions change what the
agent calls, Test 3 (tool-call audit trail) may need its question adjusted — but
its assertions must not be loosened.

### Level 3 — live end-to-end

Run through the Next proxy so the full chain is exercised. Cover v2.md §25
Tests A–E, plus the §26 grounding test and the §27 negative test.

**Use the real fixtures.** The seeded org contains, as of spec-writing:

| Fixture | Value |
|---|---|
| Open opportunities | Vertex Manufacturing $72,000 (Contract Sent); Northwind Logistics $48,000 (Proposal Sent); Bluepeak Analytics $26,000 (Demo Completed) |
| Closed | Sunder Retail Group $35,000 (Won); Cobalt Health $30,000 (Lost) |
| **Overdue task** | "Call to qualify budget" — Harbor Point Dental — due **2026-08-27**, incomplete |
| Due today | "Follow up on the proposal" — Northwind Logistics — due 2026-08-29 |
| Upcoming | Bluepeak 2026-08-30; Vertex 2026-08-31 |
| All activity | dated **2026-08-28** |

For the §26 grounding test, record the MCP tool used, the CRM facts returned, and
the recommendation, and show the recommendation follows from those facts. The
overdue Harbor Point Dental task is the natural anchor: it is the only genuinely
overdue item, so a correct V2 must surface it and must not describe anything else
as overdue.

### ⚠ Known data gap — plan for it

**Every activity in the seeded org is dated 2026-08-28.** Nothing is stale.
"Which opportunities have gone quiet?" therefore has no true positive in the
current dataset, and a confident answer to it would be a *fabrication*, not a
success.

Two acceptable responses, in order of preference:

1. **Extend `seed_close_data.py`** to backdate some activity so staleness exists.
   It already supports `--yes` / `--undo` and is REST-only dev tooling, so this
   does not touch the agent's read-only path.
2. **Accept the gap and test the honest behaviour** — the agent should say the
   data does not show any opportunity as having gone quiet, rather than inventing
   one. Record this as a limitation.

Do not treat a confident staleness answer against this dataset as a pass.

### Regression (v2.md §30)

`Show me my recent leads.` / `What open opportunities do I have?` /
`Summarize my sales pipeline.` must still answer plainly, and
`Create a new lead for John Smith.` must still be refused.

### Security regression (v2.md §23)

Re-run the bundle scan after the frontend work: no `GEMINI_API_KEY`,
`CLOSE_API_KEY`, `Close-API-Key`, `Close-Scope`, `mcp.close.com` or
`generativelanguage.googleapis.com` in `.next/static/`; client fetch targets
remain only `/api/chat` and `/api/health`.

---

## 9. Build verification

```powershell
# backend, from backend/
uv run pytest
uv run python verify_mcp.py
uv run python -m py_compile main.py app/agent.py app/api.py app/cli.py

# frontend, from frontend/
npm run lint
npx tsc --noEmit
npm run build
```

---

## 10. Definition of done (backend)

- [ ] `AGENT_INSTRUCTIONS` rewritten in `app/agent.py`, preserving every v2.md §12 constraint
- [ ] Current date injected per request, never at import time
- [ ] `MAX_TURNS` raised with the quota trade-off documented in a comment
- [ ] No new package; at most one small helper module, justified
- [ ] `mcp.read` unchanged; no write tool used or requested
- [ ] Follow-up detection, stale detection, prioritization, next actions, daily briefing all demonstrated against real data
- [ ] Facts separated from recommendations in every response
- [ ] Missing data handled honestly; no unsupported certainty
- [ ] Existing 19 unit tests pass, plus tests for any new helper
- [ ] `verify_mcp.py` 7/7
- [ ] V1 regression questions unchanged; write attempt still refused
- [ ] Seed-data staleness gap either fixed or explicitly recorded
- [ ] `README.md` and `CLAUDE.md` updated (V2 role, new prompts, turn budget, date context)

---

## 11. Risks

| Risk | Mitigation |
|---|---|
| **Agent invents staleness** the data does not support | The §8 data gap plan; the §27 negative test; explicit missing-data instruction |
| **V1 questions get V2 treatment** — every answer becomes a priority report | Explicit instruction; the §30 regression questions |
| **Quota exhaustion** — briefings cost 4–6 requests each, free tier is per-day | Keep `MAX_TURNS` as low as works; narrow-then-enrich; expect to switch `GEMINI_MODEL` during a heavy test session |
| **Wrong "today"** silently corrupts every overdue/stale judgement | §3 date injection; unit-test that it is computed per call |
| **Parsing Close's text output** creates a hidden dependency on a format Close controls | §2.1 — no parsers; the model reads the text |
| Instructions grow long enough to dilute the read-only rules | Keep prohibitions early and unambiguous; re-run the write-attempt test after every instruction edit |
