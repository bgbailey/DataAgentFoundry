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
│  (gpt-4.1-mini + ConnectedAgentTool × 2)    │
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
│ (gpt-4.1- │ │ (gpt-4.1-      │
│  mini +   │ │  mini +        │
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

### 2. Single-Domain Questions

**Finance only:**

> **"Which customers have the highest outstanding AR over 90 days? Show amounts and days outstanding."**

Expected behavior:
- Orchestrator routes to Finance Agent only
- Returns ranked list of customers with overdue invoices, amounts, and aging

**Network ops only:**

> **"For resolved P1-Critical incidents in the West region, what is the average MTTR? Show the top 5 slowest incidents."**

Expected behavior:
- Orchestrator routes to NetworkOps Agent only
- Returns MTTR metrics filtered by priority and region, plus the 5 slowest incidents

### 3. Cross-Domain Questions (The "Wow" Moment)

> **"Which root causes of network incidents are costing us the most in SLA credits? Show total credit amount, average MTTR, and affected customer count per root cause."**

Expected behavior:
- NetworkOps agent: incident data with root causes, MTTR calculations
- Finance agent: all 463 SLA credits with amounts
- Orchestrator: correlates credits to incidents by incident_id, aggregates by root cause, ranks by total dollar impact
- ~2–3 minutes, multiple tool call rounds

> **"Build a risk scorecard for our top 5 revenue customers: combine their financial exposure (outstanding AR, credits issued) with their network reliability (incident count, average MTTR, outage hours). Flag any needing executive attention."**

Expected behavior:
- Finance agent: top 5 customers by revenue, plus overdue AR and credits
- NetworkOps agent: incident count, MTTR, and outage hours for those customers
- Orchestrator: builds a unified scorecard with risk flags

> **"If we reduced average MTTR by 20%, estimate how many SLA breaches would have been prevented and the annual credit savings. Break down by SLA tier."**

Expected behavior:
- Both agents queried for current MTTR data and credit amounts per SLA tier
- Orchestrator uses SLA tier MTTR targets (Platinum=1h, Gold=2h, Silver=4h, Bronze=8h, Basic=24h) to calculate which breaches a 20% reduction would prevent
- Presents current vs. projected savings by tier

> **"Identify circuits with degraded telemetry health (high latency or packet loss) that belong to Platinum or Gold SLA tier customers. What's the total MRR at risk and potential credit exposure?"**

Expected behavior:
- NetworkOps agent: circuits with degraded/critical telemetry status
- Finance agent: Platinum/Gold tier circuits with MRR data
- Orchestrator: cross-references to find at-risk high-value circuits

### 4. Follow-Up Conversation

The chat maintains session context (`session_id`), so follow-up questions work:

> **"Drill into the top customer from that list"**
> **"What circuits do they have and their current telemetry?"**

---

### 5. Showcase the Reasoning Panel

The **"Show Reasoning"** toggle in the header reveals how the orchestrator thinks:

1. Click the **Show Reasoning** button in the top-right corner (enabled by default)
2. Ask a cross-domain question — the reasoning panel appears below each AI response
3. Walk through the trace steps:
   - **Planning** (brain icon) — Orchestrator analyzes the question and decides which data domains to query
   - **Routing** (antenna icon) — Shows which agent is being called and with what sub-question
   - **Data Received** (chart icon) — Previews the raw data returned from each agent
   - **Synthesis** (link icon) — Shows how the orchestrator combines, correlates, and reasons across both datasets
   - **Complete** (checkmark) — Final answer delivered with total duration and tool call rounds

> **Demo tip:** Start with a single-domain question (D5 or D6 — shows single-agent routing), then ask a cross-domain question (D1 — shows multi-agent routing + synthesis). The contrast demonstrates the orchestrator's intelligence.

The metadata footer shows total processing time, number of tool call rounds, and the model used (gpt-4.1-mini).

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
| Finance | Customers | 200 | 8 regions, 4 industries |
| Finance | Circuits | 1500 | 4 types, 5 SLA tiers |
| Finance | Invoices | 5000 | 24 months of billing (2024–2025) |
| Finance | SLA_Tiers | 5 | Platinum/Gold/Silver/Bronze/Basic |
| Finance | Credits | 463 | Linked to incidents via incident_id |
| Network | incidents | 3000 | P1-P4 severity |
| Network | outages | 800 | With duration/root cause |
| Network | circuit_telemetry | 10000 | Status: Healthy/Degraded/Critical |
| Network | change_requests | 600 | Maintenance/upgrade/emergency |
| Network | regions | 8 | US geographic regions |
