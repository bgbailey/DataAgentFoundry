# DataAgentFoundry

**AI Orchestrator Agent Demo** — routing questions across two Microsoft Fabric Data Agents via Azure AI Foundry.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    User Question                         │
│   "Which circuit outages caused SLA credit exposure?"   │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│              Orchestrator Agent (gpt-5-mini)             │
│   • Analyzes question intent                            │
│   • Routes to appropriate data agent(s) via FunctionTool│
│   • Synthesizes cross-domain answers                    │
│   • Performs advanced reasoning                         │
└─────────────────────────────────────────────────────────┘
              │                         │
              ▼                         ▼
┌──────────────────────┐  ┌──────────────────────┐
│  Finance Sub-Agent   │  │ NetworkOps Sub-Agent  │
│  (gpt-4o + FabricTool│  │ (gpt-4o + FabricTool) │
│                      │  │                      │
│  → Fabric Finance    │  │  → Fabric NetworkOps │
│    Data Agent        │  │    Data Agent         │
│  (Semantic Model)    │  │  (Lakehouse SQL)     │
│                      │  │                      │
│  • Revenue           │  │  • Incidents         │
│  • Invoices          │  │  • Outages           │
│  • SLA Credits       │  │  • Telemetry         │
│  • Contracts         │  │  • Change Requests   │
└──────────────────────┘  └──────────────────────┘
```

## Demo Scenario: "NetBridge Analytics"

A mid-size enterprise network services provider where finance and network ops teams need a single AI agent that can reason across both domains.

**Cross-domain questions the orchestrator handles:**
- *"Show me all circuits that breached their SLA last quarter and the total credit liability."*
- *"What's our top-10 revenue-at-risk customer list based on recurring outages?"*
- *"If we improved MTTR by 20%, how much would we save in SLA credits annually?"*

## Project Structure

```
├── data/                    # Synthetic data generation
│   ├── generate_data.py     # Data generator script
│   └── output/              # Generated CSVs
├── docs/                    # Demo script & reference docs
├── fabric/                  # Fabric workspace artifacts
│   ├── semantic-model/      # TMDL (finance model)
│   ├── lakehouse/           # SQL scripts & notebooks
│   └── data-agents/         # Agent configurations
├── orchestrator/            # FastAPI server + Agent SDK
│   ├── main.py              # Server, orchestrator agent, /chat endpoint
│   └── tools.py             # Sub-agent pattern with FabricTool
├── frontend/                # Web chat UI (served by FastAPI)
│   └── index.html           # Single-page chat with reasoning trace
└── infra/                   # Bicep templates (Foundry resources)
```

## Prerequisites

- Azure subscription with Contributor access
- Microsoft Fabric workspace (F8+ capacity)
- Python 3.10+ with virtual environment
- Azure CLI logged in (`az login`) — **required**: Fabric Data Agents need delegated user credentials
- `.env` file with Foundry endpoint and agent IDs (see below)

## Quick Start

### MCP (direct Fabric Data Agent) path
- Install MCP client dependency: `pip install mcp`
- Configure command (env var `FABRIC_MCP_CMD`) pointing to Fabric Data Agent MCP server. Example:
  ```powershell
  $env:FABRIC_MCP_CMD = '["fabric-data-agent-mcp-server", "--workspace-id", "<workspaceId>", "--agent-id", "<agentId>"]'
  ```
- Start orchestrator (see below). It will prefer MCP tools when `USE_MCP_DIRECT=1`.


```bash
# 1. Create and activate virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1  # Windows

# 2. Install dependencies
pip install -r orchestrator/requirements.txt

# 3. Start the server (serves API + frontend)
cd orchestrator
python main.py

# 4. Open http://localhost:8000 in browser
```

Or just tell Copilot: **"start the demo"** — see [copilot-instructions.md](copilot-instructions.md).

> 🔧 Speed tip: set `USE_MCP_DIRECT=1` to bypass gpt-4o sub-agent hops and call the Fabric Data Agent via MCP directly. Keep `query_*_agent` as fallback.

## Key Constraints

- **Fabric Data Agents** require delegated user identity (OBO). Managed identity and service principals are not supported for semantic model agents.
- **gpt-5-mini** cannot use the `fabric_dataagent` tool type. The orchestrator uses gpt-5-mini with FunctionTool; sub-agents use gpt-4o with FabricTool.
- The app runs locally where `DefaultAzureCredential` picks up the Azure CLI user credential.

## Environment Variables (`.env`)

```
FOUNDRY_PROJECT_ENDPOINT=https://...services.ai.azure.com/api/projects/...
AZURE_OPENAI_DEPLOYMENT=gpt-5-mini
ORCHESTRATOR_AGENT_ID=asst_...
FINANCE_SUB_AGENT_ID=asst_...
NETWORKOPS_SUB_AGENT_ID=asst_...
```

See [docs/demo-script.md](docs/demo-script.md) for the full demo walkthrough.
