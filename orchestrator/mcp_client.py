import asyncio
import json
import os
from typing import Any, Dict

from mcp.client import ClientSession
from mcp.transport.stdioserver import StdioServerTransport

# Configurable via env
FABRIC_MCP_CMD = os.environ.get("FABRIC_MCP_CMD")
FABRIC_MCP_ENV = os.environ.get("FABRIC_MCP_ENV")  # JSON string of env vars if needed

# Example defaults from docs (edit as needed)
DEFAULT_CMD = [
    "fabric-data-agent-mcp-server",
    # If the server expects workspace/agent ids, pass them as args:
    # "--workspace-id", os.environ.get("FABRIC_WORKSPACE_ID", ""),
    # "--agent-id", os.environ.get("FABRIC_NETWORKOPS_AGENT_ID", ""),
]

_transport = None
_session: ClientSession | None = None


def _build_cmd() -> list[str]:
    if FABRIC_MCP_CMD:
        # allow JSON array or space-delimited string
        try:
            return json.loads(FABRIC_MCP_CMD)
        except Exception:
            return FABRIC_MCP_CMD.split()
    return DEFAULT_CMD


async def _ensure_session() -> ClientSession:
    global _transport, _session
    if _session:
        return _session
    cmd = _build_cmd()
    env_vars: Dict[str, str] = {}
    if FABRIC_MCP_ENV:
        try:
            env_vars = json.loads(FABRIC_MCP_ENV)
        except Exception:
            pass
    _transport = StdioServerTransport(cmd=cmd, env=env_vars)
    await _transport.__aenter__()
    _session = ClientSession(_transport)
    await _session.initialize()
    return _session


async def call_fabric_tool(tool_name: str, args: dict[str, Any]) -> str:
    session = await _ensure_session()
    result = await session.call_tool(tool_name, args)
    return json.dumps(result, default=str)


async def list_tools() -> list[str]:
    session = await _ensure_session()
    tools = await session.list_tools()
    return [t.name for t in tools]


async def close():
    global _transport, _session
    if _session:
        await _session.close()
        _session = None
    if _transport:
        await _transport.__aexit__(None, None, None)
        _transport = None
