# DataAgentFoundry

**AI Orchestrator Agent Demo** — routing questions across two Microsoft Fabric Data Agents via Azure AI Foundry using ConnectedAgentTool.

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                    User Question                         │
│   "Which root causes cost us the most in SLA credits?"  │
└─────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────┐
│       Orchestrator Agent (gpt-4.1-mini)                  │
│   • Builds execution plan per question                  │
│   • Decomposes cross-domain queries                     │
│   • Calls sub-agents via ConnectedAgentTool             │
│   • Correlates results across domains                   │
│   • Synthesizes consolidated answer with reasoning      │
└─────────────────────────────────────────────────────────┘
              │                         │
              ▼                         ▼
┌──────────────────────┐  ┌──────────────────────┐
│  Finance Sub-Agent   │  │ NetworkOps Sub-Agent  │
│  (gpt-4.1-mini +     │  │ (gpt-4.1-mini +       │
│   FabricTool)        │  │  FabricTool)          │
│                      │  │                      │
│  → Fabric Finance    │  │  → Fabric NetworkOps │
│    Data Agent        │  │    Data Agent         │
│  (Semantic Model)    │  │  (Lakehouse SQL)     │
│                      │  │                      │
│  • Customers (200)   │  │  • Incidents (3000)  │
│  • Circuits (1500)   │  │  • Outages (800)     │
│  • Invoices (5000)   │  │  • Telemetry (10000) │
│  • SLA Tiers (5)     │  │  • Change Reqs (600) │
│  • Credits (463)     │  │  • Regions (8)       │
└──────────────────────┘  └──────────────────────┘
```

## Demo Scenario: "NetBridge Analytics"

A mid-size enterprise network services provider where finance and network ops teams need a single AI agent that can reason across both domains.

**Cross-domain questions the orchestrator handles:**
- *"Which root causes of network incidents are costing us the most in SLA credits?"*
- *"Build a risk scorecard for our top 5 revenue customers combining financial exposure with network reliability."*
- *"If we reduced average MTTR by 20%, estimate how many SLA breaches would have been prevented and the annual credit savings."*
- *"Identify circuits with degraded telemetry health that belong to Platinum or Gold SLA tier customers. What's the total MRR at risk?"*

## Project Structure

```
├── data/                         # Synthetic data generation
│   ├── generate_data.py          # Data generator script (SEED=42)
│   └── output/                   # Generated CSVs
├── docs/                         # Demo script & reference docs
│   ├── demo-script.md            # Full demo walkthrough
│   └── FABRIC_ENDPOINTS.md       # Fabric endpoint IDs & validation
├── fabric/                       # Fabric workspace artifacts
│   ├── semantic-model/           # TMDL (finance model)
│   ├── lakehouse/                # SQL scripts & notebooks
│   └── data-agents/              # Agent configurations & instructions
├── orchestrator/                  # FastAPI server + Agent SDK
│   ├── main.py                   # FastAPI server, /chat & /health endpoints
│   ├── orchestration_agent.py    # OrchestratorAgent class (ConnectedAgentTool)
│   └── requirements.txt          # Python dependencies
├── frontend/                      # Web chat UI (served by FastAPI)
│   └── index.html                # Single-page chat with reasoning trace
├── scripts/                       # Test & utility scripts
│   ├── test_demo_queries.py      # Run all 6 demo queries with timing
│   ├── test_harness.py           # 12-test validation suite
│   └── create_semantic_model.py  # Fabric semantic model setup
└── infra/                         # Bicep templates (Foundry resources)
```

## Prerequisites

- Azure subscription with Contributor access
- Microsoft Fabric workspace (F8+ capacity)
- Python 3.10+ with virtual environment
- Azure CLI logged in (`az login`) — **required**: Fabric Data Agents need delegated user credentials
- `.env` file with Foundry endpoint and agent IDs (see below)

## Quick Start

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

## Key Constraints

- **Fabric Data Agents** require delegated user identity (OBO). Managed identity and service principals are not supported for semantic model agents.
- The orchestrator uses **gpt-4.1-mini** with ConnectedAgentTool; sub-agents use **gpt-4.1-mini** with FabricTool.
- The app runs locally where `DefaultAzureCredential` picks up the Azure CLI user credential.

## Environment Variables (`.env`)

```
FOUNDRY_PROJECT_ENDPOINT=https://...services.ai.azure.com/api/projects/...
ORCHESTRATOR_AGENT_ID=asst_...
FINANCE_SUB_AGENT_ID=asst_...
NETWORKOPS_SUB_AGENT_ID=asst_...
```

See [docs/demo-script.md](docs/demo-script.md) for the full demo walkthrough.
