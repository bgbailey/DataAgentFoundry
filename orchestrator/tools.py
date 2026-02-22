"""
NetBridge Analytics — Orchestrator Agent
Tool definitions for the AI Agent that routes to Fabric Data Agents.
"""

import json
from typing import Any
from fabric_client import FabricDataAgentClient

_fabric_client = FabricDataAgentClient()

# ──────────────────────────────────────────────
# Tool function definitions (called by Agent SDK)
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
    return await _fabric_client.query_finance(question)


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
    return await _fabric_client.query_network_ops(question)


# Tool schema definitions for the Agent SDK
# Build a FunctionTool from the actual callables — the SDK introspects
# the function signatures and docstrings to generate JSON schemas.
from azure.ai.agents.models import FunctionTool

TOOL_SET = FunctionTool(functions=[query_finance_agent, query_network_ops_agent])

# Map function names to callables
TOOL_FUNCTIONS: dict[str, Any] = {
    "query_finance_agent": query_finance_agent,
    "query_network_ops_agent": query_network_ops_agent,
}
