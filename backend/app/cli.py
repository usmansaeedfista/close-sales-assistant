"""Terminal client for the Close Sales Assistant.

Run:  uv run python -m app.cli

An alternative front door to the same agent the HTTP API serves; both build it
from app/agent.py, so behaviour cannot diverge between them.
"""

import asyncio
import sys

from agents import Agent, Runner
from agents.mcp import MCPServerStreamableHttp

from app import agent as config


async def chat_loop(agent: Agent) -> None:
    """Read questions from the terminal until the user exits."""
    print()
    print("Close Sales Assistant")
    print("Type 'exit' to quit.")
    print()

    while True:
        try:
            # to_thread keeps blocking stdin off the event loop.
            user_input = await asyncio.to_thread(input, "You: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return

        user_input = user_input.strip()
        if not user_input:
            continue
        if user_input.lower() in {"exit", "quit"}:
            return

        try:
            result = await Runner.run(agent, user_input)
        except KeyboardInterrupt:
            print("\nCancelled.")
            continue
        except BaseException as exc:  # noqa: BLE001 - one bad turn must not end the session
            # Per-turn failures (MCP tool error, Gemini API error) are reported and
            # the loop continues.
            print(f"\nAgent: request failed. {config.describe_error(exc)}\n")
            continue

        print(f"\nAgent:\n{result.final_output}\n")


async def main() -> int:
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

    print("Starting Close MCP connection...")
    try:
        async with close_server:
            print("Connected to Close MCP.")

            tools = await close_server.list_tools()
            print(f"Close MCP tools discovered: {len(tools)}")
            for tool in tools:
                print(f"  - {tool.name}")

            agent = Agent(
                name="Close Sales Assistant",
                instructions=config.AGENT_INSTRUCTIONS,
                model=model,
                mcp_servers=[close_server],
            )
            print("Agent ready.")

            await chat_loop(agent)
    except KeyboardInterrupt:
        print()
    except BaseException as exc:  # noqa: BLE001 - startup failure, report and exit
        summary = config.describe_error(exc)
        print("Failed to connect to Close MCP.")
        if config.looks_like_auth_failure(summary):
            print("Authentication was rejected. Check CLOSE_API_KEY.")
        else:
            print("Check CLOSE_API_KEY and Close MCP availability.")
        print(f"Details: {summary}")
        return 1

    print("Close MCP connection closed. Goodbye.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
