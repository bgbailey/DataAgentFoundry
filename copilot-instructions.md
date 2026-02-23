# Copilot Instructions — DataAgentFoundry

## Intent: "start the demo" / "run the demo"

When the user says **"start the demo"** or **"run the demo"**, execute this exact workflow.

### Prerequisites

- Python virtual environment at `.venv/` with deps from `orchestrator/requirements.txt`
- Azure CLI logged in (`az login`) — the app uses your Azure CLI credential to authenticate with Fabric Data Agents
- `.env` file present in project root (contains Foundry endpoint, agent IDs)

### Startup steps

1. Kill any stale Python processes:
   - `Get-Process -Name python -ErrorAction SilentlyContinue | Stop-Process -Force`
2. Activate the virtual environment:
   - `& .venv/Scripts/Activate.ps1`
3. (Optional) Enable direct MCP path for speed (if the Fabric MCP server is installed):
   - `set USE_MCP_DIRECT=1`
   - `set FABRIC_MCP_CMD=["fabric-data-agent-mcp-server", "--workspace-id", "<workspaceId>", "--agent-id", "<agentId>"]`
4. Start the server (background):
   - `cd orchestrator; python main.py`
   - Server starts on `http://localhost:8000`
5. Verify health:
   - `curl.exe -s http://localhost:8000/health`
   - Expected: `{"status":"healthy","agent":"NetBridge Analytics Orchestrator"}`
5. Open the web UI:
   - Open `http://localhost:8000` in the browser
6. Run one smoke test:
   - `Invoke-RestMethod -Uri http://localhost:8000/chat -Method Post -ContentType 'application/json' -Body (@{ message = 'What is the total revenue?' } | ConvertTo-Json)`
7. Report: health status, smoke response summary, and whether reasoning trace appears.

### If Azure CLI token is expired

Run `az login` and re-authenticate before starting the server. The Fabric Data Agents require a delegated user credential (managed identity and service principals are not supported by Fabric Data Agents using semantic models).

## Architecture overview

- **Orchestrator agent** (gpt-5-mini) with FunctionTool — routes questions to sub-agents
- **Finance sub-agent** (gpt-4o) with FabricTool — queries Fabric Finance Data Agent (semantic model)
- **NetworkOps sub-agent** (gpt-4o) with FabricTool — queries Fabric NetworkOps Data Agent (SQL endpoint)
- gpt-5-mini cannot use `fabric_dataagent` tool type — only gpt-4o works for sub-agents

## Live demo prompts (recommended order)

1. Finance-oriented:
   - "What is the total revenue?"
2. Network-oriented:
   - "What was our average MTTR for P1 incidents in the West region?"
3. Cross-domain:
   - "Show me circuits that breached SLA and estimate total credit liability."
4. What-if:
   - "If we improve MTTR by 20%, what could be the impact on SLA credits?"

## Fallback behavior for degraded data-agent responses

If the response includes phrases like "technical issue", "couldn't retrieve", or "no data found":

- Continue the demo and emphasize orchestration + reasoning trace.
- Retry with tighter scope:
  - Add explicit time period (e.g., "last 90 days" or specific month)
  - Add region/customer filter
  - Ask for top 5 instead of top 10
- Talk track: "Routing and tool orchestration are working; this response reflects current source availability for that slice."

## Never do during demo

- Do not modify `.env`, agent IDs, or connection IDs.
- Do not rotate credentials automatically.
- Do not create new agents — reuse the existing ones (IDs in `.env`).
