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
│              Orchestrator Agent (Foundry)                │
│   • Analyzes question intent                            │
│   • Routes to appropriate data agent(s)                 │
│   • Synthesizes cross-domain answers                    │
│   • Performs advanced reasoning                         │
└─────────────────────────────────────────────────────────┘
              │                         │
              ▼                         ▼
┌──────────────────────┐  ┌──────────────────────┐
│   Finance Agent      │  │  Network Ops Agent   │
│   (Semantic Model)   │  │  (Lakehouse SQL)     │
│                      │  │                      │
│  • Invoices          │  │  • Incidents         │
│  • Contracts         │  │  • Outages           │
│  • SLA Credits       │  │  • Telemetry         │
│  • Revenue           │  │  • Change Requests   │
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
├── fabric/                  # Fabric workspace artifacts
│   ├── semantic-model/      # PBIP/TMDL (finance model)
│   ├── lakehouse/           # SQL scripts & notebooks
│   └── data-agents/         # Agent configurations
├── orchestrator/            # Python Agent Framework code
├── frontend/                # Web chat UI
├── infra/                   # Bicep/azd templates
└── scripts/                 # Build/deploy automation
```

## Prerequisites

- Azure subscription with Contributor + RBAC access
- Microsoft Fabric workspace (F8+ capacity)
- Python 3.10+
- Azure Developer CLI (`azd`)
- VS Code with GitHub Copilot + Power BI Modeling MCP extension

## Quick Start

```bash
# 1. Generate synthetic data
python data/generate_data.py

# 1b. Install orchestrator dependencies (pinned to VM-working versions)
python -m pip install -r orchestrator/requirements.txt

# 2. Deploy Azure infrastructure
azd up

# 3. Run orchestrator locally
cd orchestrator && python main.py

# 4. Launch frontend
cd frontend && npm start
```

## VM Redeploy (One Command)

When you update `orchestrator/main.py` or `orchestrator/tools.py`, redeploy to the demo VM with:

```powershell
pwsh -File scripts/redeploy_orchestrator_vm.ps1
```

This script syncs the two orchestrator files, restarts the server, and verifies VM-local health.

See [PLAN.md](PLAN.md) for the full implementation plan.
