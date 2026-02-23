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
from urllib.parse import urlparse
from typing import Any
from contextvars import ContextVar, Token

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
# Connection IDs — FabricTool connection IDs vary by project type.
# ──────────────────────────────────────────────
_endpoint = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_AGENTS_ENDPOINT")
    or ""
)

_SUBSCRIPTION_ID = os.environ.get(
    "AZURE_SUBSCRIPTION_ID", "9ba9479b-92b5-45ef-b650-2fe80964990f"
)
_RESOURCE_GROUP = os.environ.get(
    "AZURE_RESOURCE_GROUP", "rg-dataagentfoundry-demo"
)
_HUB_NAME = os.environ.get("AZURE_AI_HUB_NAME", "dagentfndry-hub-x2yibw")
_PROJECT_NAME = os.environ.get("AZURE_AI_PROJECT_NAME", "dagentfndry-proj")
_MODEL_DEPLOYMENT = (
    os.environ.get("FOUNDRY_MODEL_DEPLOYMENT_NAME")
    or os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME")
    or os.environ.get("AZURE_OPENAI_DEPLOYMENT")
    or "gpt-4o"
)


def _extract_foundry_account_and_project(endpoint: str) -> tuple[str | None, str | None]:
    try:
        parsed = urlparse(endpoint)
        host = parsed.netloc
        path = parsed.path.strip("/")
    except Exception:
        return None, None

    if not host or "services.ai.azure.com" not in host:
        return None, None

    account = host.split(".", 1)[0] if "." in host else None
    project = None
    match = re.search(r"/projects/([^/]+)$", f"/{path}")
    if match:
        project = match.group(1)

    return account, project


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
_foundry_account, _foundry_project = _extract_foundry_account_and_project(_endpoint)

if _CONNECTION_PATH_MODE == "accounts":
    _CONN_BASE = (
        f"/subscriptions/{_SUBSCRIPTION_ID}"
        f"/resourceGroups/{_RESOURCE_GROUP}"
        f"/providers/Microsoft.MachineLearningServices"
        f"/accounts/{_HUB_NAME}"
        f"/projects/{_PROJECT_NAME}"
        f"/connections"
    )
elif _CONNECTION_PATH_MODE == "foundry-project" or (_foundry_account and _foundry_project):
    _CONN_BASE = (
        f"/subscriptions/{_SUBSCRIPTION_ID}"
        f"/resourceGroups/{_RESOURCE_GROUP}"
        f"/providers/Microsoft.CognitiveServices"
        f"/accounts/{_foundry_account or _HUB_NAME}"
        f"/projects/{_foundry_project or _PROJECT_NAME}"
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

FINANCE_CONNECTION_ID = os.environ.get(
    "FABRIC_FINANCE_CONNECTION_ID", f"{_CONN_BASE}/fabric-finance-agent"
)
NETWORKOPS_CONNECTION_ID = os.environ.get(
    "FABRIC_NETWORKOPS_CONNECTION_ID", f"{_CONN_BASE}/fabric-networkops-agent"
)

# Pre-existing agent IDs (created in Foundry portal with working Fabric tool bindings).
# When set, agents are retrieved instead of re-created, avoiding proliferation and
# ensuring the exact tool config that was validated in the portal is preserved.
FINANCE_AGENT_ID = os.environ.get("FINANCE_AGENT_ID", "")
NETWORKOPS_AGENT_ID = os.environ.get("NETWORKOPS_AGENT_ID", "")

# ──────────────────────────────────────────────
# Shared AgentsClient (lazy-init)
# ──────────────────────────────────────────────
_client: AgentsClient | None = None
_request_user_bearer_token: ContextVar[str | None] = ContextVar("request_user_bearer_token", default=None)


def set_request_user_bearer_token(token: str | None) -> Token:
    return _request_user_bearer_token.set(token)


def reset_request_user_bearer_token(token: Token) -> None:
    _request_user_bearer_token.reset(token)


def get_request_user_bearer_token() -> str | None:
    return _request_user_bearer_token.get()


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
        if FINANCE_AGENT_ID:
            _finance_agent = client.get_agent(agent_id=FINANCE_AGENT_ID)
            print(f"[tools] Reusing existing Finance agent: {FINANCE_AGENT_ID}")
        else:
            fabric = FabricTool(connection_id=FINANCE_CONNECTION_ID)
            _finance_agent = client.create_agent(
                model=_MODEL_DEPLOYMENT,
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
            print(f"[tools] Created new Finance agent: {_finance_agent.id}")
    return _finance_agent


def _get_networkops_agent():
    global _networkops_agent
    if _networkops_agent is None:
        client = _get_client()
        if NETWORKOPS_AGENT_ID:
            _networkops_agent = client.get_agent(agent_id=NETWORKOPS_AGENT_ID)
            print(f"[tools] Reusing existing NetworkOps agent: {NETWORKOPS_AGENT_ID}")
        else:
            fabric = FabricTool(connection_id=NETWORKOPS_CONNECTION_ID)
            _networkops_agent = client.create_agent(
                model=_MODEL_DEPLOYMENT,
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
            print(f"[tools] Created new NetworkOps agent: {_networkops_agent.id}")
    return _networkops_agent


def _run_sub_agent(agent, question: str, timeout: int = 120) -> str:
    """Run a FabricTool-backed sub-agent synchronously.

    FabricTool runs are processed server-side — no REQUIRES_ACTION loop needed.
    """
    client = _get_client()

    max_attempts = int(os.environ.get("FABRIC_SUBAGENT_MAX_ATTEMPTS", "2"))
    transient_markers = (
        "technical issue",
        "technical error",
        "couldn't retrieve",
        "error trying to retrieve",
        "temporary system issue",
    )

    last_response = "No response from sub-agent."

    for attempt in range(1, max_attempts + 1):
        thread = client.threads.create()
        client.messages.create(thread_id=thread.id, role="user", content=question)
        run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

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

        messages = client.messages.list(
            thread_id=thread.id,
            order=ListSortOrder.DESCENDING,
            limit=1,
        )

        response_text = "No response from sub-agent."
        for msg in messages:
            if msg.role == MessageRole.AGENT:
                for part in msg.content:
                    if hasattr(part, "text"):
                        response_text = part.text.value
                        break

        last_response = response_text

        response_lc = response_text.lower()
        is_transient = any(marker in response_lc for marker in transient_markers)
        if not is_transient or attempt == max_attempts:
            return response_text

        time.sleep(1)

    return last_response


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
    request_user_token = get_request_user_bearer_token()
    try:
        from fabric_client import FabricDataAgentClient

        direct_client = FabricDataAgentClient(user_bearer_token=request_user_token)
        direct_result = await direct_client.query_finance(question)
        if direct_result and not str(direct_result).lower().startswith("error "):
            return direct_result
    except Exception:
        pass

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
