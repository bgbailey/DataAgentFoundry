# Copilot Instructions — DataAgentFoundry

## Intent: "run the demo"

When the user says **"run the demo"**, execute this exact workflow.

1. Redeploy orchestrator to VM:
   - `pwsh -File scripts/redeploy_orchestrator_vm.ps1`
2. Verify public health:
   - `curl.exe --noproxy "*" -sS -i http://172.182.228.151:8000/health`
3. Verify UI availability:
   - open `http://172.182.228.151:8000`
4. Run one smoke chat request:
   - `Invoke-RestMethod -Uri http://172.182.228.151:8000/chat -Method Post -ContentType 'application/json' -Body (@{ message = 'What is the total revenue?' } | ConvertTo-Json)`
5. Report:
   - Demo URL, health status, smoke response summary, and whether reasoning trace appears.

## Runtime rules

- Prefer VM-hosted demo path over local `python orchestrator/main.py`.
- Local env can differ from VM (`azure-ai-agents` mismatch), so local failures are non-blocking for live demo.
- If public URL fails, check subnet NSG rule `AllowPort8000` on `dagentfndry-vnet-default-nsg-westus3`.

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
- Provide this talk track:
  - "Routing and tool orchestration are working; this response reflects current source availability/coverage for that slice."

## Never do during "run the demo"

- Do not modify production configs/resources unless health is down.
- Do not rotate credentials or alter `.env` automatically.
- Do not spend time on local-only startup issues before validating VM demo URL.
