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
3. Start the server (background):
   - `cd orchestrator; python main.py`
   - Server starts on `http://localhost:8000`
4. Verify health:
   - `curl.exe -s http://localhost:8000/health`
   - Expected: `{"status":"healthy","agent":"NetBridge Analytics Orchestrator","version":"4.0.0"}`
5. Open the web UI:
   - Open `http://localhost:8000` in the browser
6. Run one smoke test:
   - `Invoke-RestMethod -Uri http://localhost:8000/chat -Method Post -ContentType 'application/json' -Body (@{ message = 'How many P1 incidents do we have?' } | ConvertTo-Json)`
7. Report: health status, smoke response summary, and whether reasoning trace appears.

### Environment variables (optional)

- `ORCHESTRATOR_AGENT_ID` — reuse an existing orchestrator agent (created on first run if absent)

### If Azure CLI token is expired

Run `az login` and re-authenticate before starting the server. The Fabric Data Agents require a delegated user credential (managed identity and service principals are not supported by Fabric Data Agents using semantic models).

## Architecture overview (v4 — Foundry orchestration agent)

- **Local FastAPI server** serves frontend + proxies to a single Foundry orchestration agent
- **Orchestrator Agent** (gpt-4.1-mini + ConnectedAgentTool × 2) — the model itself builds execution plans, decomposes queries, calls sub-agents iteratively, correlates results, and synthesizes the final answer
- **Finance Sub-Agent** (gpt-4.1-mini + FabricTool) — queries the Finance semantic model (5 tables: Customers, Circuits, Invoices, SLA_Tiers, Credits)
- **NetworkOps Sub-Agent** (gpt-4.1-mini + FabricTool) — queries the NetworkOps SQL endpoint (5 tables: incidents, outages, circuit_telemetry, change_requests, regions)
- The orchestrator model handles: execution planning, query decomposition, multi-turn sub-agent calls, cross-domain correlation (via circuit_id/customer_id/incident_id), and consolidation
- No local classification or synthesis — the Foundry agent does all reasoning server-side

## Live demo prompts (recommended order)

1. Cross-domain — Root cause financial impact:
   - "Which root causes of network incidents are costing us the most in SLA credits? Show total credit amount, average MTTR, and affected customer count per root cause."
2. Cross-domain — Customer risk scorecard:
   - "Build a risk scorecard for our top 5 revenue customers: combine their financial exposure (outstanding AR, credits issued) with their network reliability (incident count, average MTTR, outage hours). Flag any needing executive attention."
3. Cross-domain — MTTR what-if savings:
   - "If we reduced average MTTR by 20%, estimate how many SLA breaches would have been prevented and the annual credit savings. Break down by SLA tier."
4. Cross-domain — Proactive telemetry risk:
   - "Identify circuits with degraded telemetry health (high latency or packet loss) that belong to Platinum or Gold SLA tier customers. What's the total MRR at risk and potential credit exposure?"
5. Network ops — P1 MTTR:
   - "For resolved P1-Critical incidents in the West region, what is the average MTTR? Show the top 5 slowest incidents."
6. Finance — Outstanding AR:
   - "Which customers have the highest outstanding AR over 90 days? Show amounts and days outstanding."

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
