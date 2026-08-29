"""HTTP API for the Close Sales Assistant.

Exposes POST /api/chat for the frontend. The Close MCP connection, the Gemini
credentials and the agent all stay on this side of the boundary; the browser
never sees any of them.

Agent configuration is imported from app/agent.py so the CLI and the API cannot
drift apart. The ASGI entrypoint is main.py, which re-exports `app` from here.
"""

import asyncio
import logging
import re
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from openai import RateLimitError

from agents import Agent, Runner
from agents.exceptions import MaxTurnsExceeded
from agents.items import ToolCallItem
from agents.mcp import MCPServerStreamableHttp

from app import agent as config

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("close-agent")

# Max characters accepted per message, mirroring the frontend's limit.
MAX_MESSAGE_CHARS = 4000

# Agent turns per question. Each turn costs one model request, and free-tier
# quotas are counted per request, so this is deliberately modest.
MAX_TURNS = 8

# A per-minute quota error clears on its own, so retry once rather than failing.
# Per-day quota errors are never retried -- waiting cannot help.
MAX_RATE_LIMIT_RETRIES = 1
MAX_RETRY_WAIT_SECONDS = 45


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    conversation: list[ChatTurn] = Field(default_factory=list)


class ChatResponse(BaseModel):
    message: str
    # "ok" for a real answer; anything else marks a failure so the UI can show
    # an error state with a retry affordance instead of a fake assistant reply.
    kind: Literal["ok", "rate_limit", "quota_exhausted", "invalid", "error"] = "ok"


def classify_rate_limit(text: str) -> tuple[str, float | None]:
    """Split a provider 429 into per-minute vs per-day, with any retry delay.

    Returns (kind, retry_after_seconds). Per-day exhaustion cannot be waited out
    within a session, so it is reported differently from a short throttle.
    """
    per_day = "PerDay" in text
    delay_match = re.search(r"retryDelay': '(\d+)s", text)
    retry_after = float(delay_match.group(1)) if delay_match else None
    return ("quota_exhausted" if per_day else "rate_limit"), retry_after


# Populated during startup; both stay alive for the process lifetime so the MCP
# handshake and tool discovery happen once rather than per request.
state: dict = {"agent": None, "mcp": None, "ready": False}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the Close MCP connection once at startup and close it on shutdown."""
    gemini_api_key, close_api_key = config.load_credentials()
    model = config.build_model(gemini_api_key)

    close_server = MCPServerStreamableHttp(
        name="Close CRM",
        params={
            "url": config.CLOSE_MCP_URL,
            "headers": {
                "Close-API-Key": close_api_key,
                "Close-Scope": config.CLOSE_MCP_SCOPE,
            },
            "timeout": config.HTTP_TIMEOUT,
        },
        cache_tools_list=True,
        client_session_timeout_seconds=config.SESSION_TIMEOUT,
    )

    logger.info("Starting Close MCP connection...")
    async with close_server:
        tools = await close_server.list_tools()
        logger.info("Connected to Close MCP. Tools discovered: %d", len(tools))

        state["mcp"] = close_server
        state["agent"] = Agent(
            name="Close Sales Assistant",
            instructions=config.AGENT_INSTRUCTIONS,
            model=model,
            mcp_servers=[close_server],
        )
        state["ready"] = True
        logger.info("Agent ready.")

        yield

    state["ready"] = False
    logger.info("Close MCP connection closed.")


# No CORS middleware: the browser reaches this API only through the Next.js
# server-side proxy, so no page ever needs cross-origin access to it directly.
app = FastAPI(title="Close Sales Assistant API", lifespan=lifespan)


@app.exception_handler(RequestValidationError)
async def handle_validation_error(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Answer schema-invalid bodies in this API's own response shape.

    FastAPI's default handler returns 422 with pydantic's error list, which
    names internal field paths and echoes the submitted body. Every other
    response here is a ChatResponse, so this one is too.
    """
    logger.warning("Rejected malformed request body for %s", request.url.path)
    return JSONResponse(
        status_code=400,
        content=ChatResponse(kind="invalid", message="Invalid request.").model_dump(),
    )


@app.get("/api/health")
async def health() -> dict:
    """Lets the UI show a connection indicator without revealing internals."""
    return {"status": "ok" if state["ready"] else "starting"}


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """Answer one question, given the prior conversation for context.

    Always returns 200 with a user-safe message. Technical detail is logged
    server-side only, never returned to the browser.
    """
    message = request.message.strip()
    if not message:
        return ChatResponse(kind="invalid", message="Please enter a message.")

    if len(message) > MAX_MESSAGE_CHARS:
        return ChatResponse(
            kind="invalid",
            message="Your message is too long. Please keep it under 4,000 characters.",
        )

    if not state["ready"] or state["agent"] is None:
        logger.error("Chat requested before the agent finished starting up.")
        return ChatResponse(
            kind="error",
            message="Unable to reach the assistant. Please try again.",
        )

    # Replay the conversation so follow-up questions resolve, then append the new
    # message. The Agents SDK accepts this list directly as run input.
    agent_input = [
        {"role": turn.role, "content": turn.content} for turn in request.conversation
    ]
    agent_input.append({"role": "user", "content": message})

    for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
        try:
            result = await Runner.run(
                state["agent"], agent_input, max_turns=MAX_TURNS
            )

            # Record which Close MCP tools answered this question. This is the
            # audit trail proving answers came from live CRM data rather than
            # from the model's own knowledge.
            tool_calls = [
                getattr(item.raw_item, "name", "?")
                for item in result.new_items
                if isinstance(item, ToolCallItem)
            ]
            if tool_calls:
                logger.info("Close MCP tools used: %s", ", ".join(tool_calls))
            else:
                logger.info("No CRM tools were needed for this question")

            return ChatResponse(message=str(result.final_output))

        except RateLimitError as exc:
            kind, retry_after = classify_rate_limit(str(exc))

            if kind == "quota_exhausted":
                logger.error("Model daily quota exhausted")
                return ChatResponse(
                    kind=kind,
                    message=(
                        "The daily usage limit for the AI model has been reached. "
                        "Please try again later, or switch to a different model."
                    ),
                )

            can_retry = (
                attempt < MAX_RATE_LIMIT_RETRIES
                and retry_after is not None
                and retry_after <= MAX_RETRY_WAIT_SECONDS
            )
            if can_retry:
                logger.warning(
                    "Rate limited; retrying once in %.0fs", retry_after
                )
                await asyncio.sleep(retry_after + 1)
                continue

            logger.error("Rate limited and out of retries")
            wait_hint = (
                f" Please try again in about {int(retry_after)} seconds."
                if retry_after
                else " Please try again in a moment."
            )
            return ChatResponse(
                kind=kind,
                message="The assistant is receiving too many requests." + wait_hint,
            )

        except MaxTurnsExceeded:
            logger.error("Agent exceeded %d turns", MAX_TURNS)
            return ChatResponse(
                kind="error",
                message=(
                    "That question needed too many steps to answer. "
                    "Please try asking something more specific."
                ),
            )

        except Exception:
            # Full detail (including provider errors) goes to the server log only.
            logger.exception("Agent run failed")
            return ChatResponse(
                kind="error",
                message="The assistant couldn't process that request. Please try again.",
            )

    return ChatResponse(
        kind="error",
        message="The assistant couldn't process that request. Please try again.",
    )
