"""Prove that Close MCP is genuinely integrated, not simulated by the model.

Run:  python verify_mcp.py

Each test is designed so that a broken or bypassed MCP integration FAILS it.
Passing every test means answers provably come from live Close CRM data.

Gemini quota note: tests 1, 2 and 5 call Close directly and cost no model
requests. Only tests 3 and 4 run the agent.
"""

import asyncio
import json
import sys

from agents import Agent, Runner
from agents.items import ToolCallItem, ToolCallOutputItem
from agents.mcp import MCPServerStreamableHttp

from app import agent as config

PASS = "PASS"
FAIL = "FAIL"
results: list[tuple[str, str, str]] = []


def flatten(exc: BaseException) -> str:
    """Collapse an ExceptionGroup into one searchable line."""
    parts: list[str] = []
    stack: list[BaseException] = [exc]
    while stack:
        err = stack.pop()
        if isinstance(err, BaseExceptionGroup):
            stack.extend(err.exceptions)
            continue
        parts.append(f"{type(err).__name__}: {err}")
    return " | ".join(dict.fromkeys(parts))


def record(name: str, ok: bool, detail: str) -> None:
    results.append((PASS if ok else FAIL, name, detail))
    print(f"  [{PASS if ok else FAIL}] {detail}\n")


def build_server(close_api_key: str, scope: str | None = None) -> MCPServerStreamableHttp:
    return MCPServerStreamableHttp(
        name="Close CRM",
        params={
            "url": config.CLOSE_MCP_URL,
            "headers": {
                "Close-API-Key": close_api_key,
                "Close-Scope": scope or config.CLOSE_MCP_SCOPE,
            },
            "timeout": config.HTTP_TIMEOUT,
        },
        cache_tools_list=True,
        client_session_timeout_seconds=config.SESSION_TIMEOUT,
    )


async def main() -> int:
    gemini_api_key, close_api_key = config.load_credentials()
    model = config.build_model(gemini_api_key)

    async with build_server(close_api_key) as close_server:
        # ------------------------------------------------------------------
        print("\nTEST 1 - Tools are discovered from the remote MCP server")
        print("  A hard-coded integration would expose no tools at all.")
        tools = await close_server.list_tools()
        names = [t.name for t in tools]
        record(
            "tool discovery",
            len(tools) > 0,
            f"{len(tools)} tools discovered from {config.CLOSE_MCP_URL}, "
            f"e.g. {', '.join(names[:4])}",
        )

        # ------------------------------------------------------------------
        print("TEST 2 - The read-only scope really is read-only")
        print("  Under mcp.read, Close should expose no write tools at all.")
        write_tools = [
            n
            for n in names
            if any(k in n.lower() for k in ("create", "update", "delete", "send", "merge"))
        ]
        # propose_* only drafts a suggestion; it does not modify CRM data.
        actual_writes = [n for n in write_tools if not n.startswith("propose_")]
        record(
            "read-only scope",
            not actual_writes,
            f"no write-capable tools exposed under '{config.CLOSE_MCP_SCOPE}'"
            if not actual_writes
            else f"UNEXPECTED write tools exposed: {actual_writes}",
        )

        # ------------------------------------------------------------------
        print("TEST 3 - The agent actually calls MCP tools (audit trail)")
        print("  Inspects the run's tool calls, not just the wording of the answer.")
        agent = Agent(
            name="Close Sales Assistant",
            instructions=config.AGENT_INSTRUCTIONS,
            model=model,
            mcp_servers=[close_server],
        )
        question = "What is my Close organization name and how many users are in it?"
        result = await Runner.run(agent, question, max_turns=6)

        called = [
            getattr(i.raw_item, "name", "?")
            for i in result.new_items
            if isinstance(i, ToolCallItem)
        ]
        origins = {
            str(getattr(i, "tool_origin", "?"))
            for i in result.new_items
            if isinstance(i, ToolCallItem)
        }
        answer = str(result.final_output).strip()
        print(f"  question : {question}")
        print(f"  answer   : {answer[:160]}")
        record(
            "agent uses MCP tools",
            bool(called),
            f"tools invoked: {called or 'NONE - answer did not touch Close!'} "
            f"(origin: {', '.join(origins) or 'n/a'})",
        )

        # ------------------------------------------------------------------
        print("TEST 4 - The answer matches what Close itself returns")
        print("  Compares the agent's wording against the raw tool output.")
        raw_outputs = [
            str(i.output)
            for i in result.new_items
            if isinstance(i, ToolCallOutputItem)
        ]
        blob = " ".join(raw_outputs)
        # Pull the organization name straight from Close, independent of the agent.
        direct = await close_server.call_tool("org_info", {})
        direct_text = " ".join(
            getattr(c, "text", "") for c in getattr(direct, "content", [])
        )
        # org_info nests the organization under "current_organization".
        org_name = ""
        try:
            payload = json.loads(direct_text)
            org_name = (payload.get("current_organization") or {}).get("name", "")
        except Exception as exc:
            print(f"  (could not parse org_info: {type(exc).__name__})")

        grounded = bool(org_name) and org_name.lower() in answer.lower()
        print(f"  Close says org name = {org_name!r}")
        record(
            "answer grounded in Close data",
            grounded,
            f"agent's answer contains the value Close returned ({org_name!r})"
            if grounded
            else f"agent's answer does NOT contain Close's value ({org_name!r})",
        )
        record(
            "tool output was non-empty",
            bool(blob.strip()),
            f"{len(raw_outputs)} tool result(s) returned, {len(blob)} chars of CRM data",
        )

    # ----------------------------------------------------------------------
    print("TEST 5 - Negative control: the same question WITHOUT MCP")
    print("  If the model could answer this alone, the test above proves nothing.")
    bare_agent = Agent(
        name="No-CRM Control",
        instructions="Answer the question directly.",
        model=model,
    )
    control = await Runner.run(
        bare_agent,
        "What is my Close CRM organization name? Answer with just the name.",
        max_turns=2,
    )
    control_answer = str(control.final_output).strip()
    print(f"  answer without MCP: {control_answer[:160]}")
    leaked = org_name and org_name.lower() in control_answer.lower()
    record(
        "model cannot answer without MCP",
        not leaked,
        "model alone cannot produce the org name, so Test 3/4 required real MCP data"
        if not leaked
        else "model produced the name unaided - Test 4 is not conclusive",
    )

    # ----------------------------------------------------------------------
    print("TEST 6 - Falsification: a bad Close key must break the connection")
    print("  Proves the connection is genuinely authenticated against Close.")
    try:
        async with build_server("invalid_key_for_testing") as bad:
            await bad.list_tools()
        record("bad key rejected", False, "bad key was ACCEPTED - not really authenticating")
    except BaseException as exc:
        # The MCP client raises through a TaskGroup, so the useful status code
        # lives in a nested sub-exception rather than in str(exc).
        detail = flatten(exc)
        # Close's 401 surfaces either directly or wrapped as MCPError by the SDK.
        rejected = any(
            marker in detail
            for marker in ("401", "Unauthorized", "invalid_token", "MCPError")
        )
        record("bad key rejected", rejected,
               f"bad key rejected by Close ({detail[:90]})" if rejected
               else f"unexpected failure: {detail[:90]}")

    print("\n" + "=" * 62)
    for status, name, _ in results:
        print(f"  {status:4s}  {name}")
    failed = [r for r in results if r[0] == FAIL]
    print("=" * 62)
    print(f"  {len(results) - len(failed)}/{len(results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
