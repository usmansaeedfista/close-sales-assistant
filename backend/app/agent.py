"""Agent configuration for the Close Sales Assistant.

Read-only V1. All CRM capability comes from tools discovered at runtime over
Streamable HTTP; nothing here talks to the Close REST API directly.

The model is Google Gemini, reached through its OpenAI-compatible endpoint so the
Agents SDK can drive it without an extra provider framework.

This module is the single source of agent configuration. app/api.py (the HTTP
API), app/cli.py (the terminal client) and verify_mcp.py all import it rather
than restating any of it, so the three cannot drift apart.
"""

import os
import sys

from dotenv import load_dotenv
from openai import AsyncOpenAI

from agents import OpenAIChatCompletionsModel, set_tracing_disabled

CLOSE_MCP_URL = "https://mcp.close.com/mcp"

# Read-only scope. mcp.write_safe / mcp.write_destructive are out of scope for V1.
CLOSE_MCP_SCOPE = "mcp.read"

# Gemini's OpenAI-compatible surface.
#
# This MUST be OpenAIChatCompletionsModel, not OpenAIResponsesModel. Gemini's
# compatibility layer implements /chat/completions, /embeddings, /images,
# /videos and /models -- it does NOT implement the Responses API. Verified:
# OpenAIResponsesModel issues POST /v1beta/openai/responses and Gemini returns
# 404 (also 404 on the /v1 path). Switching to the Responses API here cannot
# work until Google ships a /responses endpoint.
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

# HTTP request timeout, seconds.
HTTP_TIMEOUT = 10

# MCP session (initialize / read) timeout, seconds. Separate from HTTP_TIMEOUT;
# the SDK default of 5 is tight for a cold remote server.
SESSION_TIMEOUT = 20

AGENT_INSTRUCTIONS = """You are a sales assistant connected to Close CRM.

Use the available Close MCP tools whenever the user asks
about information stored in Close.

For V1 you have READ-ONLY access.

You may:
- search and inspect CRM data
- retrieve lead information
- retrieve contact information
- inspect opportunities
- inspect relevant sales activity
- summarize information returned by Close

You must not:
- create records
- update records
- delete records
- send messages
- modify CRM data
- perform destructive actions

Do not invent CRM information.
Use the Close MCP tools when real Close data is required.
Clearly state when the requested information cannot be found."""


def load_credentials() -> tuple[str, str]:
    """Return (gemini_api_key, close_api_key), or exit if secrets are missing."""
    load_dotenv()

    missing = [
        name
        for name in ("GEMINI_API_KEY", "CLOSE_API_KEY")
        if not os.environ.get(name, "").strip()
    ]
    if missing:
        print(f"Missing required environment variable(s): {', '.join(missing)}")
        print("Set them in a .env file (see .env.example) and try again.")
        sys.exit(1)

    return os.environ["GEMINI_API_KEY"], os.environ["CLOSE_API_KEY"]


def describe_error(exc: BaseException) -> str:
    """Flatten an exception (possibly an ExceptionGroup) into a safe one-line summary.

    Never includes header or credential values.
    """
    parts: list[str] = []
    stack: list[BaseException] = [exc]
    while stack:
        err = stack.pop()
        if isinstance(err, BaseExceptionGroup):
            stack.extend(err.exceptions)
            continue
        text = str(err).strip()
        parts.append(f"{type(err).__name__}: {text}" if text else type(err).__name__)
    return " | ".join(dict.fromkeys(parts))


def looks_like_auth_failure(summary: str) -> bool:
    lowered = summary.lower()
    return any(
        marker in lowered
        for marker in ("401", "invalid_token", "unauthorized", "authentication")
    )


def build_model(gemini_api_key: str) -> OpenAIChatCompletionsModel:
    """Wire the Agents SDK to Gemini via its OpenAI-compatible endpoint."""
    client = AsyncOpenAI(api_key=gemini_api_key, base_url=GEMINI_BASE_URL)

    # Tracing uploads to OpenAI and would require an OpenAI key, which this build
    # deliberately does not have.
    set_tracing_disabled(True)

    model_name = os.environ.get("GEMINI_MODEL", "").strip() or DEFAULT_GEMINI_MODEL
    print(f"Using Gemini model: {model_name}")
    return OpenAIChatCompletionsModel(model=model_name, openai_client=client)
