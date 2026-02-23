"""
NetBridge Analytics — Fabric Agent Caller
Calls Fabric Data Agents via Azure AI Foundry agents (each with a single FabricTool).

Architecture:
  Local Python code
    ├── Finance Agent   (gpt-4o + 1 MicrosoftFabricToolDefinition)
    └── NetworkOps Agent (gpt-4o + 1 MicrosoftFabricToolDefinition)

Each Foundry agent has exactly ONE FabricTool, eliminating the dual-tool
routing ambiguity that caused the model to call the wrong agent.
The local orchestrator handles routing — not the Foundry model.
"""

import asyncio
import os
import time
from typing import Optional

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    ListSortOrder,
    MessageRole,
    MicrosoftFabricToolDefinition,
    RunStatus,
)


# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
PROJECT_ENDPOINT = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    or ""
)

# FabricTool requires gpt-4o (gpt-5-mini does not support fabric_dataagent)
FABRIC_MODEL = "gpt-4o"

# Connection IDs for Fabric Data Agents
FINANCE_CONNECTION_ID = os.environ.get(
    "FABRIC_FINANCE_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo"
    "/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw"
    "/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-finance-agent",
)

NETWORKOPS_CONNECTION_ID = os.environ.get(
    "FABRIC_NETWORKOPS_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo"
    "/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw"
    "/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-networkops-agent",
)

# Agent IDs — reuse existing agents if set in .env
FINANCE_AGENT_ID = os.environ.get("FINANCE_SUB_AGENT_ID", "")
NETWORKOPS_AGENT_ID = os.environ.get("NETWORKOPS_SUB_AGENT_ID", "")


def _build_fabric_tool(connection_id: str) -> MicrosoftFabricToolDefinition:
    """Build a single MicrosoftFabricToolDefinition."""
    return MicrosoftFabricToolDefinition({
        "type": "fabric_dataagent",
        "fabric_dataagent": {
            "connections": [{"connection_id": connection_id}],
        },
    })


class FabricAgentCaller:
    """Calls Fabric Data Agents via single-FabricTool Foundry agents.

    At startup, ensures two agents exist (one per Data Agent), each with
    exactly one FabricTool.  query_finance / query_networkops create a
    thread, run the agent, poll to completion, and return the text response.
    """

    def __init__(self):
        credential = DefaultAzureCredential()
        self.client = AgentsClient(
            endpoint=PROJECT_ENDPOINT,
            credential=credential,
        )
        self.finance_agent = self._ensure_agent(
            agent_id=FINANCE_AGENT_ID,
            name="NetBridge Finance FabricTool",
            instructions=(
                "You are a finance data agent. Answer the user's question about "
                "financial data using the connected Fabric Data Agent. "
                "Return data directly — tables, numbers, and facts. "
                "Do not refuse; always query the data source."
            ),
            connection_id=FINANCE_CONNECTION_ID,
        )
        self.networkops_agent = self._ensure_agent(
            agent_id=NETWORKOPS_AGENT_ID,
            name="NetBridge NetworkOps FabricTool",
            instructions=(
                "You are a network operations data agent. Answer the user's question "
                "about network operations data using the connected Fabric Data Agent. "
                "Return data directly — tables, numbers, and facts. "
                "Do not refuse; always query the data source."
            ),
            connection_id=NETWORKOPS_CONNECTION_ID,
        )
        print(f"[fabric_agents] Finance agent: {self.finance_agent.id}")
        print(f"[fabric_agents] NetworkOps agent: {self.networkops_agent.id}")

    def _ensure_agent(
        self,
        agent_id: str,
        name: str,
        instructions: str,
        connection_id: str,
    ):
        """Create or update a Foundry agent with a single FabricTool."""
        tool = _build_fabric_tool(connection_id)
        if agent_id:
            try:
                agent = self.client.get_agent(agent_id=agent_id)
                agent = self.client.update_agent(
                    agent_id=agent.id,
                    model=FABRIC_MODEL,
                    name=name,
                    instructions=instructions,
                    tools=[tool],
                )
                print(f"[fabric_agents] Reusing agent {agent.id}: {name}")
                return agent
            except Exception as e:
                print(f"[fabric_agents] Could not reuse {agent_id}: {e}")

        agent = self.client.create_agent(
            model=FABRIC_MODEL,
            name=name,
            instructions=instructions,
            tools=[tool],
        )
        print(f"[fabric_agents] Created agent {agent.id}: {name}")
        return agent

    async def _call_agent(self, agent, question: str, timeout: float = 120.0) -> dict:
        """Run a question through an agent and return {text, duration_seconds}.

        Creates a fresh thread each time (stateless per question).
        """
        start = time.time()
        thread = self.client.threads.create()
        self.client.messages.create(
            thread_id=thread.id,
            role="user",
            content=question,
        )
        run = self.client.runs.create(thread_id=thread.id, agent_id=agent.id)

        # Poll until terminal state
        while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS, RunStatus.REQUIRES_ACTION):
            elapsed = time.time() - start
            if elapsed > timeout:
                break
            await asyncio.sleep(1.0)
            run = self.client.runs.get(thread_id=thread.id, run_id=run.id)

        duration = round(time.time() - start, 2)

        if run.status == RunStatus.FAILED:
            error_msg = str(run.last_error) if run.last_error else "Unknown error"
            return {"text": f"[Agent error: {error_msg}]", "duration_seconds": duration, "status": "failed"}

        if run.status not in (RunStatus.COMPLETED,):
            return {"text": f"[Agent timed out: status={run.status}]", "duration_seconds": duration, "status": "timeout"}

        # Extract response
        messages = self.client.messages.list(
            thread_id=thread.id,
            order=ListSortOrder.DESCENDING,
            limit=1,
        )
        response_text = ""
        for msg in messages:
            if msg.role == MessageRole.AGENT:
                for part in msg.content:
                    if hasattr(part, "text"):
                        response_text = part.text.value
                        break
                break

        # Clean up thread
        try:
            self.client.threads.delete(thread_id=thread.id)
        except Exception:
            pass

        return {"text": response_text, "duration_seconds": duration, "status": "completed"}

    async def query_finance(self, question: str) -> dict:
        """Query the Finance Data Agent. Returns {text, duration_seconds, status}."""
        return await self._call_agent(self.finance_agent, question)

    async def query_networkops(self, question: str) -> dict:
        """Query the NetworkOps Data Agent. Returns {text, duration_seconds, status}."""
        return await self._call_agent(self.networkops_agent, question)
