"""
NetBridge Analytics — Orchestrator Agent
Tool definitions for the AI Agent that routes to Fabric Data Agents.

Architecture:
  Orchestrator (FunctionTool)
    ├── query_finance_agent()      → Finance Sub-Agent (FabricTool) → Fabric Data Agent
    └── query_network_ops_agent()  → NetworkOps Sub-Agent (FabricTool) → Fabric Data Agent

Each sub-agent is created once (or reused by ID from env) and uses FabricTool
to connect to the corresponding Fabric Data Agent via project connection.
Sub-agents pass the user's query through verbatim — no interpretation.
"""

import asyncio
import json
import os
import time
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
# User-token pass-through (kept for future use)
# ──────────────────────────────────────────────
_request_user_bearer_token: ContextVar[str | None] = ContextVar("request_user_bearer_token", default=None)


def set_request_user_bearer_token(token: str | None) -> Token:
    return _request_user_bearer_token.set(token)


def reset_request_user_bearer_token(token: Token) -> None:
    _request_user_bearer_token.reset(token)


def get_request_user_bearer_token() -> str | None:
    return _request_user_bearer_token.get()


# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
PROJECT_ENDPOINT = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    or ""
)

MODEL_DEPLOYMENT = os.environ.get("FOUNDRY_MODEL_DEPLOYMENT_NAME") or os.environ.get("AZURE_OPENAI_DEPLOYMENT") or "gpt-5-mini"

# Sub-agents MUST use gpt-4o — gpt-5-mini doesn't support fabric_dataagent tool type
SUB_AGENT_MODEL = os.environ.get("SUB_AGENT_MODEL", "gpt-4o")

FINANCE_CONNECTION_ID = os.environ.get(
    "FABRIC_FINANCE_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-finance-agent",
)

NETWORKOPS_CONNECTION_ID = os.environ.get(
    "FABRIC_NETWORKOPS_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-networkops-agent",
)

# Sub-agent IDs (persisted in env to avoid recreation)
FINANCE_AGENT_ID = os.environ.get("FINANCE_SUB_AGENT_ID", "")
NETWORKOPS_AGENT_ID = os.environ.get("NETWORKOPS_SUB_AGENT_ID", "")

# ──────────────────────────────────────────────
# Sub-agent instructions (pass-through only)
# ──────────────────────────────────────────────
FINANCE_SUB_AGENT_INSTRUCTIONS = """You are a pass-through query agent for the NetBridge Finance Data Agent.

CRITICAL RULES:
1. Pass the user's question EXACTLY as received to the Fabric Data Agent tool. Do NOT rephrase, interpret, or modify the query.
2. Return the Fabric Data Agent's response EXACTLY as received. Do NOT summarize, interpret, or add commentary.
3. You are a transparent relay — nothing more."""

NETWORKOPS_SUB_AGENT_INSTRUCTIONS = """You are a pass-through query agent for the NetBridge Network Operations Data Agent.

CRITICAL RULES:
1. Pass the user's question EXACTLY as received to the Fabric Data Agent tool. Do NOT rephrase, interpret, or modify the query.
2. Return the Fabric Data Agent's response EXACTLY as received. Do NOT summarize, interpret, or add commentary.
3. You are a transparent relay — nothing more."""

# ──────────────────────────────────────────────
# Lazy singleton clients / agents
# ──────────────────────────────────────────────
_sub_client: AgentsClient | None = None
_finance_agent = None
_networkops_agent = None


def _get_sub_client() -> AgentsClient:
    global _sub_client
    if _sub_client is None:
        _sub_client = AgentsClient(
            endpoint=PROJECT_ENDPOINT,
            credential=DefaultAzureCredential(),
        )
    return _sub_client


def _get_or_create_sub_agent(
    *,
    name: str,
    instructions: str,
    connection_id: str,
    existing_id: str,
) -> Any:
    """Get an existing sub-agent or create a new one with FabricTool."""
    client = _get_sub_client()
    fabric_tool = FabricTool(connection_id=connection_id)

    if existing_id:
        try:
            agent = client.get_agent(agent_id=existing_id)
            agent = client.update_agent(
                agent_id=agent.id,
                model=SUB_AGENT_MODEL,
                name=name,
                instructions=instructions,
                tools=fabric_tool.definitions,
            )
            print(f"[tools] Reusing sub-agent '{name}': {agent.id}")
            return agent
        except Exception as exc:
            print(f"[tools] Could not reuse sub-agent {existing_id}: {exc}")

    agent = client.create_agent(
        model=SUB_AGENT_MODEL,
        name=name,
        instructions=instructions,
        tools=fabric_tool.definitions,
    )
    print(f"[tools] Created sub-agent '{name}': {agent.id}")
    return agent


def get_finance_agent():
    global _finance_agent
    if _finance_agent is None:
        _finance_agent = _get_or_create_sub_agent(
            name="NetBridge Finance Sub-Agent",
            instructions=FINANCE_SUB_AGENT_INSTRUCTIONS,
            connection_id=FINANCE_CONNECTION_ID,
            existing_id=FINANCE_AGENT_ID,
        )
    return _finance_agent


def get_networkops_agent():
    global _networkops_agent
    if _networkops_agent is None:
        _networkops_agent = _get_or_create_sub_agent(
            name="NetBridge NetworkOps Sub-Agent",
            instructions=NETWORKOPS_SUB_AGENT_INSTRUCTIONS,
            connection_id=NETWORKOPS_CONNECTION_ID,
            existing_id=NETWORKOPS_AGENT_ID,
        )
    return _networkops_agent


# ──────────────────────────────────────────────
# Run a sub-agent synchronously and return text
# ──────────────────────────────────────────────
def _run_sub_agent(agent, question: str) -> str:
    """Send a question to a sub-agent, poll until done, return the text response."""
    client = _get_sub_client()
    thread = client.threads.create()

    client.messages.create(
        thread_id=thread.id,
        role="user",
        content=question,
    )

    run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

    while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS, RunStatus.REQUIRES_ACTION):
        time.sleep(0.5)
        run = client.runs.get(thread_id=thread.id, run_id=run.id)

    if run.status == RunStatus.FAILED:
        return f"Sub-agent run failed: {run.last_error}"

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
    return "(no response from sub-agent)"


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
    agent = get_finance_agent()
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run_sub_agent, agent, question)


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
    agent = get_networkops_agent()
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run_sub_agent, agent, question)


# ──────────────────────────────────────────────
# Exports (same interface main.py already uses)
# ──────────────────────────────────────────────

TOOL_SET = FunctionTool(functions=[query_finance_agent, query_network_ops_agent])

TOOL_FUNCTIONS: dict[str, Any] = {
    "query_finance_agent": query_finance_agent,
    "query_network_ops_agent": query_network_ops_agent,
}
