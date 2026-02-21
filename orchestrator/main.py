"""
NetBridge Analytics — Orchestrator Agent
Main entry point: FastAPI server with Azure AI Agent SDK orchestration.
"""

import asyncio
import json
import os
import sys

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    FunctionTool,
    ListSortOrder,
    MessageRole,
    RunStatus,
    ToolOutput,
)
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from tools import TOOL_DEFINITIONS, TOOL_FUNCTIONS

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
AZURE_AI_PROJECT_ENDPOINT = (
    f"https://{os.environ['AZURE_OPENAI_ENDPOINT'].split('//')[1].split('.')[0]}"
    f".services.ai.azure.com/api"
    if "AZURE_AI_PROJECT_ENDPOINT" not in os.environ
    else os.environ["AZURE_AI_PROJECT_ENDPOINT"]
)

# Override with explicit project endpoint if available
PROJECT_ENDPOINT = os.environ.get(
    "AZURE_AI_PROJECT_ENDPOINT",
    # Construct from AI project resource
    f"https://{os.environ.get('AZURE_AI_HUB_NAME', 'dagentfndry-hub-x2yibw')}"
    f".{os.environ.get('AZURE_REGION', 'westus3')}.api.azureml.ms",
)

MODEL_DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o")

SYSTEM_PROMPT = """You are the NetBridge Analytics Orchestrator — an AI assistant for a network services company. You coordinate between two specialized data agents to answer questions that may span finance and network operations.

## Your Capabilities
You have access to two tools:
1. **query_finance_agent** — Queries billing, invoice, revenue, SLA credit, and customer contract data from a semantic model.
2. **query_network_ops_agent** — Queries incident tickets, outage events, circuit telemetry (latency, packet loss, jitter), MTTR, and change request data from a lakehouse.

## Routing Rules
- **Finance-only questions** (revenue, invoices, credits, billing, contracts): Use query_finance_agent only.
- **Network ops-only questions** (incidents, outages, telemetry, MTTR, change requests): Use query_network_ops_agent only.
- **Cross-domain questions** (e.g., "SLA credits from outages", "revenue at risk from incidents"): Use BOTH tools, then synthesize.

## Cross-Domain Synthesis
When answering cross-domain questions:
1. Query both agents with appropriately tailored sub-questions.
2. Correlate results using shared keys (customer_id, circuit_id).
3. Perform advanced reasoning: calculate financial impact, identify trends, make recommendations.
4. Present a unified answer — the user should not see the seam between data sources.

## Response Guidelines
- Always cite specific numbers, dates, and metrics from the data.
- Format monetary values as currency ($X,XXX.XX).
- When showing rankings or lists, use tables.
- For projections or what-if scenarios, clearly state assumptions.
- If data is insufficient to answer, say so and suggest what additional information would help.
"""

# ──────────────────────────────────────────────
# FastAPI app
# ──────────────────────────────────────────────
app = FastAPI(
    title="NetBridge Analytics Orchestrator",
    description="AI orchestrator agent routing across Fabric Data Agents",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ──────────────────────────────────────────────
# Agent SDK setup (lazy init)
# ──────────────────────────────────────────────
_agents_client = None
_agent = None


def get_agents_client():
    global _agents_client
    if _agents_client is None:
        credential = DefaultAzureCredential()
        _agents_client = AgentsClient(
            endpoint=PROJECT_ENDPOINT,
            credential=credential,
        )
    return _agents_client


def get_or_create_agent():
    global _agent
    if _agent is None:
        client = get_agents_client()
        functions = FunctionTool(functions=TOOL_DEFINITIONS)
        _agent = client.create_agent(
            model=MODEL_DEPLOYMENT,
            name="NetBridge Orchestrator",
            instructions=SYSTEM_PROMPT,
            tools=functions.definitions,
        )
    return _agent


# ──────────────────────────────────────────────
# Chat endpoint
# ──────────────────────────────────────────────
@app.post("/chat")
async def chat(request: Request):
    """Handle a chat message and return the orchestrator's response."""
    body = await request.json()
    user_message = body.get("message", body.get("content", ""))
    session_id = body.get("session_id")

    if not user_message:
        return JSONResponse({"error": "No message provided"}, status_code=400)

    client = get_agents_client()
    agent = get_or_create_agent()

    # Create or reuse thread
    if session_id:
        thread_id = session_id
    else:
        thread = client.threads.create()
        thread_id = thread.id

    # Add user message
    client.messages.create(
        thread_id=thread_id,
        role="user",
        content=user_message,
    )

    # Run the agent
    run = client.runs.create(thread_id=thread_id, agent_id=agent.id)

    # Poll for completion, handling tool calls
    while run.status in (
        RunStatus.QUEUED,
        RunStatus.IN_PROGRESS,
        RunStatus.REQUIRES_ACTION,
    ):
        await asyncio.sleep(0.5)

        if run.status == RunStatus.REQUIRES_ACTION:
            tool_calls = run.required_action.submit_tool_outputs.tool_calls
            tool_outputs = []

            for tool_call in tool_calls:
                fn_name = tool_call.function.name
                fn_args = json.loads(tool_call.function.arguments)

                if fn_name in TOOL_FUNCTIONS:
                    result = await TOOL_FUNCTIONS[fn_name](**fn_args)
                else:
                    result = f"Unknown tool: {fn_name}"

                tool_outputs.append(
                    ToolOutput(tool_call_id=tool_call.id, output=str(result))
                )

            run = client.runs.submit_tool_outputs(
                thread_id=thread_id,
                run_id=run.id,
                tool_outputs=tool_outputs,
            )
        else:
            run = client.runs.get(thread_id=thread_id, run_id=run.id)

    # Get the response
    if run.status == RunStatus.FAILED:
        return JSONResponse(
            {
                "error": f"Agent run failed: {run.last_error}",
                "session_id": thread_id,
            },
            status_code=500,
        )

    messages = client.messages.list(
        thread_id=thread_id,
        order=ListSortOrder.DESCENDING,
        limit=1,
    )

    response_text = ""
    for msg in messages:
        if msg.role == MessageRole.AGENT:
            for content_part in msg.content:
                if hasattr(content_part, "text"):
                    response_text = content_part.text.value
                    break
            break

    return JSONResponse(
        {
            "response": response_text,
            "session_id": thread_id,
        }
    )


@app.get("/health")
async def health():
    return {"status": "healthy", "agent": "NetBridge Analytics Orchestrator"}


# ──────────────────────────────────────────────
# Entrypoint
# ──────────────────────────────────────────────
# Serve the frontend as static files (must be after API routes)
_frontend_dir = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(_frontend_dir):
    app.mount("/", StaticFiles(directory=_frontend_dir, html=True), name="frontend")

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)
