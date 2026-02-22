"""
NetBridge Analytics — Orchestrator Agent
Tool definitions for the AI Agent that routes to Fabric Data Agents.

Architecture:
  Orchestrator (FunctionTool)
    ├── query_finance_agent()   → Finance Sub-Agent   (FabricTool → Fabric Data Agent)
    └── query_network_ops_agent() → NetworkOps Sub-Agent (FabricTool → Fabric Data Agent)

Each sub-agent has exactly ONE FabricTool, satisfying the current SDK
limitation of one Fabric data-agent per AI agent.  The orchestrator
keeps FunctionTool so its runs go through REQUIRES_ACTION, preserving
the reasoning-trace the demo UI displays.
"""

import asyncio
import os
import re
import time
from typing import Any

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    FabricTool,
    FunctionTool,
    ListSortOrder,
    MessageRole,
    RunStatus,
)

# ──────────────────────────────────────────────
# Connection IDs — FabricTool requires the new
# "accounts/.../projects/..." ARM path format
# ──────────────────────────────────────────────
_endpoint = os.environ.get(
    "AZURE_AI_AGENTS_ENDPOINT",
    os.environ.get("AZURE_AI_PROJECT_ENDPOINT", ""),
)

_SUBSCRIPTION_ID = os.environ.get(
    "AZURE_SUBSCRIPTION_ID", "9ba9479b-92b5-45ef-b650-2fe80964990f"
)
_RESOURCE_GROUP = os.environ.get(
    "AZURE_RESOURCE_GROUP", "rg-dataagentfoundry-demo"
)
_HUB_NAME = os.environ.get("AZURE_AI_HUB_NAME", "dagentfndry-hub-x2yibw")
_PROJECT_NAME = os.environ.get("AZURE_AI_PROJECT_NAME", "dagentfndry-proj")


def _enable_workspace_connection_id_support() -> None:
    """Allow FabricTool to accept workspace-form connection IDs.

    The service and docs use:
    /subscriptions/.../resourceGroups/.../providers/Microsoft.MachineLearningServices/workspaces/<project>/connections/<name>

    Some SDK builds validate only accounts/projects IDs on the client side.
    """
    try:
        from azure.ai.agents.models import _patch as patch_mod
    except Exception:
        return

    if getattr(patch_mod, "_workspace_connection_patch_applied", False):
        return

    original_validator = getattr(patch_mod, "_is_valid_connection_id", None)
    if not callable(original_validator):
        return

    workspace_pattern = re.compile(
        r"^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/[^/]+/workspaces/[^/]+/connections/[^/]+$"
    )

    def _patched_validator(connection_id: str) -> bool:
        if isinstance(connection_id, str) and workspace_pattern.match(connection_id):
            return True
        return original_validator(connection_id)

    patch_mod._is_valid_connection_id = _patched_validator
    patch_mod._workspace_connection_patch_applied = True

_CONNECTION_PATH_MODE = os.environ.get("FABRIC_CONNECTION_PATH_MODE", "workspace").lower()

if _CONNECTION_PATH_MODE == "accounts":
    _CONN_BASE = (
        f"/subscriptions/{_SUBSCRIPTION_ID}"
        f"/resourceGroups/{_RESOURCE_GROUP}"
        f"/providers/Microsoft.MachineLearningServices"
        f"/accounts/{_HUB_NAME}"
        f"/projects/{_PROJECT_NAME}"
        f"/connections"
    )
else:
    _CONN_BASE = (
        f"/subscriptions/{_SUBSCRIPTION_ID}"
        f"/resourceGroups/{_RESOURCE_GROUP}"
        f"/providers/Microsoft.MachineLearningServices"
        f"/workspaces/{_PROJECT_NAME}"
        f"/connections"
    )

_enable_workspace_connection_id_support()

FINANCE_CONNECTION_ID = f"{_CONN_BASE}/fabric-finance-agent"
NETWORKOPS_CONNECTION_ID = f"{_CONN_BASE}/fabric-networkops-agent"

# ──────────────────────────────────────────────
# Shared AgentsClient (lazy-init)
# ──────────────────────────────────────────────
_client: AgentsClient | None = None


def _get_client() -> AgentsClient:
    global _client
    if _client is None:
        _client = AgentsClient(
            endpoint=_endpoint,
            credential=DefaultAzureCredential(),
        )
    return _client


# ──────────────────────────────────────────────
# Sub-agent helpers  (one FabricTool each)
# ──────────────────────────────────────────────
_finance_agent = None
_networkops_agent = None


def _get_finance_agent():
    global _finance_agent
    if _finance_agent is None:
        client = _get_client()
        fabric = FabricTool(connection_id=FINANCE_CONNECTION_ID)
        _finance_agent = client.create_agent(
            model=os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"),
            name="NetBridge Finance Sub-Agent",
            instructions=(
                "You are the NetBridge Finance Analyst. Use the connected Fabric "
                "data source to answer questions about billing, revenue, invoices, "
                "SLA credits, and customer contracts. Always return concrete numbers "
                "and format monetary values as $X,XXX.XX. Include customer_id and "
                "circuit_id in results for cross-domain correlation."
            ),
            tools=fabric.definitions,
            headers={"x-ms-enable-preview": "true"},
        )
    return _finance_agent


def _get_networkops_agent():
    global _networkops_agent
    if _networkops_agent is None:
        client = _get_client()
        fabric = FabricTool(connection_id=NETWORKOPS_CONNECTION_ID)
        _networkops_agent = client.create_agent(
            model=os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"),
            name="NetBridge NetworkOps Sub-Agent",
            instructions=(
                "You are the NetBridge Network Operations Analyst. Use the connected "
                "Fabric data source to answer questions about incidents, outages, "
                "circuit telemetry (latency, packet loss, jitter), MTTR, and change "
                "requests. Always return concrete numbers and metrics. Include "
                "circuit_id and customer_id in results for cross-domain correlation."
            ),
            tools=fabric.definitions,
            headers={"x-ms-enable-preview": "true"},
        )
    return _networkops_agent


def _run_sub_agent(agent, question: str, timeout: int = 120) -> str:
    """Run a FabricTool-backed sub-agent synchronously.

    FabricTool runs are processed server-side — no REQUIRES_ACTION loop needed.
    """
    client = _get_client()
    thread = client.threads.create()
    client.messages.create(thread_id=thread.id, role="user", content=question)
    run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

    # Poll until the run finishes
    elapsed = 0
    while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS):
        time.sleep(1)
        elapsed += 1
        if elapsed > timeout:
            return f"Sub-agent timed out after {timeout}s"
        run = client.runs.get(thread_id=thread.id, run_id=run.id)

    if run.status == RunStatus.FAILED:
        return f"Sub-agent error: {getattr(run, 'last_error', 'unknown error')}"
    if run.status != RunStatus.COMPLETED:
        return f"Sub-agent ended with status: {run.status}"

    # Extract the assistant's reply
    messages = client.messages.list(
        thread_id=thread.id,
        order=ListSortOrder.DESCENDING,
        limit=1,
    )
    for msg in messages:
        if msg.role == MessageRole.AGENT:
            for part in msg.content:
                if hasattr(part, "text"):
                    return part.text.value
    return "No response from sub-agent."


# ──────────────────────────────────────────────
# Tool functions called by the Orchestrator agent
# ──────────────────────────────────────────────

async def query_finance_agent(question: str) -> str:
    """
    Query the Finance Data Agent for billing, revenue, invoice, SLA credit,
    and customer contract information.

    Use this tool when the user asks about:
    - Revenue, MRR, billing, invoices, or payment status
    - Customer contracts, tiers, or account information
    - SLA credits, rebates, or credit exposure
    - Accounts receivable or outstanding balances
    - Financial metrics by customer, region, or circuit type

    Args:
        question: The financial question to ask the data agent.

    Returns:
        The agent's response with financial data and analysis.
    """
    agent = _get_finance_agent()
    return await asyncio.to_thread(_run_sub_agent, agent, question)


async def query_network_ops_agent(question: str) -> str:
    """
    Query the Network Operations Data Agent for incident, outage, telemetry,
    and change request information.

    Use this tool when the user asks about:
    - Incidents, tickets, or trouble reports
    - Outages, downtime, or service disruptions
    - Circuit health, latency, packet loss, jitter, or availability
    - Mean time to repair (MTTR) or resolution metrics
    - Change requests, maintenance windows, or planned work
    - Regional operations performance

    Args:
        question: The network operations question to ask the data agent.

    Returns:
        The agent's response with network operations data and analysis.
    """
    agent = _get_networkops_agent()
    return await asyncio.to_thread(_run_sub_agent, agent, question)


# ──────────────────────────────────────────────
# Exports (same interface main.py already uses)
# ──────────────────────────────────────────────

TOOL_SET = FunctionTool(functions=[query_finance_agent, query_network_ops_agent])

TOOL_FUNCTIONS: dict[str, Any] = {
    "query_finance_agent": query_finance_agent,
    "query_network_ops_agent": query_network_ops_agent,
}
