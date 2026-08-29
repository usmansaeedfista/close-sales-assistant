"""Offline tests for the deterministic parts of the chat API.

Everything here runs with no credentials, no network and no MCP server:
importing `app.api` does not open a connection (the Close handshake happens in
the FastAPI lifespan, not at import time), so the request-validation, rate-limit
classification and error-safety logic can all be exercised directly.

Run from backend/:  uv run pytest
"""

import asyncio
import json

import pytest
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app import api


def run(coro):
    """Drive one coroutine to completion without needing pytest-asyncio."""
    return asyncio.run(coro)


def chat(message, conversation=None):
    """Call the endpoint function with a validated request model."""
    request = api.ChatRequest(message=message, conversation=conversation or [])
    return run(api.chat(request))


# --------------------------------------------------------------- fixtures


@pytest.fixture
def ready_agent(monkeypatch):
    """Present the endpoint with a started-up agent it can run."""
    monkeypatch.setitem(api.state, "ready", True)
    monkeypatch.setitem(api.state, "agent", object())


class _Result:
    """Minimal stand-in for the Agents SDK run result."""

    def __init__(self, output):
        self.final_output = output
        self.new_items = []


# --------------------------------------------------- message validation


def test_whitespace_only_message_is_rejected(ready_agent):
    reply = chat("       ")
    assert reply.kind == "invalid"
    assert reply.message == "Please enter a message."


def test_message_over_the_limit_is_rejected(ready_agent):
    reply = chat("A" * (api.MAX_MESSAGE_CHARS + 1))
    assert reply.kind == "invalid"
    assert "too long" in reply.message


def test_message_exactly_at_the_limit_is_accepted(ready_agent, monkeypatch):
    """The boundary belongs to the caller: 4,000 is allowed, 4,001 is not."""

    class Runner:
        @staticmethod
        async def run(agent, agent_input, max_turns):
            return _Result("fine")

    monkeypatch.setattr(api, "Runner", Runner)

    reply = chat("A" * api.MAX_MESSAGE_CHARS)
    assert reply.kind == "ok"


def test_valid_message_reaches_the_agent(ready_agent, monkeypatch):
    seen = {}

    class Runner:
        @staticmethod
        async def run(agent, agent_input, max_turns):
            seen["input"] = agent_input
            return _Result("Here are your recent leads.")

    monkeypatch.setattr(api, "Runner", Runner)

    reply = chat(
        "Which of those first?",
        conversation=[
            {"role": "user", "content": "What opportunities are open?"},
            {"role": "assistant", "content": "Three are open."},
        ],
    )

    assert reply.kind == "ok"
    assert reply.message == "Here are your recent leads."
    # Prior turns are replayed ahead of the new question, in order.
    assert [turn["role"] for turn in seen["input"]] == ["user", "assistant", "user"]
    assert seen["input"][-1]["content"] == "Which of those first?"


def test_empty_message_fails_schema_validation():
    """`message` has min_length=1, so an empty string never reaches the handler.

    This is what routes an empty body to the RequestValidationError handler
    tested below rather than to the endpoint's own guard.
    """
    with pytest.raises(ValidationError):
        api.ChatRequest(message="", conversation=[])


def test_missing_message_field_fails_schema_validation():
    with pytest.raises(ValidationError):
        api.ChatRequest(conversation=[])


# ------------------------------------------------ schema-error contract


def _validation_response(errors):
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/chat",
        "root_path": "",
        "scheme": "http",
        "query_string": b"",
        "headers": [],
        "server": ("testserver", 80),
    }
    from fastapi import Request

    exc = RequestValidationError(errors)
    response = run(api.handle_validation_error(Request(scope), exc))
    return response, json.loads(response.body)


def test_schema_invalid_body_returns_the_application_shape():
    """F-2: a malformed body must not surface FastAPI's default 422 payload."""
    response, body = _validation_response(
        [{"type": "missing", "loc": ("body", "message"), "msg": "Field required", "input": {}}]
    )

    assert response.status_code == 400
    assert body == {"message": "Invalid request.", "kind": "invalid"}


def test_schema_error_response_leaks_no_framework_detail():
    """The submitted body and pydantic's internals must not be echoed back."""
    response, body = _validation_response(
        [
            {
                "type": "missing",
                "loc": ("body", "message"),
                "msg": "Field required",
                "input": {"CLOSE_API_KEY": "api_secret_value_that_must_not_echo"},
            }
        ]
    )

    serialized = json.dumps(body)
    assert "api_secret_value_that_must_not_echo" not in serialized
    assert "detail" not in body
    assert "loc" not in serialized
    assert "pydantic" not in serialized.lower()
    # Still the documented response shape, so the UI can branch on `kind`.
    assert set(body) == {"message", "kind"}


# ------------------------------------------------ rate-limit classification


@pytest.mark.parametrize(
    "text, expected_kind, expected_delay",
    [
        # Per-minute throttle carrying the provider's own retry hint.
        ("429 quotaId: GenerateRequestsPerMinute ... 'retryDelay': '27s'", "rate_limit", 27.0),
        # Per-day exhaustion: waiting cannot help, so it is classified apart.
        ("429 quotaId: GenerateRequestsPerDayPerProject ... 'retryDelay': '31s'", "quota_exhausted", 31.0),
        # Per-day with no hint at all.
        ("RESOURCE_EXHAUSTED PerDay limit reached", "quota_exhausted", None),
        # Per-minute with no hint: retry is skipped because the delay is unknown.
        ("429 Too Many Requests", "rate_limit", None),
    ],
)
def test_classify_rate_limit(text, expected_kind, expected_delay):
    assert api.classify_rate_limit(text) == (expected_kind, expected_delay)


def test_per_minute_delay_is_numeric_and_usable():
    """The retry path compares the delay against a cap, so it must be a number."""
    _, delay = api.classify_rate_limit("'retryDelay': '12s'")
    assert isinstance(delay, float)
    assert delay <= api.MAX_RETRY_WAIT_SECONDS


# ------------------------------------------------------- error safety


def test_agent_failure_returns_a_safe_message(ready_agent, monkeypatch):
    """An exception's text must never reach the caller."""
    secret = "Close-API-Key api_live_do_not_leak_this"

    class Runner:
        @staticmethod
        async def run(agent, agent_input, max_turns):
            raise RuntimeError(f"upstream exploded: {secret}")

    monkeypatch.setattr(api, "Runner", Runner)

    reply = chat("Show me my recent leads.")
    assert reply.kind == "error"
    assert secret not in reply.message
    assert "RuntimeError" not in reply.message
    assert reply.message == "The assistant couldn't process that request. Please try again."


def test_max_turns_exceeded_is_reported_distinctly(ready_agent, monkeypatch):
    from agents.exceptions import MaxTurnsExceeded

    class Runner:
        @staticmethod
        async def run(agent, agent_input, max_turns):
            raise MaxTurnsExceeded("too many")

    monkeypatch.setattr(api, "Runner", Runner)

    reply = chat("Summarize everything about every lead.")
    assert reply.kind == "error"
    assert "too many steps" in reply.message
    assert "MaxTurnsExceeded" not in reply.message


def test_request_before_startup_is_handled(monkeypatch):
    """A question asked before the MCP handshake finishes must not 500."""
    monkeypatch.setitem(api.state, "ready", False)
    monkeypatch.setitem(api.state, "agent", None)

    reply = chat("Show me my recent leads.")
    assert reply.kind == "error"
    assert reply.message == "Unable to reach the assistant. Please try again."


# ------------------------------------------------------------- config


def test_no_cors_middleware_is_installed():
    """F-4: the browser reaches this API only through the Next.js proxy."""
    installed = [m.cls.__name__ for m in api.app.user_middleware]
    assert "CORSMiddleware" not in installed


def test_read_only_scope_is_configured():
    """A write scope must never be committed by accident."""
    assert api.config.CLOSE_MCP_SCOPE == "mcp.read"
    assert api.config.CLOSE_MCP_URL == "https://mcp.close.com/mcp"


def test_response_kinds_cover_every_failure_branch():
    """`kind` is what the UI branches on, so its values are part of the contract."""
    kinds = set(api.ChatResponse.model_fields["kind"].annotation.__args__)
    assert kinds == {"ok", "rate_limit", "quota_exhausted", "invalid", "error"}
