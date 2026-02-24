"""
NetBridge Analytics — Orchestrator
Main entry point: FastAPI server using Foundry orchestration agent.

Architecture (Foundry-native orchestration via ConnectedAgentTool):
  Local FastAPI Server
    └── Orchestrator Agent (gpt-4.1-mini + ConnectedAgentTool)
          ├── Finance Sub-Agent   (gpt-4.1-mini + FabricTool → Semantic Model)
          └── NetworkOps Sub-Agent (gpt-4.1-mini + FabricTool → SQL Endpoint)

The orchestrator model itself:
  1. Builds an execution plan for each question
  2. Decomposes cross-domain queries into targeted sub-queries
  3. Calls sub-agents via ConnectedAgentTool (server-side, multi-turn)
  4. Correlates results using shared keys (circuit_id, customer_id)
  5. Synthesizes a consolidated answer with reasoning
"""

import asyncio
import json
import os
import time

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from orchestration_agent import OrchestratorAgent

# ──────────────────────────────────────────────
# Orchestrator agent (lazy init)
# ──────────────────────────────────────────────
_orchestrator: OrchestratorAgent | None = None


def get_orchestrator() -> OrchestratorAgent:
    global _orchestrator
    if _orchestrator is None:
        _orchestrator = OrchestratorAgent()
    return _orchestrator


# ──────────────────────────────────────────────
# FastAPI app
# ──────────────────────────────────────────────
app = FastAPI(
    title="NetBridge Analytics Orchestrator",
    description="Foundry-native orchestrator: ConnectedAgentTool → execution planning → sub-agent calls → consolidation",
    version="4.0.0",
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
    """Handle a chat message via Foundry orchestration agent.

    The orchestrator model:
    1. Analyses the question and builds an execution plan
    2. Decomposes cross-domain queries into targeted sub-queries
    3. Calls sub-agents via ConnectedAgentTool (multi-turn, server-side)
    4. Correlates results using shared keys (circuit_id, customer_id)
    5. Synthesizes a consolidated answer
    """
    body = await request.json()
    user_message = body.get("message", body.get("content", ""))

    if not user_message:
        return JSONResponse({"error": "No message provided"}, status_code=400)

    orchestrator = get_orchestrator()
    result = await orchestrator.ask(user_message)

    return JSONResponse(result)


@app.get("/health")
async def health():
    return {"status": "healthy", "agent": "NetBridge Analytics Orchestrator", "version": "4.0.0"}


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
