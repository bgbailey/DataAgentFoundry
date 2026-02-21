# DataAgentFoundry — Project Plan

## Network Ops + Finance Data Agent Orchestrator Demo

**TL;DR:** Build a standalone project ("DataAgentFoundry") that demonstrates an AI orchestrator agent routing questions across two Fabric Data Agents — one grounded in a **semantic model** containing financial/billing/invoice data, and another connected to **SQL endpoint lakehouse tables** with network operations data. The orchestrator runs in Azure AI Foundry using Microsoft Agent Framework (Python) and decides which data agent(s) to engage, synthesizes cross-domain answers, and performs advanced reasoning. The demo story: a fictional enterprise network services company where the finance team, network ops team, and executives can ask a single AI agent questions that span both domains — e.g., *"Which circuit outages last quarter resulted in the highest SLA credit exposure?"* — and the orchestrator seamlessly pulls from both data sources.

The semantic model will be created code-first using the Power BI Modeling MCP server (TMDL/PBIP), committed to git. Data will be generated at medium scale (~1000s of rows). A web app frontend will be deployed for the live demo.

---

## Demo Narrative: "NetBridge Analytics"

A mid-size enterprise network services provider manages thousands of customer circuits, and operations span two key teams:

- **Finance & Revenue** (semantic model): Customer contracts, monthly invoices, SLA tier definitions, credit/rebate history, revenue-by-circuit, payment status. Think: *"How much revenue is at risk from chronic underperformers?"*
- **Network Operations** (lakehouse SQL): Circuit health telemetry, incident tickets, outage events, mean-time-to-repair (MTTR), change requests, maintenance windows. Think: *"Which circuits had the most incidents last month?"*

The **killer demo moment** is cross-domain reasoning: the orchestrator identifies which network incidents triggered SLA breaches, calculates the financial exposure, and recommends prioritization — something neither agent can do alone.

### Sample Questions That Show Orchestrator Value

1. *"Show me all circuits that breached their SLA last quarter and the total credit liability."* (needs both agents)
2. *"What's our top-10 revenue-at-risk customer list based on recurring outages?"* (both)
3. *"Summarize the invoice status for customer Contoso and any open incidents on their circuits."* (both)
4. *"What was our average MTTR for P1 incidents in the West region?"* (network agent only)
5. *"Which customers have outstanding invoices over 90 days?"* (finance agent only)
6. *"If we improved MTTR by 20%, how much would we save in SLA credits annually?"* (advanced reasoning on data from both)

---

## Steps

### Phase 1: Project Scaffolding & GitHub

1. Create a new GitHub repo named `DataAgentFoundry` (public or private per preference), initialize with README, `.gitignore` (Python + Node), and MIT license.
2. Clone into `c:\dev\DataAgentFoundry` and establish the folder structure:
   - `fabric/` — Fabric workspace artifacts
     - `fabric/semantic-model/` — PBIP/TMDL files for the finance semantic model
     - `fabric/lakehouse/` — SQL scripts and data ingestion notebooks
     - `fabric/data-agents/` — Data agent configuration/instructions
   - `data/` — Synthetic data generation scripts and output CSVs
   - `orchestrator/` — Python Agent Framework orchestrator agent code
   - `frontend/` — Web app chat UI
   - `infra/` — Bicep/azd templates for Azure resources
   - `.azure/` — azd environment config
   - `scripts/` — Build/deploy automation scripts

### Phase 2: Synthetic Data Generation

3. Create Python scripts in `data/` to generate medium-scale synthetic datasets:
   - **Finance tables** (for semantic model):
     - `customers.csv` (~200 customers with region, tier, contract dates)
     - `circuits.csv` (~1,500 circuits linked to customers with bandwidth, SLA tier, monthly recurring revenue)
     - `invoices.csv` (~5,000 invoices with amount, status, due date, payment date)
     - `sla_tiers.csv` (SLA definitions: uptime %, credit multipliers)
     - `credits.csv` (~500 SLA credit/rebate records linked to circuits + incidents)
   - **Network ops tables** (for lakehouse):
     - `incidents.csv` (~3,000 incident tickets: priority, status, circuit, region, open/close timestamps, MTTR)
     - `outages.csv` (~800 outage events: circuit, duration, root cause category, impacted customers)
     - `circuit_telemetry.csv` (~10,000 daily health snapshots: latency, packet loss, jitter, availability %)
     - `change_requests.csv` (~600 maintenance/change records)
     - `regions.csv` (region reference data)
   - Ensure referential integrity across datasets (shared `circuit_id`, `customer_id` keys)

### Phase 3: Fabric Workspace & Lakehouse

4. Create a new Fabric workspace (on existing capacity) named e.g. `DataAgentFoundry-Demo`.
5. Create a **Lakehouse** in the workspace for the network operations data.
6. Upload/ingest the network ops CSVs into lakehouse tables (via notebook or drag-and-drop), creating Delta tables: `incidents`, `outages`, `circuit_telemetry`, `change_requests`, `regions`.
7. Verify the SQL Analytics Endpoint is active and tables are queryable via SQL.

### Phase 4: Semantic Model (Code-First via MCP)

8. Using the **Power BI Modeling MCP** server in VS Code Copilot Chat:
   - Create a new PBIP project in `fabric/semantic-model/`
   - Build the semantic model with tables: `Customers`, `Circuits`, `Invoices`, `SLA_Tiers`, `Credits`
   - Import the finance CSVs as data sources
   - Define relationships (star schema: `Circuits` → `Customers`, `Invoices` → `Circuits`, `Credits` → `Circuits`, `Credits` → `SLA_Tiers`)
   - Create DAX measures: `Total Revenue`, `Outstanding AR`, `Credit Exposure`, `Revenue at Risk`, `Avg Days to Pay`, `SLA Breach Count`
   - Add descriptions to all tables/columns/measures for discoverability
   - Deploy/publish the semantic model to the Fabric workspace

### Phase 5: Fabric Data Agents

9. **Data Agent 1 — Finance Agent**: Create a Fabric Data Agent connected to the semantic model. Configure agent instructions emphasizing financial analysis, billing inquiries, SLA credit calculations, and revenue analysis.
10. **Data Agent 2 — Network Ops Agent**: Create a Fabric Data Agent connected to the Lakehouse SQL endpoint. Configure agent instructions emphasizing incident analysis, outage tracking, MTTR reporting, telemetry analysis, and change request queries.

### Phase 6: Azure AI Foundry Infrastructure

11. Set up `azd` project in `infra/` with Bicep templates to deploy:
    - New **Resource Group** (e.g., `rg-dataagentfoundry-demo`)
    - **Azure AI Foundry** hub + project
    - **Azure OpenAI** deployment (GPT-4o or GPT-5 for orchestration)
    - **Azure AI Search** (if adding document grounding later)
    - **Container Registry** (for hosted agent deployment)
    - **App Service** or **Container App** for the web frontend
12. Run `azd up` to provision all resources.

### Phase 7: Orchestrator Agent (Python, Agent Framework)

13. In `orchestrator/`, build the orchestrator agent using Microsoft Agent Framework:
    - **Agent-as-Server** pattern (HTTP endpoint)
    - Orchestrator agent with two tools:
      - `query_finance_agent` — calls Fabric Data Agent 1 (semantic model) via Fabric API
      - `query_network_ops_agent` — calls Fabric Data Agent 2 (SQL endpoint) via Fabric API
    - System prompt instructs the orchestrator on when to use which agent, how to synthesize cross-domain answers, and how to perform advanced reasoning (e.g., correlating incidents with credits, calculating financial projections)
    - `.env` file with Foundry project endpoint, model deployment, Fabric workspace credentials
    - Debug config (`.vscode/launch.json`, `.vscode/tasks.json`)
14. Deploy the orchestrator as a Hosted Agent in Azure AI Foundry.

### Phase 8: Web Frontend

15. Build or adapt a simple chat web app (React or Streamlit) in `frontend/` that connects to the orchestrator agent endpoint.
16. Deploy to Azure App Service or Container App via `azd`.

### Phase 9: End-to-End Testing & Demo Script

17. Test all sample questions end-to-end, verifying:
    - Single-agent routing works (finance-only, network-only questions)
    - Cross-agent routing works (orchestrator calls both, synthesizes)
    - Advanced reasoning works (projections, what-if scenarios)
18. Create a demo script/flow document with the narrative and sample questions.

### Phase 10: Git Sync & CI/CD

19. Ensure all code, TMDL files, infra templates, and scripts are committed and pushed to GitHub.
20. Optionally configure Fabric Git Integration to sync the workspace with the repo.

---

## Verification

- Run `python data/generate_data.py` and confirm CSVs are generated with correct row counts and referential integrity
- Confirm lakehouse tables are queryable via SQL endpoint: `SELECT COUNT(*) FROM incidents`
- Use Power BI Modeling MCP to validate semantic model: connect and run DAX queries
- Test each Fabric Data Agent independently with agent-specific questions
- Run orchestrator locally: `python orchestrator/main.py`, test via Agent Inspector (F5 debug)
- Test cross-domain questions through the web frontend after deployment
- `azd up` completes without errors; web app endpoint is accessible

---

## Decisions

- **Build from scratch** over forking accelerator — more control, cleaner repo, accelerator used as architectural reference only
- **Code-first semantic model** via Power BI Modeling MCP (TMDL/PBIP) — fully git-versioned, no manual Power BI Desktop work
- **Python** for Agent Framework orchestrator
- **Medium-scale data** (~1000s of rows) for realistic demo without overhead
- **"NetBridge Analytics"** as the fictional company/scenario name (network services + finance, no reference to any real company)
- New Fabric workspace on existing capacity
