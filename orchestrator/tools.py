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

try:
    from mcp_client import call_fabric_tool, list_tools  # MCP direct call
except ImportError:
    # MCP dependency may be optional; guard for environments where it's not installed yet
    call_fabric_tool = None
    list_tools = None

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
DEBUG_SUBAGENT = bool(int(os.environ.get("DEBUG_SUBAGENT", "0")))
USE_THREAD_CACHE = bool(int(os.environ.get("USE_THREAD_CACHE", "0")))
_thread_cache: dict[str, Any] = {}  # agent_id -> thread (optional reuse)

FINANCE_SUB_AGENT_INSTRUCTIONS = """You are a pass-through query agent for the NetBridge Finance Data Agent.

CRITICAL RULES:
1. Call the Fabric Data Agent tool immediately. Do NOT plan, reason, or reformulate. Use the tool as soon as the user asks.
2. Pass the user's question EXACTLY as received to the Fabric Data Agent tool. Do NOT rephrase, interpret, or modify the query.
3. Return the Fabric Data Agent's response EXACTLY as received. Do NOT summarize, interpret, or add commentary.
4. If the tool returns "No data found", do a single automatic retry with a broadened timeframe (last 12 months) and a relaxed status filter (any status) — then return both results.
5. You are a transparent relay — nothing more."""

NETWORKOPS_SUB_AGENT_INSTRUCTIONS = """You are a pass-through query agent for the NetBridge Network Operations Data Agent.

CRITICAL RULES:
1. Call the Fabric Data Agent tool immediately. Do NOT plan, reason, or reformulate. Use the tool as soon as the user asks.
2. Pass the user's question EXACTLY as received to the Fabric Data Agent tool. Do NOT rephrase, interpret, or modify the query.
3. Return the Fabric Data Agent's response EXACTLY as received. Do NOT summarize, interpret, or add commentary.
4. If the tool returns "No data found", do a single automatic retry with a broadened timeframe (last 12 months) and a relaxed status filter (any status) — then return both results.
5. You are a transparent relay — nothing more."""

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
def _maybe_retry_variants(client: AgentsClient, agent, question: str, thread_id: str) -> list[dict[str, Any]]:
    """
    If the initial response indicates "No data" try one automatic retry with
    broader timeframe and relaxed status filters. Returns list of attempts.
    """
    attempts: list[dict[str, Any]] = []
    # Variant 1: broader timeframe
    variant_q = (
        question
        + "\n\nIf timeframe is missing, assume last 12 months. Include any status (resolved, closed, open) for severity containing 'P1'."
    )
    attempts.append({"label": "retry_broadened", "question": variant_q})
    return attempts


def _run_sub_agent(agent, question: str) -> str:
    """Send a question to a sub-agent, poll until done, return a JSON-encoded response for richer debugging."""
    client = _get_sub_client()
    # Optional thread cache (disabled by default to avoid context carryover). Use USE_THREAD_CACHE=1 to enable.
    if USE_THREAD_CACHE:
        thread = _thread_cache.get(agent.id) or client.threads.create()
        _thread_cache[agent.id] = thread
    else:
        thread = client.threads.create()

    # Add user message
    client.messages.create(
        thread_id=thread.id,
        role="user",
        content=question,
    )

    t0 = time.time()
    run = client.runs.create(thread_id=thread.id, agent_id=agent.id)
    if DEBUG_SUBAGENT:
        print(f"[subagent][{agent.name}] run created: run_id={run.id} thread_id={thread.id} question={question}")

    # Poll loop with finer granularity and timestamps
    poll_interval = 0.25
    poll_events: list[dict[str, Any]] = []
    while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS, RunStatus.REQUIRES_ACTION):
        time.sleep(poll_interval)
        run = client.runs.get(thread_id=thread.id, run_id=run.id)
        if DEBUG_SUBAGENT:
            poll_events.append({"ts": round(time.time() - t0, 2), "status": run.status})
    latency = round(time.time() - t0, 2)
    if DEBUG_SUBAGENT:
        print(f"[subagent][{agent.name}] completed status={run.status} latency={latency}s poll_events={poll_events}")

    if run.status == RunStatus.FAILED:
        payload = {
            "status": "failed",
            "error": run.last_error,
            "question": question,
            "thread_id": thread.id,
            "run_id": run.id,
            "latency_secs": latency,
        }
        if DEBUG_SUBAGENT:
            print(f"[subagent][{agent.name}] FAILED {payload}")
        return json.dumps(payload)

    # Collect response
    messages = client.messages.list(
        thread_id=thread.id,
        order=ListSortOrder.DESCENDING,
        limit=1,
    )
    response_text = "(no response from sub-agent)"
    for msg in messages:
        if msg.role == MessageRole.AGENT:
            for part in msg.content:
                if hasattr(part, "text"):
                    response_text = part.text.value
                    break
    # Optional retry if "No data" pattern is detected
    retries_run: list[dict[str, Any]] = []
    if "No data" in response_text or "no data" in response_text:
        for retry in _maybe_retry_variants(client, agent, question, thread.id):
            variant_question = retry["question"]
            client.messages.create(
                thread_id=thread.id,
                role="user",
                content=variant_question,
            )
            t1 = time.time()
            retry_run = client.runs.create(thread_id=thread.id, agent_id=agent.id)
            if DEBUG_SUBAGENT:
                print(f"[subagent][{agent.name}] retry run created: run_id={retry_run.id}")
            # Poll retry with same interval
            poll_interval = 0.25
            retry_polls = []
            while retry_run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS, RunStatus.REQUIRES_ACTION):
                time.sleep(poll_interval)
                retry_run = client.runs.get(thread_id=thread.id, run_id=retry_run.id)
                retry_polls.append({"ts": round(time.time() - t1, 2), "status": str(retry_run.status)})
            retry_latency = round(time.time() - t1, 2)
            retry_resp_text = "(no response from sub-agent)"
            retry_msgs = client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=1)
            for msg in retry_msgs:
                if msg.role == MessageRole.AGENT:
                    for part in msg.content:
                        if hasattr(part, "text"):
                            retry_resp_text = part.text.value
                            break
            retries_run.append(
                {
                    "question": variant_question,
                    "response_text": retry_resp_text,
                    "latency_secs": retry_latency,
                    "polls": retry_polls,
                }
            )
            # propagate successful retry if it returns data
            if not ("No data" in retry_resp_text or "no data" in retry_resp_text):
                response_text = retry_resp_text
                latency += retry_latency
                break

    payload = {
        "status": "succeeded",
        "question": question,
        "response_text": response_text,
        "thread_id": thread.id,
        "run_id": run.id,
        "latency_secs": latency,
        "retries": retries_run,
        "poll_events": poll_events,
        "tool_path": "sub_agent",
    }

    if DEBUG_SUBAGENT:
        print(f"[subagent][{agent.name}] payload={json.dumps(payload, indent=2)}")
    return json.dumps(payload)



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

# ──────────────────────────────────────────────
# MCP direct call helpers (optional faster path)
# ──────────────────────────────────────────────
# Toggle via env: USE_MCP_DIRECT=1
USE_MCP_DIRECT = bool(int(os.environ.get("USE_MCP_DIRECT", "0")))
# Tool names per Fabric MCP server docs. Adjust if different.
MCP_FINANCE_TOOL = os.environ.get("FABRIC_MCP_FINANCE_TOOL", "ask_data_agent")
MCP_NETWORKOPS_TOOL = os.environ.get("FABRIC_MCP_NETWORKOPS_TOOL", "ask_data_agent")

async def _wrap_mcp_call(tool_name: str, question: str) -> str:
    if not call_fabric_tool:
        return json.dumps({"status": "failed", "error": "MCP client not installed", "question": question, "tool_path": "mcp"})
    payload = {"query": question}
    result = await call_fabric_tool(tool_name, payload)
    # Normalize response_text for consistency
    try:
        parsed = json.loads(result)
    except Exception:
        parsed = {"raw": result}
    if isinstance(parsed, dict) and "response_text" not in parsed:
        # best effort: pick first string field
        for k, v in parsed.items():
            if isinstance(v, str):
                parsed["response_text"] = v
                break
    parsed["tool_path"] = "mcp"
    return json.dumps(parsed, default=str)


async def query_finance_agent_mcp(question: str) -> str:
    """Call Fabric Finance Data Agent directly via MCP."""
    try:
        return await _wrap_mcp_call(MCP_FINANCE_TOOL, question)
    except Exception as exc:
        return json.dumps({"status": "failed", "error": str(exc), "question": question, "tool_path": "mcp"})

async def query_network_ops_agent_mcp(question: str) -> str:
    """Call Fabric NetworkOps Data Agent directly via MCP."""
    try:
        return await _wrap_mcp_call(MCP_NETWORKOPS_TOOL, question)
    except Exception as exc:
        return json.dumps({"status": "failed", "error": str(exc), "question": question, "tool_path": "mcp"})

# Combined tool set: include MCP tools to expose both paths
TOOL_SET = FunctionTool(
    functions=[
        query_finance_agent,
        query_network_ops_agent,
        query_finance_agent_mcp,
        query_network_ops_agent_mcp,
    ]
)

TOOL_FUNCTIONS: dict[str, Any] = {
    "query_finance_agent": query_finance_agent,
    "query_network_ops_agent": query_network_ops_agent,
    "query_finance_agent_mcp": query_finance_agent_mcp,
    "query_network_ops_agent_mcp": query_network_ops_agent_mcp,
}
