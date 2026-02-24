# NetBridge Analytics — Demo Script

## Narrative

**NetBridge Analytics** is a fictional network services company providing circuits, connectivity, and managed services to enterprise customers. They have two operational data domains:

1. **Finance** — billing, invoices, SLA credits, customer contracts, revenue (stored in a semantic model / DirectLake over a Finance lakehouse)
2. **Network Operations** — incidents, outages, circuit telemetry, change requests, regions (stored in a SQL endpoint / NetworkOps lakehouse)

An AI orchestrator agent in Azure AI Foundry coordinates two specialized **Fabric Data Agents** to answer questions that may span one or both domains — performing execution planning, query decomposition, cross-domain correlation, and synthesis automatically via ConnectedAgentTool.

---

## Architecture Walkthrough

```
┌─────────────┐
│  Chat UI    │  (frontend/index.html — served at localhost:8000)
└─────┬───────┘
      │  POST /chat
┌─────▼───────────────────────────────────────┐
│  Orchestrator Agent                         │
│  (gpt-4o + ConnectedAgentTool × 2)         │
│  - Execution planning (model-driven)        │
│  - Query decomposition per domain           │
│  - Multi-turn sub-agent calls               │
│  - Cross-domain correlation & consolidation │
└─────┬──────────┬────────────────────────────┘
      │          │  ConnectedAgentTool calls
      ▼          ▼
┌───────────┐ ┌────────────────┐
│ Finance   │ │ NetworkOps     │
│ Sub-Agent │ │ Sub-Agent      │
│ (gpt-4o + │ │ (gpt-4o +      │
│ FabricTool)│ │ FabricTool)   │
└─────┬─────┘ └──────┬─────────┘
      │               │
      ▼               ▼
  DirectLake       Lakehouse
  Semantic Model   SQL Endpoint
  (5 tables)      (5 tables)
```

---

## Demo Flow

### 1. Start the Environment

```bash
cd c:\dev\DataAgentFoundry
# Activate Python environment & install deps
pip install -r orchestrator/requirements.txt

# Start the orchestrator (serves API + frontend)
cd orchestrator
python main.py
```

Open **http://localhost:8000** in browser.

### 2. Finance-Only Questions

> **"Which customers have outstanding invoices over 90 days?"**

Expected behavior:
- Orchestrator routes to `query_finance_agent` only
- Returns list of customers with overdue invoices, amounts, and aging

> **"What's total revenue by region this quarter?"**

Expected behavior:
- Finance agent queries semantic model
- Returns a table of regions with total MRR / invoiced amounts

### 3. Network Ops-Only Questions

> **"What was our average MTTR for P1 incidents in the West region?"**

Expected behavior:
- Orchestrator routes to `query_network_ops_agent` only
- Returns MTTR metrics filtered by priority and region

> **"Show me all open change requests."**

Expected behavior:
- Network ops agent queries SQL endpoint
- Returns list of pending change requests

### 4. Cross-Domain Questions (The "Wow" Moment)

> **"Show me all circuits that breached their SLA last quarter and the total credit liability."**

Expected behavior:
- Orchestrator calls BOTH agents
- Finance agent: SLA credits, tier definitions
- Network ops agent: incident/outage data with SLA breach indicators
- Orchestrator correlates by circuit_id and synthesizes a unified answer

> **"What's our top-10 revenue-at-risk customer list based on recurring outages?"**

Expected behavior:
- Network ops: customers with most frequent/severe outages
- Finance: MRR and contract value per customer
- Orchestrator: ranks by financial exposure and presents combined table

> **"If we improved MTTR by 20%, how much would we save in SLA credits annually?"**

Expected behavior:
- Both agents queried for current MTTR and credit data
- Orchestrator performs what-if calculation
- Presents current vs. projected savings with assumptions stated

### 5. Follow-Up Conversation

The chat maintains session context (`session_id`), so follow-up questions work:

> **"Drill into the top customer from that list"**  
> **"What circuits do they have and their current telemetry?"**

---

### 6. Showcase the Reasoning Panel

The **"Show Reasoning"** toggle in the header reveals how the orchestrator thinks:

1. Click the **Show Reasoning** button in the top-right corner (enabled by default)
2. Ask a cross-domain question — the reasoning panel appears below each AI response
3. Walk through the trace steps:
   - **Planning** (brain icon) — Orchestrator analyzes the question and decides which data domains to query
   - **Routing** (antenna icon) — Shows which agent is being called and with what sub-question
   - **Data Received** (chart icon) — Previews the raw data returned from each agent
   - **Synthesis** (link icon) — Shows how the orchestrator combines, correlates, and reasons across both datasets
   - **Complete** (checkmark) — Final answer delivered with total duration and tool call rounds

> **Demo tip:** Start with a finance-only question (shows single-agent routing), then ask a cross-domain question (shows multi-agent routing + synthesis). The contrast demonstrates the orchestrator's intelligence.

The metadata footer shows total processing time, number of tool call rounds, and the model used (gpt-5-mini).

---

## Key Talking Points

1. **No code changes needed** to add new data domains — just create another Fabric Data Agent and register it as a tool
2. **Semantic model** gives finance data rich measures (Total Revenue, Overdue %, etc.) without raw SQL
3. **DirectLake** eliminates data copies — queries go directly to lakehouse parquet files
4. **The orchestrator decides** which agent(s) to call based on the question — the user never needs to know which system holds the data
5. **Advanced reasoning** happens in the orchestrator — it's not just passthrough, it correlates and calculates across domains
6. **Transparent AI** — the reasoning panel shows every step of the orchestrator's decision-making process, making the AI auditable and explainable for stakeholders

---

## Live Contingency (If Data Agent Returns "Technical Issue")

If a question returns an intermittent retrieval error, keep the demo moving with this pattern:

1. Keep **Show Reasoning** enabled and call out that routing/tool orchestration still executed.
2. Retry with tighter scope (add explicit time period, region, customer, and top 5 instead of top 10).
3. Use this presenter line:
      - "The orchestration path is healthy; this result reflects current source availability for this specific slice of data."

This preserves the demo objective (orchestration + traceability) even when one source is temporarily sparse.

---

## Sample Data Characteristics

| Domain | Table | ~Rows | Notes |
|--------|-------|-------|-------|
| Finance | Customers | 200 | 5 regions, 4 industries |
| Finance | Circuits | 1500 | 4 types, 4 SLA tiers |
| Finance | Invoices | 5000 | 12 months of billing |
| Finance | SLA_Tiers | 4 | Gold/Silver/Bronze/Standard |
| Finance | Credits | 500 | Linked to incidents |
| Network | Incidents | 3000 | P1-P4 severity |
| Network | Outages | 500 | With duration/root cause |
| Network | Circuit_Telemetry | 10000 | 30 days, 5-min intervals |
| Network | Change_Requests | 1000 | Maintenance/upgrade/emergency |
| Network | Regions | 5 | US geographic regions |
