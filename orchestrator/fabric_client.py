"""
NetBridge Analytics — Orchestrator Agent
Fabric Data Agent client for querying finance and network ops agents.
"""

import os
import json
import httpx
from azure.identity import DefaultAzureCredential


class FabricDataAgentClient:
    """Client for interacting with Fabric Data Agents via REST API."""

    BASE_URL = "https://api.fabric.microsoft.com/v1"

    def __init__(self, user_bearer_token: str | None = None):
        self.credential = DefaultAzureCredential()
        self.user_bearer_token = user_bearer_token
        self.workspace_id = os.environ["FABRIC_WORKSPACE_ID"]
        self.finance_agent_id = os.environ["FABRIC_FINANCE_AGENT_ID"]
        self.networkops_agent_id = os.environ["FABRIC_NETWORKOPS_AGENT_ID"]

    def _get_token(self) -> str:
        if self.user_bearer_token:
            return self.user_bearer_token
        token = self.credential.get_token("https://api.fabric.microsoft.com/.default")
        return token.token

    def _get_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._get_token()}",
            "Content-Type": "application/json",
        }

    async def query_agent(self, agent_id: str, question: str) -> str:
        """Send a question to a Fabric Data Agent and return the response."""
        url = (
            f"{self.BASE_URL}/workspaces/{self.workspace_id}"
            f"/items/{agent_id}/dataAgentChat/sessions"
        )
        headers = self._get_headers()

        async with httpx.AsyncClient(timeout=120.0) as client:
            # Create a chat session
            session_resp = await client.post(url, headers=headers, json={})
            if session_resp.status_code not in (200, 201):
                return f"Error creating agent session: {session_resp.status_code} - {session_resp.text}"

            session_data = session_resp.json()
            session_id = session_data.get("sessionId", session_data.get("id"))

            # Send the question
            chat_url = f"{url}/{session_id}/messages"
            msg_body = {"content": question, "role": "user"}
            chat_resp = await client.post(chat_url, headers=headers, json=msg_body)

            if chat_resp.status_code not in (200, 201):
                return f"Error querying agent: {chat_resp.status_code} - {chat_resp.text}"

            response_data = chat_resp.json()

            # Extract assistant response
            if isinstance(response_data, dict):
                content = response_data.get("content", "")
                if not content and "messages" in response_data:
                    for msg in response_data["messages"]:
                        if msg.get("role") == "assistant":
                            content = msg.get("content", "")
                            break
                return content or json.dumps(response_data)

            return json.dumps(response_data)

    async def query_finance(self, question: str) -> str:
        """Query the Finance Data Agent."""
        return await self.query_agent(self.finance_agent_id, question)

    async def query_network_ops(self, question: str) -> str:
        """Query the Network Operations Data Agent."""
        return await self.query_agent(self.networkops_agent_id, question)
