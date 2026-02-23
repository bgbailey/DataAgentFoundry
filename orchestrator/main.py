"""
NetBridge Analytics — Orchestrator Agent
Main entry point: FastAPI server with Azure AI Agent SDK orchestration.
Exposes reasoning trace for demo visibility.
"""

import asyncio
import json
import os
import sys
import time
from typing import Optional

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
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

from tools import (
    TOOL_SET,
    TOOL_FUNCTIONS,
    set_request_user_bearer_token,
    reset_request_user_bearer_token,
)

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
PROJECT_ENDPOINT = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    or ""
)

MODEL_DEPLOYMENT = (
    os.environ.get("FOUNDRY_MODEL_DEPLOYMENT_NAME")
    or os.environ.get("AZURE_AI_MODEL_DEPLOYMENT_NAME")
    or os.environ.get("AZURE_OPENAI_DEPLOYMENT")
    or "gpt-5-mini"
)

ORCHESTRATOR_AGENT_ID = os.environ.get("ORCHESTRATOR_AGENT_ID", "")

SYSTEM_PROMPT = """You are the NetBridge Analytics Orchestrator — an AI assistant for a network services company. You coordinate between two specialized data agents to answer questions that may span finance and network operations.

## Your Capabilities
You have access to four tools:
1. **query_finance_agent_mcp** — MCP direct call to Fabric Finance Data Agent (fastest path; no LLM hop).
2. **query_network_ops_agent_mcp** — MCP direct call to Fabric NetworkOps Data Agent (fastest path; no LLM hop).
3. **query_finance_agent** — LLM sub-agent (gpt-4o) → Fabric Finance Data Agent (semantic model). Use as fallback.
4. **query_network_ops_agent** — LLM sub-agent (gpt-4o) → Fabric NetworkOps Data Agent (lakehouse/SQL). Use as fallback.

Prefer MCP tools first. If MCP fails, fall back to sub-agent tools automatically.

## Routing Rules
- **Finance-only questions** (revenue, invoices, credits, billing, contracts): Use query_finance_agent only.
- **Network ops-only questions** (incidents, outages, telemetry, MTTR, change requests): Use query_network_ops_agent only.
- **Cross-domain questions** (e.g., "SLA credits from outages", "revenue at risk from incidents"): Use BOTH tools, then synthesize.
- When calling tools, pass the user's question text verbatim unless a minimal clarification is required (e.g., explicit timeframe requested by user). Avoid unnecessary rewording.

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

# Warm-up sub-agents at startup to avoid cold start latency on first user call
# NOTE: on_event is deprecated; fine for our demo. Consider FastAPI lifespan for production.
@app.on_event("startup")
async def warm_up_agents():
    try:
        from tools import (
            query_finance_agent,
            query_network_ops_agent,
            query_finance_agent_mcp,
            query_network_ops_agent_mcp,
        )  # local import to avoid circulars
        async def _warm():
            # Use a neutral warm-up prompt that won't confuse later context
            # Warm both paths: MCP and sub-agent (in parallel). Guard MCP path in case it's not configured yet.
            tasks = []
            try:
                tasks.append(query_finance_agent("Warm-up: status check"))
                tasks.append(query_network_ops_agent("Warm-up: status check"))
            except Exception as exc:
                print(f"[main] sub-agent warm-up skipped: {exc}")
            try:
                tasks.append(query_finance_agent_mcp("Warm-up: status check"))
                tasks.append(query_network_ops_agent_mcp("Warm-up: status check"))
            except Exception as exc:
                print(f"[main] MCP warm-up skipped: {exc}")
            if tasks:
                await asyncio.gather(*tasks)
        asyncio.create_task(_warm())
        print("[main] Warm-up tasks scheduled for sub-agents")
    except Exception as exc:
        print(f"[main] Warm-up skipped due to: {exc}")

# ──────────────────────────────────────────────
# Agent SDK setup (lazy init)
# ──────────────────────────────────────────────
_agents_client = None
_agent = None


def _extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("authorization") or request.headers.get("Authorization")
    if not auth_header:
        return None
    parts = auth_header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    token = parts[1].strip()
    return token or None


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
        if ORCHESTRATOR_AGENT_ID:
            _agent = client.get_agent(agent_id=ORCHESTRATOR_AGENT_ID)
            # Update tools to match current code definitions
            _agent = client.update_agent(
                agent_id=_agent.id,
                model=MODEL_DEPLOYMENT,
                name="NetBridge Orchestrator",
                instructions=SYSTEM_PROMPT,
                tools=TOOL_SET.definitions,
            )
            print(f"[main] Reusing existing Orchestrator agent: {ORCHESTRATOR_AGENT_ID}")
        else:
            _agent = client.create_agent(
                model=MODEL_DEPLOYMENT,
                name="NetBridge Orchestrator",
                instructions=SYSTEM_PROMPT,
                tools=TOOL_SET.definitions,
            )
            print(f"[main] Created new Orchestrator agent: {_agent.id}")
    return _agent


# ──────────────────────────────────────────────
# Chat endpoint
# ──────────────────────────────────────────────
@app.post("/chat")
async def chat(request: Request):
    """Handle a chat message and return the orchestrator's response with reasoning trace."""
    body = await request.json()
    user_message = body.get("message", body.get("content", ""))
    session_id = body.get("session_id")

    if not user_message:
        return JSONResponse({"error": "No message provided"}, status_code=400)

    user_bearer_token = _extract_bearer_token(request)
    # Token is optional — sub-agents use FabricTool with server-side connection auth

    client = get_agents_client()
    agent = get_or_create_agent()
    request_token_state = set_request_user_bearer_token(user_bearer_token)

    try:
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

        # Run the agent — capture reasoning trace
        run = client.runs.create(thread_id=thread_id, agent_id=agent.id)
        reasoning_trace = []
        start_time = time.time()

        reasoning_trace.append({
            "step": "planning",
            "type": "orchestrator",
            "title": "Analyzing question intent",
            "detail": f"Routing: \"{user_message}\"",
            "timestamp": round(time.time() - start_time, 2),
        })

        tool_call_round = 0

        # Poll for completion, handling tool calls
        while run.status in (
            RunStatus.QUEUED,
            RunStatus.IN_PROGRESS,
            RunStatus.REQUIRES_ACTION,
        ):
            await asyncio.sleep(0.5)

            if run.status == RunStatus.REQUIRES_ACTION:
                tool_call_round += 1
                tool_calls = run.required_action.submit_tool_outputs.tool_calls
                tool_outputs = []

                # Record which agents are being called
                agent_names_called = []
                for tool_call in tool_calls:
                    fn_name = tool_call.function.name
                    fn_args = json.loads(tool_call.function.arguments)
                    agent_label = "Finance Data Agent" if "finance" in fn_name else "Network Ops Data Agent"
                    agent_names_called.append(agent_label)

                    reasoning_trace.append({
                        "step": f"tool_call_{tool_call_round}",
                        "type": "routing",
                        "title": f"Querying {agent_label}",
                        "detail": fn_args.get("question", str(fn_args)),
                        "agent": agent_label,
                        "tool": fn_name,
                        "timestamp": round(time.time() - start_time, 2),
                    })

                # Determine routing pattern
                if len(agent_names_called) == 2:
                    routing_label = "Cross-domain (both agents)"
                elif "Finance Agent" in agent_names_called:
                    routing_label = "Finance-only"
                else:
                    routing_label = "Network Ops-only"

                reasoning_trace.append({
                    "step": f"routing_decision_{tool_call_round}",
                    "type": "decision",
                    "title": f"Routing: {routing_label}",
                    "detail": f"Round {tool_call_round}: Sending sub-queries to {', '.join(agent_names_called)}",
                    "timestamp": round(time.time() - start_time, 2),
                })

                # Execute the tool calls
                for tool_call in tool_calls:
                    fn_name = tool_call.function.name
                    fn_args = json.loads(tool_call.function.arguments)
                    agent_label = "Finance Data Agent" if "finance" in fn_name else "Network Ops Data Agent"

                    call_start = time.time()
                    # Prefer MCP tools first if requested by env or prompt
                    prefer_mcp = bool(os.environ.get("USE_MCP_DIRECT", "0") == "1")
                    fn_key = fn_name
                    if prefer_mcp:
                        # Try MCP tool variant first if available
                        mcp_variant = f"{fn_name}_mcp" if not fn_name.endswith("_mcp") else fn_name
                        if mcp_variant in TOOL_FUNCTIONS:
                            fn_key = mcp_variant
                    if fn_key in TOOL_FUNCTIONS:
                        result = await TOOL_FUNCTIONS[fn_key](**fn_args)
                    else:
                        result = f"Unknown tool: {fn_name}"
                    call_duration = round(time.time() - call_start, 2)

                    # If MCP path failed, fallback to sub-agent path
                    try:
                        parsed_result = json.loads(str(result)) if isinstance(result, str) else result
                    except Exception:
                        parsed_result = None
                    if fn_key.endswith("_mcp") and parsed_result and parsed_result.get("status") == "failed":
                        subagent_key = fn_name  # original non-mcp name
                        if subagent_key in TOOL_FUNCTIONS:
                            call_start_fb = time.time()
                            result = await TOOL_FUNCTIONS[subagent_key](**fn_args)
                            call_duration = round(time.time() - call_start_fb, 2)
                            fn_key = subagent_key  # update for trace


                    # Allow sub-agent tools to return JSON envelopes (with question, latency, retries)
                    result_str = str(result)
                    parsed = None
                    parsed_detail = result_str
                    tool_prompt = fn_args.get("question", str(fn_args))
                    try:
                        parsed = json.loads(result_str)
                        parsed_detail = parsed.get("response_text") or parsed.get("response") or result_str
                        tool_prompt = parsed.get("question", tool_prompt)
                    except Exception:
                        parsed = None
                        parsed_detail = result_str

                    trace_preview = parsed_detail[:500] + "..." if len(str(parsed_detail)) > 500 else parsed_detail

                    # Log the exact prompt sent to the data agent
                    reasoning_trace.append({
                        "step": f"tool_request_{tool_call_round}",
                        "type": "tool_request",
                        "title": f"Query sent to {agent_label}",
                        "detail": tool_prompt,
                        "agent": agent_label,
                        "latency_seconds": call_duration,
                        "timestamp": round(time.time() - start_time, 2),
                    })

                    # Capture the data agent's raw response (truncated for UI)
                    debugging_info = parsed if isinstance(parsed, dict) else None
                    # Surface MCP vs sub-agent path in trace
                    if fn_key.endswith("_mcp"):
                        reasoning_trace.append({
                            "step": f"tool_path_{tool_call_round}",
                            "type": "tool_request",
                            "title": "Routing via MCP",
                            "detail": fn_key,
                            "timestamp": round(time.time() - start_time, 2),
                        })
                    else:
                        reasoning_trace.append({
                            "step": f"tool_path_{tool_call_round}",
                            "type": "tool_request",
                            "title": "Routing via sub-agent",
                            "detail": fn_key,
                            "timestamp": round(time.time() - start_time, 2),
                        })
                    reasoning_trace.append({
                        "step": f"tool_response_{tool_call_round}",
                        "type": "data_received",
                        "title": f"{agent_label} responded",
                        "detail": trace_preview,
                        "agent": agent_label,
                        "duration_seconds": call_duration,
                        "full_length": len(str(parsed_detail)),
                        "timestamp": round(time.time() - start_time, 2),
                        "debug": debugging_info,
                    })

                    # If we have poll_events, add a lightweight timeline entry for transparency
                    if debugging_info and debugging_info.get("poll_events"):
                        # Format poll events into a human-readable string to avoid `[object Object]` in UI
                        poll_events = debugging_info.get("poll_events", [])
                        formatted_events = []
                        for ev in poll_events:
                            ts = ev.get("ts", "?")
                            status = ev.get("status", "?")
                            formatted_events.append(f"{ts}s: {status}")
                        timeline_str = " | ".join(formatted_events)
                        reasoning_trace.append({
                            "step": f"tool_response_timeline_{tool_call_round}",
                            "type": "data_received",
                            "title": f"{agent_label} poll timeline",
                            "detail": timeline_str,
                            "agent": agent_label,
                            "timestamp": round(time.time() - start_time, 2),
                        })

                    # Surface MCP result raw if present
                    if debugging_info and debugging_info.get("tool_path") == "mcp":
                        reasoning_trace.append({
                            "step": f"tool_response_raw_{tool_call_round}",
                            "type": "data_received",
                            "title": f"{agent_label} MCP raw response",
                            "detail": json.dumps(debugging_info, default=str)[:2000],
                            "agent": agent_label,
                            "timestamp": round(time.time() - start_time, 2),
                        })

                    tool_outputs.append(
                        ToolOutput(tool_call_id=tool_call.id, output=result_str)
                    )

                run = client.runs.submit_tool_outputs(
                    thread_id=thread_id,
                    run_id=run.id,
                    tool_outputs=tool_outputs,
                )

                if len(agent_names_called) > 1:
                    reasoning_trace.append({
                        "step": f"synthesis_{tool_call_round}",
                        "type": "synthesis",
                        "title": "Synthesizing cross-domain answer",
                        "detail": "Correlating data from both agents using shared keys (customer_id, circuit_id) and applying reasoning",
                        "timestamp": round(time.time() - start_time, 2),
                    })
            else:
                run = client.runs.get(thread_id=thread_id, run_id=run.id)

        total_duration = round(time.time() - start_time, 2)

        # Get the response
        if run.status == RunStatus.FAILED:
            reasoning_trace.append({
                "step": "error",
                "type": "error",
                "title": "Agent run failed",
                "detail": str(run.last_error),
                "timestamp": total_duration,
            })
            return JSONResponse(
                {
                    "error": f"Agent run failed: {run.last_error}",
                    "session_id": thread_id,
                    "reasoning_trace": reasoning_trace,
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

        reasoning_trace.append({
            "step": "complete",
            "type": "complete",
            "title": "Response generated",
            "detail": f"Total processing time: {total_duration}s",
            "timestamp": total_duration,
        })

        return JSONResponse(
            {
                "response": response_text,
                "session_id": thread_id,
                "reasoning_trace": reasoning_trace,
                "metadata": {
                    "total_duration_seconds": total_duration,
                    "tool_call_rounds": tool_call_round,
                    "model": MODEL_DEPLOYMENT,
                },
            }
        )
    finally:
        reset_request_user_bearer_token(request_token_state)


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
    reload_enabled = os.environ.get("UVICORN_RELOAD", "false").lower() == "true"
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=reload_enabled)
