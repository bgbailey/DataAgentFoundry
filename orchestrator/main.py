"""
NetBridge Analytics — Local Orchestrator
Main entry point: FastAPI server with local routing via Azure OpenAI (gpt-5-mini).

Architecture (local classification + direct agent calls):
  Local FastAPI Server
    ├── Azure OpenAI (gpt-5-mini)  → classify intent: finance / networkops / both
    ├── Finance Agent (gpt-4o + 1 FabricTool)  → Fabric Finance Data Agent
    ├── NetworkOps Agent (gpt-4o + 1 FabricTool) → Fabric NetworkOps Data Agent
    └── Azure OpenAI (gpt-5-mini)  → synthesize final response

No Foundry orchestrator agent.  Local Python handles routing.
Each Foundry agent has exactly ONE FabricTool — no routing ambiguity.
"""

import asyncio
import json
import os
import time

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from openai import AzureOpenAI
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from fabric_agents import FabricAgentCaller

# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
AZURE_OPENAI_ENDPOINT = os.environ.get("AZURE_OPENAI_ENDPOINT", "")
MODEL_DEPLOYMENT = os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")

# ──────────────────────────────────────────────
# Azure OpenAI client (gpt-5-mini for classification + synthesis)
# ──────────────────────────────────────────────
_openai_client = None


def get_openai_client() -> AzureOpenAI:
    global _openai_client
    if _openai_client is None:
        token_provider = get_bearer_token_provider(
            DefaultAzureCredential(),
            "https://cognitiveservices.azure.com/.default",
        )
        _openai_client = AzureOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            azure_ad_token_provider=token_provider,
            api_version="2025-01-01-preview",
        )
    return _openai_client


# ──────────────────────────────────────────────
# Fabric agent caller (lazy init)
# ──────────────────────────────────────────────
_fabric: FabricAgentCaller | None = None


def get_fabric() -> FabricAgentCaller:
    global _fabric
    if _fabric is None:
        _fabric = FabricAgentCaller()
    return _fabric


# ──────────────────────────────────────────────
# Intent classification
# ──────────────────────────────────────────────
CLASSIFY_SYSTEM = """Classify the question into one of three categories. Output ONLY the category word — nothing else.

finance — about money: revenue, invoices, billing, credits, customers, contracts, MRR, payment, pricing, accounts receivable, overdue
networkops — about network operations: incidents, outages, telemetry, MTTR, change requests, circuits, latency, packet loss, jitter, availability, regions, SLA, P1, P2, P3
both — spans BOTH finance AND networkops together

Output one word: finance OR networkops OR both"""


def classify_intent(question: str) -> str:
    """Use gpt-5-mini to classify the question. Returns 'finance', 'networkops', or 'both'."""
    client = get_openai_client()
    resp = client.chat.completions.create(
        model=MODEL_DEPLOYMENT,
        messages=[
            {"role": "system", "content": CLASSIFY_SYSTEM},
            {"role": "user", "content": question},
        ],
        max_completion_tokens=5000,
    )
    raw = (resp.choices[0].message.content or "").strip().lower()
    print(f"[classify] raw model output: {repr(raw)}")
    # Normalize
    if "both" in raw:
        return "both"
    if "network" in raw:
        return "networkops"
    return "finance"


# ──────────────────────────────────────────────
# Response synthesis
# ──────────────────────────────────────────────
SYNTHESIZE_SYSTEM = """You are the NetBridge Analytics assistant for a network services company.
You are given the user's question and data retrieved from one or two specialized data agents:
- Finance Data Agent: has customer, invoice, revenue, credit, and billing data.
- NetworkOps Data Agent: has incident, outage, telemetry, change request, and region data.

Your job: synthesize a clear, well-formatted answer using the provided data.

Guidelines:
- Cite specific numbers, dates, and metrics.
- Format monetary values as $X,XXX.XX.
- Use markdown tables for lists and rankings.
- If data is insufficient, say so and suggest what additional information would help.
- Be concise but thorough.
- Do NOT invent data — only use what the agents returned."""


def synthesize_response(question: str, agent_results: dict[str, str]) -> str:
    """Use gpt-5-mini to synthesize the final answer from agent data."""
    client = get_openai_client()

    # Build data context
    data_parts = []
    for agent_name, data in agent_results.items():
        data_parts.append(f"### Data from {agent_name}:\n{data}")
    data_context = "\n\n".join(data_parts)

    resp = client.chat.completions.create(
        model=MODEL_DEPLOYMENT,
        messages=[
            {"role": "system", "content": SYNTHESIZE_SYSTEM},
            {"role": "user", "content": f"Question: {question}\n\n{data_context}"},
        ],

    )
    return resp.choices[0].message.content


# ──────────────────────────────────────────────
# FastAPI app
# ──────────────────────────────────────────────
app = FastAPI(
    title="NetBridge Analytics Orchestrator",
    description="Local orchestrator: gpt-5-mini classification → Fabric Data Agents → synthesis",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ──────────────────────────────────────────────
# Chat endpoint
# ──────────────────────────────────────────────
@app.post("/chat")
async def chat(request: Request):
    """Handle a chat message:
    1. Classify intent (gpt-5-mini) → finance / networkops / both
    2. Call the appropriate Fabric Data Agent(s)
    3. Synthesize response (gpt-5-mini)
    4. Return with reasoning trace
    """
    body = await request.json()
    user_message = body.get("message", body.get("content", ""))

    if not user_message:
        return JSONResponse({"error": "No message provided"}, status_code=400)

    fabric = get_fabric()
    reasoning_trace = []
    start_time = time.time()

    # ── Step 1: Classify ──
    intent = classify_intent(user_message)
    classify_time = round(time.time() - start_time, 2)
    print(f"[chat] Classified as: {intent} ({classify_time}s)")

    reasoning_trace.append({
        "step": "classify",
        "type": "orchestrator",
        "title": f"Classified as: {intent}",
        "detail": f"gpt-5-mini classified \"{user_message}\" → {intent}",
        "timestamp": classify_time,
    })

    # ── Step 2: Call agent(s) ──
    agent_results: dict[str, str] = {}
    agents_to_call = []

    if intent in ("finance", "both"):
        agents_to_call.append(("Finance Data Agent", fabric.query_finance))
    if intent in ("networkops", "both"):
        agents_to_call.append(("NetworkOps Data Agent", fabric.query_networkops))

    # Call agents in parallel if both
    if len(agents_to_call) == 2:
        results = await asyncio.gather(
            agents_to_call[0][1](user_message),
            agents_to_call[1][1](user_message),
        )
        for (name, _), result in zip(agents_to_call, results):
            agent_results[name] = result["text"]
            reasoning_trace.append({
                "step": f"query_{name.lower().replace(' ', '_')}",
                "type": "routing",
                "title": f"Queried {name}",
                "detail": result["text"][:5000] if result["text"] else "(no data)",
                "agent": name,
                "status": result["status"],
                "duration": result["duration_seconds"],
                "timestamp": round(time.time() - start_time, 2),
            })
            print(f"[chat] {name}: {result['status']} ({result['duration_seconds']}s)")
    elif len(agents_to_call) == 1:
        name, fn = agents_to_call[0]
        result = await fn(user_message)
        agent_results[name] = result["text"]
        reasoning_trace.append({
            "step": f"query_{name.lower().replace(' ', '_')}",
            "type": "routing",
            "title": f"Queried {name}",
            "detail": result["text"][:5000] if result["text"] else "(no data)",
            "agent": name,
            "status": result["status"],
            "duration": result["duration_seconds"],
            "timestamp": round(time.time() - start_time, 2),
        })
        print(f"[chat] {name}: {result['status']} ({result['duration_seconds']}s)")

    # ── Step 3: Synthesize ──
    synth_start = time.time()
    response_text = synthesize_response(user_message, agent_results)
    synth_time = round(time.time() - synth_start, 2)

    total_duration = round(time.time() - start_time, 2)
    print(f"[chat] Synthesis: {synth_time}s, Total: {total_duration}s")

    reasoning_trace.append({
        "step": "synthesize",
        "type": "orchestrator",
        "title": "Synthesized response",
        "detail": f"gpt-5-mini synthesized from {len(agent_results)} agent(s) ({synth_time}s)",
        "timestamp": round(time.time() - start_time, 2),
    })

    reasoning_trace.append({
        "step": "complete",
        "type": "complete",
        "title": "Response generated",
        "detail": f"Total: {total_duration}s | Classify: {classify_time}s | Agents: {len(agent_results)} | Synth: {synth_time}s",
        "timestamp": total_duration,
    })

    return JSONResponse(
        {
            "response": response_text,
            "reasoning_trace": reasoning_trace,
            "metadata": {
                "total_duration_seconds": total_duration,
                "classify_time": classify_time,
                "synthesis_time": synth_time,
                "intent": intent,
                "agents_called": list(agent_results.keys()),
                "model": MODEL_DEPLOYMENT,
            },
        }
    )


@app.get("/health")
async def health():
    return {"status": "healthy", "agent": "NetBridge Analytics Orchestrator", "version": "3.0.0"}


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
