"""Remote FastMCP client integration using `langchain-mcp-adapters`.

Every commerce operation performed by Genie goes through the remote Streamable
HTTP MCP server with the authenticated user's Commerce Bearer token passed
dynamically per request. No tokens are hardcoded or shared across users.
"""

import json
from typing import Any

from langchain_core.tools import BaseTool
from langchain_mcp_adapters.client import MultiServerMCPClient

from app.config import get_settings


class MCPConnectionError(Exception):
    """Raised when the remote MCP server cannot be reached or fails."""


def build_mcp_client(user_commerce_token: str) -> MultiServerMCPClient:
    settings = get_settings()
    return MultiServerMCPClient(
        {
            "twiggy": {
                "transport": "streamable_http",
                "url": settings.mcp_server_url,
                "headers": {
                    "Authorization": f"Bearer {user_commerce_token}",
                },
            }
        }
    )


async def load_user_mcp_tools(user_commerce_token: str) -> list[BaseTool]:
    """Discover and return LangChain tools bound to this user's Bearer token."""
    client = build_mcp_client(user_commerce_token)
    try:
        return await client.get_tools()
    except Exception as exc:
        raise MCPConnectionError(
            f"Unable to connect to remote MCP server at {get_settings().mcp_server_url}."
        ) from exc


def parse_mcp_tool_output(raw: Any) -> dict[str, Any]:
    """Normalize MCP tool outputs (dict, JSON string, or content-block list) into a dict."""
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {"value": parsed}
        except ValueError:
            return {"text": raw}
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and item.get("type") == "text":
                try:
                    parsed = json.loads(item.get("text", ""))
                    if isinstance(parsed, dict):
                        return parsed
                except ValueError:
                    return {"text": item.get("text", "")}
    return {"raw": str(raw)}


async def call_mcp_tool_by_name(
    user_commerce_token: str,
    tool_name: str,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Directly invoke a single remote MCP tool for a user (used by SSE tracking & prefs)."""
    tools = await load_user_mcp_tools(user_commerce_token)
    target = next((t for t in tools if t.name == tool_name), None)
    if target is None:
        raise MCPConnectionError(f"Required MCP tool '{tool_name}' is not available on the MCP server.")
    raw = await target.ainvoke(arguments or {})
    return parse_mcp_tool_output(raw)
