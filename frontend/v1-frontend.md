# Close Sales Assistant — Frontend UI Specification V1

## 1. Objective

Build a simple web UI for the Close Sales Assistant.

The user should be able to:

1. Open the application.
2. See a chat interface.
3. Enter a question about their Close CRM.
4. Send the question to the backend agent.
5. See the agent's response.
6. Continue the conversation with follow-up questions.

The frontend is only the **user interface**.

It must NOT directly connect to:

* Close MCP
* Close CRM
* Gemini API
* Close API

Architecture:

```text
Browser
   ↓
Frontend UI
   ↓
Backend API
   ↓
OpenAI Agents SDK
   ↓
Gemini
   ↓
Close MCP
   ↓
Close CRM
```

---

# 2. Recommended Frontend Stack

Use:

* Next.js
* TypeScript
* Tailwind CSS
* React

Use the existing project's standard Next.js App Router architecture if this is being added to an existing application.

Do not introduce another frontend framework.

---

# 3. Main Screen

Create a single-page chat experience.

The screen should contain:

```text
┌────────────────────────────────────────────────────┐
│ Close Sales Assistant                              │
│ AI assistant connected to your Close CRM           │
├────────────────────────────────────────────────────┤
│                                                    │
│                Conversation area                   │
│                                                    │
│  User                                              │
│  Show me my recent leads.                          │
│                                                    │
│  Assistant                                         │
│  Here are your recent leads...                     │
│                                                    │
│                                                    │
├────────────────────────────────────────────────────┤
│ Ask about your Close CRM...              [Send]    │
└────────────────────────────────────────────────────┘
```

Keep the interface clean and professional.

Do not build a CRM dashboard in V1.

---

# 4. Header

Header text:

```text
Close Sales Assistant
```

Subtitle:

```text
AI assistant connected to Close CRM
```

Optional small status indicator:

```text
● Connected
```

Do not expose technical information such as:

```text
Gemini
MCP
Streamable HTTP
API keys
```

to normal users.

---

# 5. Empty State

When there is no conversation, show:

```text
Close Sales Assistant

Ask questions about your sales data.

Try:

"Show me my recent leads"
"What opportunities are currently open?"
"Summarize my sales pipeline"
"Which leads need follow-up?"
```

These should be clickable example prompts.

When clicked, place the prompt into the input or submit it directly.

Prefer placing it into the input first.

---

# 6. Chat Messages

Use two visually distinct message types:

### User

Display:

```text
You
Show me my recent leads.
```

### Assistant

Display:

```text
Close Sales Assistant
Here are your recent leads...
```

Assistant responses must support:

* paragraphs
* bullet lists
* numbered lists
* basic markdown
* links if returned by the backend

Use a Markdown renderer rather than displaying raw Markdown syntax.

---

# 7. User Input

At the bottom of the screen create a chat composer.

Placeholder:

```text
Ask about your Close CRM...
```

Requirements:

* multi-line textarea
* Send button
* Enter = send
* Shift + Enter = new line
* disable Send when input is empty
* disable Send while the request is being submitted

Maximum input length:

```text
4000 characters
```

Display a useful validation message if the limit is exceeded.

---

# 8. Loading State

When the user submits a question, immediately show the user message.

Then display an assistant loading indicator:

```text
Close Sales Assistant
Thinking...
```

Use a simple animated three-dot indicator.

Do not expose internal agent reasoning.

Never show chain-of-thought.

---

# 9. Error State

If the backend fails, show a user-friendly message:

```text
Something went wrong while processing your request.

Please try again.
```

Do not expose:

* API keys
* stack traces
* internal exceptions
* MCP authentication details
* Gemini API credentials
* backend infrastructure details

The backend should log technical errors separately.

Provide a:

```text
Try again
```

button where appropriate.

---

# 10. Conversation Behavior

Maintain conversation messages in frontend state:

```typescript
type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
};
```

Example:

```text
[
  {
    id: "1",
    role: "user",
    content: "Show me my recent leads."
  },
  {
    id: "2",
    role: "assistant",
    content: "Here are your recent leads..."
  }
]
```

The frontend should send the conversation context required by the backend.

The backend remains responsible for the actual agent execution.

---

# 11. Backend API

Expose one simple backend endpoint.

Recommended:

```text
POST /api/chat
```

Request:

```json
{
  "message": "Show me my recent leads.",
  "conversation": [
    {
      "role": "user",
      "content": "Hello"
    },
    {
      "role": "assistant",
      "content": "How can I help?"
    }
  ]
}
```

Response:

```json
{
  "message": "Here are your recent leads..."
}
```

Do not expose the Close MCP endpoint to the browser.

Do not expose the Gemini API endpoint to the browser.

---

# 12. Backend Boundary

The frontend must only communicate with the application backend:

```text
POST /api/chat
```

The backend handles:

```text
User message
    ↓
Agent
    ↓
Gemini
    ↓
Close MCP
    ↓
Close CRM
    ↓
Agent response
    ↓
Frontend
```

The browser must never contain:

```text
GEMINI_API_KEY
CLOSE_API_KEY
Close-API-Key
```

---

# 13. Authentication

For V1, do not build a complex authentication system unless the existing application already has one.

If this is an existing authenticated application, reuse its existing authentication.

The backend must determine which Close account/user the request belongs to.

Do not allow users to submit their own Close API key from the frontend.

---

# 14. Responsive Design

The interface must work on:

* desktop
* tablet
* mobile

Desktop:

```text
Maximum content width: ~900–1100px
```

Mobile:

```text
Full-width conversation
Bottom composer
```

The input must remain accessible while scrolling.

---

# 15. Accessibility

Include:

* proper button labels
* keyboard navigation
* visible focus states
* semantic HTML
* accessible textarea
* appropriate ARIA labels where necessary

The Send button should have an accessible label.

---

# 16. Auto Scrolling

When a new message arrives:

* scroll the conversation to the newest message
* do not aggressively force-scroll if the user is reading older messages

For V1, simple automatic scrolling is acceptable.

---

# 17. Empty / Loading / Error / Success States

Implement these explicit states:

```text
EMPTY
↓
USER SUBMITTED
↓
LOADING
↓
SUCCESS
```

and:

```text
LOADING
↓
ERROR
```

The UI must never appear frozen while the backend request is running.

---

# 18. Suggested Components

Keep component structure simple:

```text
components/
├── chat/
│   ├── ChatPage.tsx
│   ├── ChatHeader.tsx
│   ├── MessageList.tsx
│   ├── MessageBubble.tsx
│   ├── ChatComposer.tsx
│   ├── EmptyState.tsx
│   └── TypingIndicator.tsx
```

Do not create excessive abstraction.

---

# 19. API Client

Create one small frontend API function:

```typescript
async function sendMessage(
  message: string,
  conversation: Message[]
): Promise<string>
```

It should call:

```text
POST /api/chat
```

Handle:

* HTTP errors
* malformed responses
* network errors
* request cancellation

---

# 20. Request Cancellation

Support cancellation for an active request if practical.

For example, the loading state can show:

```text
Stop
```

instead of Send.

This is optional for V1 but preferred if implementation remains simple.

---

# 21. Security

Never put these in client-side code:

```text
GEMINI_API_KEY
CLOSE_API_KEY
```

Never use:

```typescript
NEXT_PUBLIC_GEMINI_API_KEY
NEXT_PUBLIC_CLOSE_API_KEY
```

The APIs are server-side secrets.

---

# 22. No Direct MCP Client in Frontend

This is a strict requirement.

Do NOT do:

```text
Browser
 ↓
Close MCP
```

The correct design is:

```text
Browser
 ↓
Your backend
 ↓
OpenAI Agents SDK
 ↓
Close MCP
```

The MCP connection is an internal backend concern.

---

# 23. UI Style

The UI should feel like a modern AI assistant rather than a traditional CRM.

Use:

* clean spacing
* rounded message containers
* readable typography
* minimal visual noise
* professional dashboard-like shell
* clear distinction between user and assistant messages

Do not add unnecessary:

* charts
* CRM tables
* sidebar navigation
* lead dashboards
* analytics
* settings pages
* complex animations

Those belong in later versions.

---

# 24. Suggested Initial Prompts

Use these four:

```text
Show me my recent leads
```

```text
What opportunities are currently open?
```

```text
Summarize my sales pipeline
```

```text
Which leads need follow-up?
```

Only display the prompts in the empty state.

---

# 25. Frontend Error Messages

Use simple messages:

Connection/API failure:

```text
Unable to reach the assistant. Please try again.
```

Validation:

```text
Please enter a message.
```

Too long:

```text
Your message is too long. Please keep it under 4,000 characters.
```

Server error:

```text
The assistant couldn't process that request. Please try again.
```

Do not display raw backend errors.

---

# 26. Definition of Done

The frontend is complete when:

```text
[ ] Next.js UI created
[ ] TypeScript used
[ ] Tailwind CSS used
[ ] Single chat page works
[ ] Header implemented
[ ] Empty state implemented
[ ] Example prompts implemented
[ ] User messages displayed
[ ] Assistant messages displayed
[ ] Markdown responses rendered
[ ] Loading indicator implemented
[ ] Error state implemented
[ ] Chat input implemented
[ ] Enter sends message
[ ] Shift+Enter creates newline
[ ] Send disabled for empty input
[ ] 4,000 character limit implemented
[ ] Conversation state maintained
[ ] POST /api/chat integrated
[ ] API keys never exposed to browser
[ ] Close MCP never accessed from browser
[ ] Responsive layout works
[ ] Keyboard accessibility works
[ ] Auto-scroll works
[ ] End-to-end query tested
```

# 27. Do Not Overbuild V1

The final UI should answer one question:

> Can a user comfortably ask the Close Sales Assistant a question and receive an answer from the real Close CRM through the backend agent?

If yes, V1 is successful.

Do not turn this into a complete sales CRM UI yet.
