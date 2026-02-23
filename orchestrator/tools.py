"""
NetBridge Analytics — Orchestrator Agent
Tool definitions for the AI Agent that routes to Fabric Data Agents.

Architecture (direct FabricTool — no sub-agents):
  Orchestrator (gpt-4o + FabricTool)
    ├── fabric-finance-agent      → Fabric Finance Data Agent (server-side)
    └── fabric-networkops-agent   → Fabric NetworkOps Data Agent (server-side)

FabricTool calls are handled entirely by the Azure AI Agent service.
No intermediate sub-agent hop, no gpt-4o pass-through agents.
"""

import os

from azure.ai.agents.models import (
    MicrosoftFabricToolDefinition,
)

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
FINANCE_CONNECTION_ID = os.environ.get(
    "FABRIC_FINANCE_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-finance-agent",
)

NETWORKOPS_CONNECTION_ID = os.environ.get(
    "FABRIC_NETWORKOPS_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-networkops-agent",
)

# ──────────────────────────────────────────────
# FabricTool definitions with routing instructions
# ──────────────────────────────────────────────
FINANCE_TOOL = MicrosoftFabricToolDefinition({
    "type": "fabric_dataagent",
    "fabric_dataagent": {
        "instructions": (
            "Finance Data Agent: Use for ALL financial questions — "
            "revenue, billing, invoices, SLA credits, customer contracts, "
            "accounts receivable, MRR, payment status, circuit pricing."
        ),
        "connections": [{"connection_id": FINANCE_CONNECTION_ID}],
    },
})

NETWORKOPS_TOOL = MicrosoftFabricToolDefinition({
    "type": "fabric_dataagent",
    "fabric_dataagent": {
        "instructions": (
            "NetworkOps Data Agent: Use for ALL network operations questions — "
            "incidents, outages, telemetry, MTTR, change requests, "
            "circuit health, latency, packet loss, jitter, availability, regions."
        ),
        "connections": [{"connection_id": NETWORKOPS_CONNECTION_ID}],
    },
})

# Combined tool definitions list for the orchestrator agent
TOOL_DEFINITIONS = [FINANCE_TOOL, NETWORKOPS_TOOL]
