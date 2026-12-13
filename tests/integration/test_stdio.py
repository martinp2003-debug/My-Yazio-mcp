"""Run the real command as an MCP client would: a child process over stdio."""

import sys
from pathlib import Path
from typing import Literal

import pytest
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from fastmcp.exceptions import ToolError

from yazio_mcp.server import INSTRUCTIONS

WRITE_TOOLS = {
    "add_consumed_product",
    "add_manual_food_entry",
    "delete_consumed_item",
}


def stdio_client(
    cwd: Path,
    env: dict[str, str] | None = None,
    mode: Literal["legacy", "auto"] = "auto",
) -> Client[StdioTransport]:
    # An empty cwd keeps the developer's .env, hence any real account, out of reach.
    return Client(
        StdioTransport(
            command=sys.executable,
            args=["-m", "yazio_mcp.server"],
            env=env or {},
            cwd=str(cwd),
        ),
        mode=mode,
    )


async def test_stdio_is_the_default_transport(tmp_path: Path) -> None:
    async with stdio_client(tmp_path) as client:
        health = await client.call_tool("health_check")
        tools = {tool.name for tool in await client.list_tools()}

    assert health.data == {"status": "ok", "service": "yazio-mcp"}
    assert WRITE_TOOLS <= tools


@pytest.mark.parametrize("mode", ["legacy", "auto"])
async def test_client_receives_the_usage_rules(
    tmp_path: Path, mode: Literal["legacy", "auto"]
) -> None:
    # Clients connect with either the old or the new MCP handshake.
    async with stdio_client(tmp_path, mode=mode) as client:
        instructions = client.session.instructions

    assert instructions == INSTRUCTIONS


async def test_read_only_hides_and_refuses_write_tools(tmp_path: Path) -> None:
    async with stdio_client(tmp_path, {"YAZIO_READ_ONLY": "true"}) as client:
        tools = {tool.name for tool in await client.list_tools()}
        with pytest.raises(ToolError, match="Unknown tool"):
            await client.call_tool(
                "delete_consumed_item",
                {"day": "2026-10-27", "bucket": "products", "entry_id": "entry-id"},
            )

    assert "get_user" in tools
    assert tools.isdisjoint(WRITE_TOOLS)


async def test_missing_credentials_name_the_variables(tmp_path: Path) -> None:
    async with stdio_client(tmp_path) as client:
        with pytest.raises(ToolError, match="YAZIO_USERNAME, YAZIO_PASSWORD"):
            await client.call_tool("get_user")
