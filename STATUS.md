# DataAgentFoundry — Current Status & Continuation Guide

> **Last updated:** 2026-02-22 (evening)
> **Goal:** Run the NetBridge Analytics demo in a web browser from local PC.
> **Status:** WORKING DEMO URL — `http://172.182.228.151:8000` is reachable and `/chat` returns orchestrated responses.

---

## Latest Recovery Update (2026-02-22)

### What was fixed

1. **FabricTool workspace connection path support** in `orchestrator/tools.py`
  - Default connection path now uses:
    `/subscriptions/.../resourceGroups/.../providers/Microsoft.MachineLearningServices/workspaces/<project>/connections/<name>`
  - Added a safe client-side SDK validator patch so workspace-format IDs pass when SDK regex is stale.
  - Kept fallback path mode (`FABRIC_CONNECTION_PATH_MODE=accounts`) for compatibility testing.

2. **Server runtime stability** in `orchestrator/main.py`
  - Replaced hard-coded `reload=True` with opt-in `UVICORN_RELOAD=true`.
  - This removed watch/reload instability on the VM runtime path.

3. **Public endpoint accessibility**
  - Root cause: NIC NSG allowed port 8000, but subnet NSG (`dagentfndry-vnet-default-nsg-westus3`) still had default inbound deny.
  - Added subnet NSG inbound rule `AllowPort8000` (TCP/8000, source `Internet`, priority 200).
  - Result: public health and UI are reachable.

### Validation results

- VM local health: `http://localhost:8000/health` → healthy
- Public health: `http://172.182.228.151:8000/health` → HTTP 200
- Public UI: `http://172.182.228.151:8000/` → HTTP 200 (frontend loads)
- Public chat: `POST /chat` returns orchestrator response + reasoning trace

### Remaining caveat

- **Local Windows dev venv** currently has `azure-ai-agents==1.1.0` and does not expose `FabricTool`.
- **VM venv** has `azure-ai-agents==1.2.0b6` and runs the demo correctly.
- If local execution is needed, align local package versions with VM.

---

## Architecture

```
Local PC (browser) ──HTTP──▶ VM:8000 (FastAPI) ──Private Endpoint──▶ Azure AI Agent Service
                                                                           │
                                                         ┌────────────────┤
                                                         ▼                ▼
                                                   Finance Sub-Agent   NetworkOps Sub-Agent
                                                   (FabricTool)        (FabricTool)
                                                         │                │
                                                         ▼                ▼
                                                   Fabric Data Agent   Fabric Data Agent
                                                   (Semantic Model)   (Lakehouse SQL)
```

The orchestrator agent uses `FunctionTool` to expose `query_finance_agent` and `query_network_ops_agent`. Each function creates a sub-agent with a single `FabricTool` (SDK limitation: one Fabric data-agent per AI agent). The sub-agent runs server-side (no REQUIRES_ACTION loop needed for FabricTool).

---

## What Works ✅

| Component | Status | Details |
|-----------|--------|---------|
| Azure Infrastructure | ✅ Deployed | RG `rg-dataagentfoundry-demo` in `westus3` |
| AI Hub + Project | ✅ Running | Hub: `dagentfndry-hub-x2yibw`, Project: `dagentfndry-proj` |
| Azure OpenAI | ✅ Running | `dagentfndry-aoai-x2yibw`, deployment: `gpt-4o` |
| VM + Private Endpoint | ✅ Running | `dagentfndry-vm` (Ubuntu 22.04, Standard_B2s), public IP: `172.182.228.151` |
| DNS Resolution | ✅ Working | `*.api.azureml.ms` resolves to `10.0.2.4` (PE IP) via private DNS zone |
| FastAPI Server | ✅ Running | Port 8000, health endpoint returns OK |
| Orchestrator Agent Creation | ✅ Working | Creates agent with `FunctionTool`, AOAI connection works |
| Frontend | ✅ Deployed | `frontend/index.html` served at `/` |
| Fabric Data Agents | ✅ Published | Finance + NetworkOps agents in Fabric workspace |
| Fabric Workspace Data | ✅ Loaded | Semantic model + Lakehouse tables with synthetic data |
| AI Project Connections | ✅ Created | `fabric-finance-agent` and `fabric-networkops-agent` connections exist |
| RBAC | ✅ Configured | VM MI → AI Developer on Hub+Project; Project MI → Cog Services OpenAI Contributor |

## Previously Blocked (Now Mitigated) ⚠️

### Historical blocker: FabricTool Connection ID Format Mismatch

The `FabricTool` class in `azure-ai-agents` SDK validates connection IDs against a regex that requires the `accounts/<hub>/projects/<project>` ARM path format. But the actual connections exist under the `workspaces/<project>` ARM path.

**SDK validation regex** (in `azure.ai.agents.models._patch._is_valid_connection_id`):
```
^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/[^/]+/accounts/[^/]+/projects/[^/]+/connections/[^/]+$
```

**Actual connection IDs** (from ARM API):
```
/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.MachineLearningServices/workspaces/dagentfndry-proj/connections/fabric-finance-agent
```

**What the SDK expects:**
```
/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.MachineLearningServices/accounts/dagentfndry-hub-x2yibw/projects/dagentfndry-proj/connections/fabric-finance-agent
```

**What happened when we used the `accounts/projects` format:** SDK validation passed, but the agent service returned: `"Connection id .../accounts/dagentfndry-hub-x2yibw/projects/dagentfndry-proj/connections/fabric-finance-agent was not found in the list of the provided connections."`

**What happened when we checked if `accounts` exists as an ARM resource type:** `az provider show --namespace Microsoft.MachineLearningServices` does NOT list any `accounts` resource type. This ARM namespace doesn't exist yet.

**Official docs** (https://learn.microsoft.com/en-us/fabric/data-science/data-agent-foundry, updated 2026-02-20) show the `workspaces/` format in their code sample:
```python
# Your connection ID is in the format /subscriptions/<sub>/resourceGroups/<rg>/providers/Microsoft.MachineLearningServices/workspaces/<project>/connections/<name>
conn_id = "your-connection-id"
```

### Secondary Issue: Connection Category

The connections were created as `CustomKeys` category (with workspace-id and artifact-id as custom key metadata). The official docs say connections should be created through the Foundry portal UI which creates them with category `MicrosoftFabric`. This category difference may matter to the agent service when it tries to resolve the connection.

---

## Potential Solutions (Not Yet Attempted)

### Option A: Monkey-patch the SDK validation (Quick fix)
Patch `_is_valid_connection_id` to also accept `workspaces/` format, then use the actual ARM connection ID. This bypasses the client-side validation but the server may still reject if it expects the `accounts/projects/` path.

```python
import azure.ai.agents.models._patch as _patch
import re
_original = _patch._is_valid_connection_id
def _patched(connection_id):
    pattern = r"^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/[^/]+/workspaces/[^/]+/connections/[^/]+$"
    if re.match(pattern, connection_id):
        return True
    return _original(connection_id)
_patch._is_valid_connection_id = _patched
```

### Option B: Recreate connections via Foundry Portal UI
The docs say to create the connection through the Foundry portal: Navigate to the project → Connected Resources → New Connection → Microsoft Fabric. This creates the connection with proper `MicrosoftFabric` category and may use the `accounts/projects/` path internally. **This requires the portal to be accessible** — the project has `publicNetworkAccess: Disabled`, so the portal may not work without VPN/Bastion. The VM could potentially access it if the portal uses the same private endpoint.

### Option C: Use `AIProjectClient.connections` to create connections
The `azure-ai-projects` SDK v2.0.0b3 has a `connections` module. We could delete and recreate the connections using that SDK, which might create them in the correct format. Need to find the right API to create a `MicrosoftFabric` category connection with workspace-id and artifact-id.

### Option D: Use REST API with `accounts/projects` path
Create the connections directly via ARM REST API using the `accounts/projects` path format. This may work if the Azure backend aliases `accounts/projects` to `workspaces` internally.

### Option E: Use a different SDK version
The docs say "Use the latest beta or preview version of the Azure AI Agents Python SDK" and link to `azure-ai-agents==1.1.0b3`. Perhaps an older beta had different validation. Or a newer version (post-1.2.0b6) may fix the regex.

### Option F: Skip FabricTool, use direct Fabric REST API
Abandon `FabricTool` and instead use `FunctionTool` with custom functions that call the Fabric Data Agent REST API directly (the `/ai/chat` endpoint documented in `docs/FABRIC_ENDPOINTS.md`). This was the original approach but returned 404s — may need the correct API path.

---

## Resource Inventory

### Azure Resources (RG: `rg-dataagentfoundry-demo`, westus3)

| Resource | Name | Key Details |
|----------|------|-------------|
| AI Hub | `dagentfndry-hub-x2yibw` | publicNetworkAccess: **Disabled** |
| AI Project | `dagentfndry-proj` | Workspace GUID: `27660196-8aeb-42ea-8c08-9fa717a3cde9` |
| Azure OpenAI | `dagentfndry-aoai-x2yibw` | Deployment: `gpt-4o` |
| Key Vault | `dagentfndry-kv-x2yibw` | |
| Storage | `dagentfndrystx2yibw` | |
| VM | `dagentfndry-vm` | Ubuntu 22.04, Standard_B2s, user: `azureuser` |
| Public IP | `172.182.228.151` | NSG allows inbound 8000, 22 |
| VNet | `dagentfndry-vnet` | `10.0.0.0/16` |
| Private Endpoint | `dagentfndry-hub-pe` | IP: `10.0.2.4`, targets AI Hub |
| Private DNS Zone | `privatelink.api.azureml.ms` | Linked to VNet |

### Fabric Resources (Tenant: `d4b934bb-c868-4c34-b03a-68236fb65aed`)

| Resource | ID | Type |
|----------|----|------|
| Workspace | `c234c31f-f732-4875-93aa-25adfc70f703` | Fabric Workspace |
| Finance Data Agent | `1e604743-65fb-40ab-9d9a-71604d6aebd8` | DataAgent (Semantic Model backed) |
| NetworkOps Data Agent | `fefe4fc9-9ec5-4dd0-98c1-7e0110dd09e4` | DataAgent (Lakehouse SQL backed) |
| Finance SQL Endpoint | `dea63b47-f9bb-49b8-8d8c-ffa32cc1aa76` | SQL Analytics Endpoint |
| NetworkOps SQL Endpoint | `6ff3f2b8-8212-48fa-b2a4-eb0bce90fc4c` | SQL Analytics Endpoint |

### AI Project Connections (ARM path: `workspaces/dagentfndry-proj/connections/`)

| Name | Category | Auth Type |
|------|----------|-----------|
| `aoai-connection` | AzureOpenAI | AAD |
| `fabric-finance-agent` | CustomKeys | CustomKeys |
| `fabric-networkops-agent` | CustomKeys | CustomKeys |

The fabric connections were created via `az ml connection create` with custom keys containing `workspace-id` and `artifact-id` metadata. They have category `CustomKeys` instead of `MicrosoftFabric`.

### Identities & RBAC

| Identity | Principal ID | Roles |
|----------|-------------|-------|
| VM Managed Identity | `c5af46a1-20cb-4535-b1cb-5f8f01bf370b` | AI Developer on Hub + Project, Fabric workspace Contributor |
| Project Managed Identity | `771b67c0-245d-4664-bec5-073f0b19c335` | Cognitive Services OpenAI Contributor on AOAI |
| Hub Managed Identity | `fd6f0bc4-b6dc-4b4a-bcd9-a7451e6b3d10` | |

### VM Runtime Environment

| Package | Version |
|---------|---------|
| `azure-ai-agents` | 1.2.0b6 |
| `azure-ai-projects` | 2.0.0b3 |
| `fastapi` | 0.131.0 |
| `uvicorn` | 0.41.0 |
| Python | 3.11 |

### Key File Locations on VM

```
/home/azureuser/DataAgentFoundry/
├── .env                    # Environment variables
├── orchestrator/
│   ├── main.py             # FastAPI server (332 lines)
│   ├── tools.py            # FabricTool sub-agent definitions (223 lines)
│   └── fabric_client.py    # Old REST client (unused, can delete)
├── frontend/
│   └── index.html          # Chat UI
└── .venv/                  # Python virtual environment
```

### .env on VM

```
AZURE_SUBSCRIPTION_ID=9ba9479b-92b5-45ef-b650-2fe80964990f
AZURE_RESOURCE_GROUP=rg-dataagentfoundry-demo
AZURE_AI_HUB_NAME=dagentfndry-hub-x2yibw
AZURE_AI_PROJECT_NAME=dagentfndry-proj
AZURE_AI_AGENTS_ENDPOINT=https://27660196-8aeb-42ea-8c08-9fa717a3cde9.workspace.westus3.api.azureml.ms/agents/v1.0/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo/providers/Microsoft.MachineLearningServices/workspaces/dagentfndry-proj
AZURE_OPENAI_ENDPOINT=https://dagentfndry-aoai-x2yibw.openai.azure.com/
AZURE_OPENAI_DEPLOYMENT=gpt-4o
FABRIC_WORKSPACE_ID=c234c31f-f732-4875-93aa-25adfc70f703
FABRIC_FINANCE_AGENT_ID=1e604743-65fb-40ab-9d9a-71604d6aebd8
FABRIC_NETWORKOPS_AGENT_ID=fefe4fc9-9ec5-4dd0-98c1-7e0110dd09e4
FABRIC_TENANT_ID=d4b934bb-c868-4c34-b03a-68236fb65aed
```

---

## Deployment Commands

### Deploy code to VM
```bash
# From local machine (PowerShell)
scp -r orchestrator/ azureuser@172.182.228.151:/home/azureuser/DataAgentFoundry/orchestrator/
```

### Restart server on VM
```bash
az vm run-command invoke -g rg-dataagentfoundry-demo -n dagentfndry-vm \
  --command-id RunShellScript \
  --scripts "cd /home/azureuser/DataAgentFoundry && pkill -f 'python.*main.py' || true && sleep 2 && . .venv/bin/activate && cd orchestrator && nohup python main.py > /tmp/server.log 2>&1 &"
```

### Check server logs
```bash
az vm run-command invoke -g rg-dataagentfoundry-demo -n dagentfndry-vm \
  --command-id RunShellScript \
  --scripts "tail -50 /tmp/server.log" \
  --query "value[0].message" -o tsv
```

### Test health
```bash
az vm run-command invoke -g rg-dataagentfoundry-demo -n dagentfndry-vm \
  --command-id RunShellScript \
  --scripts "curl -s http://localhost:8000/health" \
  --query "value[0].message" -o tsv
```

### Test chat
```bash
az vm run-command invoke -g rg-dataagentfoundry-demo -n dagentfndry-vm \
  --command-id RunShellScript \
  --scripts "curl -s -X POST http://localhost:8000/chat -H 'Content-Type: application/json' -d '{\"message\": \"What is the total revenue?\"}'" \
  --query "value[0].message" -o tsv
```

---

## Policy Constraints

- **Public network access is DISABLED** on AI Hub/Project (tenant policy: `Microsoft.MachineLearningServices.PublicNetworkAccess`). All Agent SDK calls must route through the private endpoint on the VNet.
- The VM is the only compute that can reach the Agent Service endpoint.
- The frontend is accessible at `http://172.182.228.151:8000` from local browser — this is the intended demo URL.
- `scp` and `az vm run-command` are how we deploy/manage code on the VM.

---

## SDK Source Code Reference

The FabricTool validation chain (all in `azure.ai.agents.models._patch`):

1. `FabricTool(connection_id=...)` → `ConnectionTool.__init__` → calls `_is_valid_connection_id()`
2. `_is_valid_connection_id()` → regex: `^/subscriptions/[^/]+/resourceGroups/[^/]+/providers/[^/]+/accounts/[^/]+/projects/[^/]+/connections/[^/]+$`
3. `FabricTool.definitions` → returns `[MicrosoftFabricToolDefinition(fabric_dataagent=FabricDataAgentToolParameters(connection_list=self.connection_ids))]`
4. `self.connection_ids` is `[ToolConnection(connection_id=conn_id)]`
5. The connection_id is serialized as-is into the JSON body sent to `POST /assistants`

The validation is CLIENT-SIDE ONLY. The server receives whatever passes validation. The `accounts/projects` path passed validation but the server said "connection not found" — meaning the server looks up connections at the `workspaces/` path, NOT the `accounts/projects/` path.

**Conclusion:** The SDK regex is wrong. The server expects `workspaces/` format. We need to bypass the client-side validation and use the `workspaces/` format connection ID. Option A (monkey-patch) is the most direct fix.

Additionally, the connection category may need to be `MicrosoftFabric` (not `CustomKeys`) for the agent service to recognize it as a Fabric connection. This may require recreating the connections via the Foundry portal or finding the correct ARM API body format.
