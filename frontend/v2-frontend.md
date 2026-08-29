# Close Sales Assistant V2 — Frontend Implementation Spec

Derived from [../v2.md](../v2.md) (sections 13–16, 28). That document states the
product intent; this one states what to build in `frontend/`, against the code as
it actually exists today.

Companion document: [../v2-backend.md](../v2-backend.md).

---

## 0. The headline: V2 barely changes the frontend

**The API contract does not change.** `POST /api/chat` keeps the same request and
response shape, and `kind` gains no new values (v2.md §17). V2's intelligence
lives entirely in the backend's agent instructions.

So this spec is small on purpose. Two findings from inspecting the current code
shrink it further:

| Assumed work | Reality |
|---|---|
| Style V2's `##` / `###` headings so recommendations render well | **Already done.** `.prose-chat h1/h2/h3` are styled in `app/globals.css` with sensible in-bubble sizes (1.15/1.05/1rem). V2's format renders correctly today, unchanged |
| Wire suggestion clicks to submit | **Already done.** `EmptyState` calls `submitQuestion`, which sends immediately |

What actually remains: **new prompt text, an optional chip row, and a careful
regression pass.** Resist doing more. v2.md §13 is explicit — *do not turn V2
into a CRM dashboard*.

---

## 1. Scope

**In scope:** `EmptyState.tsx` prompt list; an optional quick-action chip row; an
optional summary card; response-time UX; regression testing.

**Out of scope — do not touch:** the `/api/chat` proxy, `lib/api.ts`, the
`ChatError` / `kind` handling, `BACKEND_URL` (server-side only), the composer's
validation or 4,000-character limit, Stop/retry, or the message model.

Every V1 behaviour must survive (v2.md §28). Nothing in V2 justifies regressing
the composer, the error UI, or the retry affordance.

---

## 2. Empty-state prompts (v2.md §13)

`components/chat/EmptyState.tsx` holds `SUGGESTED_PROMPTS`. Today:

```ts
"Show me my recent leads"
"What opportunities are currently open?"
"Summarize my sales pipeline"
"Which leads need follow-up?"
```

V2 requires these four to be reachable:

```text
Give me my sales briefing for today
Which leads need follow-up today?
Which opportunities are going stale?
What should I prioritize today?
```

**Constraint that shapes the design:** the grid is `sm:grid-cols-2` and the empty
state is meant to be scannable. Eight prompts is a wall of text and buries the
V2 capability the release is about.

**Decision:** the empty state shows the **four V2 prompts**. v2.md §13 says the V1
prompts *may* remain — they do, via the chip row (§3) if it is built, and V1
questions keep working when typed regardless. Prefer a legible empty state over
exhaustively listing every capability.

If the chip row is skipped, use four prompts that mix both generations rather
than growing the grid.

⚠ **Wording must match reality.** "Which opportunities are going stale?" is a
real V2 question, but against the current seeded dataset there is no stale
opportunity (see backend spec §8 — all activity is dated 2026-08-28). Expect the
honest answer to be "nothing looks stale", and treat that as correct. Do not
tune the prompt to coax a more impressive-looking reply.

---

## 3. Quick-action chips (v2.md §14) — optional

A small row of chips near the composer:

```text
Today's priorities   Follow-ups   Stale opportunities   Sales briefing
```

**Implementation notes:**

- Reuse `submitQuestion` from `ChatPage.tsx`. It already trims, guards on
  `isLoading`, appends the user message and replays history correctly. Do **not**
  add a second submit path — that was the bug fixed when suggestion clicks were
  wired up, and a parallel path would reintroduce it.
- Chips carry a **short label** and submit a **fuller question**. Keep the two in
  one place so they cannot drift:
  ```ts
  const QUICK_ACTIONS = [
    { label: "Today's priorities",   query: "What should I prioritize today?" },
    { label: "Follow-ups",           query: "Which leads need follow-up today?" },
    { label: "Stale opportunities",  query: "Which opportunities are going stale?" },
    { label: "Sales briefing",       query: "Give me my sales briefing for today." },
  ];
  ```
- **Placement:** above the composer, inside its `max-w-3xl` container, so it
  aligns with the conversation column.
- **Visibility:** the empty state already offers these. Showing both at once is
  redundant — render chips only once a conversation exists, or accept the
  duplication only if it demonstrably reads better.
- **Disabled while `isLoading`**, matching the Send button.
- Horizontally scrollable on narrow screens (`overflow-x: auto` on the row) so
  the page body never scrolls sideways.
- Accessibility: real `<button type="button">` elements, visible
  `focus-visible` ring consistent with the existing controls.

**Cut this if it fights the layout.** It is explicitly optional in v2.md.

---

## 4. Response rendering (v2.md §15)

**No work required.** `MessageBubble.tsx` renders markdown via `react-markdown`
with `remark-gfm`, and `.prose-chat` already styles headings, lists, tables, code
and links. V2's format —

```markdown
## Today's Sales Priorities
### 1. Acme Corp — HIGH
Why:
- Qualified opportunity
Recommended action:
Follow up today.
```

— renders correctly as-is.

**Optional polish, only if it is genuinely cheap:** visually distinguish the
HIGH / MEDIUM / LOW token. Rules if attempted:

- Style it, never compute it. The word comes from the backend.
- Do not colour by severity alone — pair colour with the text, which already
  carries the meaning.
- Must degrade cleanly when the model words a heading differently. A regex over
  assistant prose is inherently fragile; if it needs more than a few lines, skip
  it. A missing badge is invisible, a wrong one is a bug.

Do not build a JSON visualization. v2.md §15: *"Markdown is sufficient for V2."*

---

## 5. Summary card (v2.md §16) — optional, defer by default

A card showing `HIGH 3 / MEDIUM 4 / LOW 2` above the detailed answer.

v2.md is emphatic that these counts must be **derived from the actual response**,
never stored independently — the backend is the source of truth. In practice
that means counting occurrences of the priority words in the assistant's
markdown.

**Recommendation: do not build this in the first V2 pass.** The counts are only
as reliable as a regex over free-form model prose. A card that says "HIGH 3" when
the answer lists two is worse than no card, and it is exactly the kind of
detail a reviewer will check. v2.md itself calls it optional and says to skip it
if it requires excessive complexity.

If built anyway: derive at render time from the message content, hold no separate
state, and render nothing at all when the parse finds no priorities — never
render zeros, which imply an answer the backend did not give.

---

## 6. Response times

V2 answers take longer than V1 — a briefing makes several MCP calls where V1 made
one. V1 answers measured 1.5–8.7s.

- `REQUEST_TIMEOUT_MS = 120_000` in `app/api/chat/route.ts`: **leave it alone
  until measured.** There is headroom. Raise it only if a real briefing
  approaches the limit.
- The existing `TypingIndicator` + "Thinking…" covers the wait, and **Stop**
  already works. That is sufficient — do not add progress bars or fake
  step-by-step indicators. The frontend cannot see the agent's tool calls, and
  inventing a progress narrative would be a fabricated UI.

---

## 7. Regression checklist (v2.md §28)

Every item must be re-verified after the changes. Nothing here may regress.

- [ ] V1 typed questions still work ("Show me my recent leads")
- [ ] V2 questions work (all four prompts)
- [ ] Empty-state prompts submit on click
- [ ] Quick-action chips submit on click (if built)
- [ ] Loading state: "Thinking…" appears, Send swaps to Stop
- [ ] Stop cancels without showing an error
- [ ] Recommendation markdown renders correctly — headings, nested lists, bold
- [ ] Follow-up questions resolve ("Which one should I prioritize first?")
- [ ] Error UI still renders with **Try again**, and retry replays correctly
- [ ] Empty and whitespace-only input still blocked by `canSend`
- [ ] 4,000-character limit still enforced, counter still appears at 3,500
- [ ] Responsive at narrow widths; no horizontal page scroll
- [ ] Keyboard: Enter sends, Shift+Enter newlines, focus rings visible

**Build gates:**

```powershell
npm run lint
npx tsc --noEmit
npm run build
```

**Security regression (v2.md §23)** — re-run after `npm run build`:

- [ ] No `GEMINI_API_KEY`, `CLOSE_API_KEY`, `Close-API-Key`, `Close-Scope`,
      `mcp.close.com`, `generativelanguage.googleapis.com` or `BACKEND_URL`
      in `.next/static/`
- [ ] Client fetch targets remain exactly `/api/chat` and `/api/health`
- [ ] Served HTML references no external host

---

## 8. Definition of done (frontend)

- [ ] V2 prompts reachable from the empty state
- [ ] Quick-action chips built and wired through `submitQuestion`, or consciously skipped
- [ ] Recommendation responses render legibly (verify with a real briefing, not lorem)
- [ ] Every V1 behaviour in §7 re-verified
- [ ] Lint, type-check and build pass
- [ ] Security scan clean
- [ ] No dashboard, no JSON visualization, no second submit path, no new client state
- [ ] `frontend/README.md` updated if the prompt set changed

---

## 9. Non-goals

Stated plainly, because each is a plausible-sounding way to over-build V2:

- A CRM dashboard, pipeline board, or lead table (v2.md §13, §16)
- Client-side prioritization, scoring, sorting or filtering of CRM records —
  the backend is the only source of judgement
- A structured JSON response format and a custom renderer for it (§15)
- Persisting conversations, priorities or counts in the browser
- Any direct call from the browser to Close or Gemini — the proxy boundary is a
  security guarantee, not a convenience
