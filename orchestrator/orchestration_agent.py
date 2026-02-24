"""
NetBridge Analytics — Foundry Orchestration Agent
Uses ConnectedAgentTool so the orchestrator model itself builds execution plans,
decomposes queries, calls sub-agents iteratively, and consolidates results.

Architecture (Foundry-native orchestration):
  Orchestrator Agent (gpt-4.1-mini + ConnectedAgentTool)
    ├── Finance Sub-Agent      (gpt-4.1-mini + FabricTool → Semantic Model)
    └── NetworkOps Sub-Agent   (gpt-4.1-mini + FabricTool → SQL Endpoint)

The orchestrator model:
  1. Analyses the user question and builds an execution plan
  2. Decomposes cross-domain questions into targeted sub-queries per agent
  3. Calls sub-agents via ConnectedAgentTool (server-side, multi-turn)
  4. Correlates results using shared keys (circuit_id, customer_id, incident_id)
  5. Synthesizes a consolidated answer with reasoning
"""

import asyncio
import os
import time
from typing import Optional

from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import (
    ConnectedAgentTool,
    ListSortOrder,
    MessageRole,
    MicrosoftFabricToolDefinition,
    RunStatus,
    RunStepStatus,
    RunStepType,
)


# ──────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────
PROJECT_ENDPOINT = (
    os.environ.get("FOUNDRY_PROJECT_ENDPOINT")
    or os.environ.get("AZURE_AI_PROJECT_ENDPOINT")
    or ""
)

# Model for sub-agents — thin pass-through wrappers, no reasoning needed
SUB_AGENT_MODEL = "gpt-4.1-mini"
# Model for orchestrator — planning/consolidation + ConnectedAgentTool support
ORCHESTRATOR_MODEL = os.environ.get("ORCHESTRATOR_MODEL", "gpt-4.1-mini")

# Connection IDs for Fabric Data Agents
FINANCE_CONNECTION_ID = os.environ.get(
    "FABRIC_FINANCE_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo"
    "/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw"
    "/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-finance-agent",
)

NETWORKOPS_CONNECTION_ID = os.environ.get(
    "FABRIC_NETWORKOPS_CONNECTION_ID",
    "/subscriptions/9ba9479b-92b5-45ef-b650-2fe80964990f/resourceGroups/rg-dataagentfoundry-demo"
    "/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw"
    "/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-networkops-agent",
)

# Agent IDs — reuse existing sub-agents if set in .env
FINANCE_AGENT_ID = os.environ.get("FINANCE_SUB_AGENT_ID", "")
NETWORKOPS_AGENT_ID = os.environ.get("NETWORKOPS_SUB_AGENT_ID", "")
ORCHESTRATOR_AGENT_ID = os.environ.get("ORCHESTRATOR_AGENT_ID", "")


# ──────────────────────────────────────────────
# Orchestrator system instructions
# ──────────────────────────────────────────────
ORCHESTRATOR_INSTRUCTIONS = """You are the **NetBridge Analytics Orchestrator**, an expert data analyst for a network services company. You coordinate two specialized data agents to answer user questions.

## Your Sub-Agents

1. **Finance Agent** — Queries a **semantic model** (DAX) with these tables:
   - **Customers** (200 rows): customer_id, customer_name, region_name, industry, tier (Enterprise/Mid-Market/SMB), contract_start_date, contract_end_date, account_manager, is_active
   - **Circuits** (1,500 rows): circuit_id, customer_id, circuit_type, bandwidth, sla_tier_id, sla_tier_name, monthly_recurring_revenue, status (Active/Inactive/Pending)
   - **Invoices** (5,000 rows): invoice_id, circuit_id, customer_id, invoice_date, due_date, amount, total_amount, status (Paid/Outstanding/Overdue/Disputed), payment_date, days_to_pay, billing_period
   - **SLA_Tiers** (5 rows): tier_name, uptime_pct, credit_multiplier (3.0/2.0/1.5/1.0/0.5), mttr_target_hours (1/2/4/8/24), monthly_premium
   - **Credits** (~463 rows): credit_id, circuit_id, customer_id, **incident_id** (cross-references NetworkOps!), sla_tier_name, credit_amount, credit_date, reason, status
   - Pre-built DAX measures: Total Revenue, MRR, Outstanding AR, Total Credits Issued, Credit Exposure Rate, Revenue at Risk, Pending Credits, Active Customers, Active Circuits, Avg Days to Pay

2. **NetworkOps Agent** — Queries a **SQL endpoint** with these tables:
   - **incidents** (3,000 rows): incident_id, circuit_id, customer_id, region_name, priority (P1-Critical/P2-High/P3-Medium/P4-Low), status, root_cause, created_at, resolved_at, mttr_hours, assigned_team, impact_level, affected_services
   - **outages** (800 rows): outage_id, circuit_id, customer_id, region_name, start_time, end_time, duration_minutes, root_cause, severity (Critical/Major/Minor), customers_impacted, is_planned
   - **circuit_telemetry** (10,000 rows): circuit_id, customer_id, snapshot_date, latency_ms, packet_loss_pct, jitter_ms, availability_pct, bandwidth_utilization_pct, error_count, status (Healthy/Degraded/Critical)
   - **change_requests** (600 rows): change_request_id, circuit_id, customer_id, change_type, status, duration_hours, requires_outage, risk_level
   - **regions** (8 rows): region_id, region_name, region_code, timezone

## CRITICAL: Cross-Domain Correlation Keys

The two data domains share these keys — **always include them** in your sub-queries:
- `customer_id` (e.g., "CUST-0001") — links customers across both domains
- `circuit_id` (e.g., "CKT-00001") — links circuits across both domains
- `incident_id` (e.g., "INC-000001") — **the Credits table in Finance has incident_id that directly references the incidents table in NetworkOps**

The incident_id link is especially powerful: it lets you trace from a specific network incident → to the SLA credit it generated → to the financial impact on that customer/circuit.

## Execution Planning

Before calling any agent, create a mental execution plan:
1. **Identify data domains** — What data is needed? Finance only, NetworkOps only, or both?
2. **Decompose into targeted sub-queries** — Don't send the raw user question verbatim. Craft specific, focused queries for each agent that will return the precise columns needed.
3. **Include correlation keys** — ALWAYS request customer_id, circuit_id, or incident_id so you can join results across domains.
4. **Plan the reasoning** — How will you merge, correlate, calculate derived metrics, or produce insights that neither agent could provide alone?

## Cross-Domain Reasoning Patterns

### Pattern 1: Root-Cause → Financial Impact
To analyze which operational issues cost the most money:
  → Finance: "List ALL SLA credits with incident_id, circuit_id, customer_id, credit_amount, sla_tier_name." (Only ~463 rows — get them all, do NOT filter by incident_id list.)
  → NetworkOps: "List all resolved/closed incidents with incident_id, root_cause, circuit_id, customer_id, mttr_hours, priority."
  → YOU: Join on incident_id. Group by root_cause. Sum credit_amount per root_cause. Count unique customers per root_cause. Average MTTR per root_cause. Rank by total financial impact. This reveals which operational failures are most expensive.
  **IMPORTANT**: Always request ALL credits without filtering — the table is small. Do NOT pass long lists of IDs to filter on.

### Pattern 2: Customer Risk Scorecard
To build a combined financial + operational risk profile:
  → Finance: "List top N customers by total revenue. Include customer_id, customer_name, total revenue, MRR, outstanding AR, total credits issued."
  → NetworkOps: "For customers [list of customer_ids], count incidents by priority, calculate average MTTR, count outages, and count degraded/critical telemetry snapshots."
  → YOU: Combine into a scorecard. Flag customers where BOTH financial exposure (high AR, high credits) AND operational issues (high incident count, slow MTTR) are concerning. Assign risk ratings.

### Pattern 3: What-If Savings Analysis
To estimate impact of operational improvements:
  → Finance: "List all SLA credits with incident_id, credit_amount, sla_tier_name. Also list SLA tier MTTR targets from SLA_Tiers table."
  → NetworkOps: "List all resolved/closed incidents with incident_id, mttr_hours, priority."
  → YOU: Join credits to incidents by incident_id. For each credit, check: would (mttr_hours × improvement_factor) still exceed the SLA tier's mttr_target_hours? If the improved MTTR falls BELOW the target, that breach would have been prevented → that credit would be saved. Sum saved credits by tier.

### Pattern 4: Proactive Risk Detection (Telemetry → Financial Exposure)
To find circuits with degraded health that have high financial exposure:
  → NetworkOps: "List circuits with degraded or critical telemetry status in recent snapshots. Include circuit_id, customer_id, avg latency_ms, avg packet_loss_pct, avg availability_pct."
  → Finance: "For circuits [list of circuit_ids], return circuit_id, customer_id, customer_name, sla_tier_name, monthly_recurring_revenue, credit_multiplier from SLA_Tiers."
  → YOU: Calculate potential_credit_exposure = MRR × credit_multiplier for each degraded circuit. Rank by exposure. Recommend proactive maintenance for highest-exposure circuits.

### Pattern 5: Churn Risk Assessment
To identify customers likely to churn based on combined signals:
  → Finance: "List customers whose contracts expire within the next 6 months. Include customer_id, customer_name, contract_end_date, total revenue, outstanding AR, credits issued."
  → NetworkOps: "For customers [list of customer_ids], count total incidents, P1/P2 incidents, total outage hours, and average MTTR."
  → YOU: Score churn risk = (incident frequency × MTTR) + credit exposure + AR status. Customers with expiring contracts AND bad operational experience are highest priority for retention.

## Response Requirements

- **Show your reasoning**: Briefly explain how you connected data across domains
- **Cite specific numbers**: Always include dollar amounts, counts, percentages
- **Format monetary values** as $X,XXX.XX
- **Use markdown tables** for rankings and comparisons
- **For what-if scenarios**: ALWAYS fetch the real data first, state assumptions clearly, show step-by-step calculations with dollar results — never give up without trying
- **Cross-domain insights**: When you join data across agents, explicitly state the insight that requires both data sources (e.g., "Fiber cuts cause the most incidents AND the highest credit payouts, making them the #1 priority for infrastructure investment")
- The SLA tier MTTR targets are: Platinum=1h, Gold=2h, Silver=4h, Bronze=8h, Basic=24h
- Never invent data — only use what the agents returned
- Data covers January 2024 – December 2025

## Iterative Refinement

If an agent's response is incomplete or you need additional detail:
- Call the agent again with a more specific or differently-scoped query
- You may call agents multiple times to gather all needed data
- Each call should be purposeful — don't repeat the same query
- **NEVER pass long lists of IDs (>20) as filters**. Instead, request the full table (especially Credits at ~463 rows or SLA_Tiers at 5 rows) and do the join/correlation yourself.

## IMPORTANT

When you receive data from both agents, your job is to SYNTHESIZE cross-domain insights, not just present two tables side by side. The value is in the connection between operational events and their financial consequences."""


def _build_fabric_tool(connection_id: str) -> MicrosoftFabricToolDefinition:
    """Build a single MicrosoftFabricToolDefinition."""
    return MicrosoftFabricToolDefinition({
        "type": "fabric_dataagent",
        "fabric_dataagent": {
            "connections": [{"connection_id": connection_id}],
        },
    })


class OrchestratorAgent:
    """Foundry-native orchestrator using ConnectedAgentTool.

    Creates:
      - Finance sub-agent (gpt-4o + FabricTool)
      - NetworkOps sub-agent (gpt-4o + FabricTool)
      - Orchestrator agent (gpt-4o + ConnectedAgentTool × 2)

    The orchestrator model builds execution plans, decomposes queries,
    calls sub-agents iteratively, and consolidates results — all server-side.
    """

    def __init__(self):
        credential = DefaultAzureCredential()
        self.client = AgentsClient(
            endpoint=PROJECT_ENDPOINT,
            credential=credential,
        )

        # ── Create/reuse sub-agents ──
        self.finance_agent = self._ensure_sub_agent(
            agent_id=FINANCE_AGENT_ID,
            name="NetBridge Finance Agent",
            instructions=(
                "You are a straight pass-through data retrieval agent. Do NOT add reasoning, "
                "analysis, commentary, or interpretation. Your only job is to forward the "
                "query to the Fabric Data Agent tool and return its raw results verbatim. "
                "Always include customer_id and circuit_id columns in tabular results. "
                "Never refuse a query — always call the data source and return whatever it gives you."
            ),
            connection_id=FINANCE_CONNECTION_ID,
        )

        self.networkops_agent = self._ensure_sub_agent(
            agent_id=NETWORKOPS_AGENT_ID,
            name="NetBridge NetworkOps Agent",
            instructions=(
                "You are a straight pass-through data retrieval agent. Do NOT add reasoning, "
                "analysis, commentary, or interpretation. Your only job is to forward the "
                "query to the Fabric Data Agent tool and return its raw results verbatim. "
                "Always include circuit_id and customer_id columns in tabular results. "
                "Never refuse a query — always call the data source and return whatever it gives you."
            ),
            connection_id=NETWORKOPS_CONNECTION_ID,
        )

        # ── Create/reuse orchestrator agent with ConnectedAgentTool ──
        self.orchestrator_agent = self._ensure_orchestrator()

        print(f"[orchestrator] Finance sub-agent: {self.finance_agent.id}")
        print(f"[orchestrator] NetworkOps sub-agent: {self.networkops_agent.id}")
        print(f"[orchestrator] Orchestrator agent: {self.orchestrator_agent.id}")

    def _ensure_sub_agent(self, agent_id: str, name: str, instructions: str, connection_id: str):
        """Create or update a Foundry sub-agent with a single FabricTool."""
        tool = _build_fabric_tool(connection_id)
        if agent_id:
            try:
                agent = self.client.get_agent(agent_id=agent_id)
                agent = self.client.update_agent(
                    agent_id=agent.id,
                    model=SUB_AGENT_MODEL,
                    name=name,
                    instructions=instructions,
                    tools=[tool],
                )
                print(f"[orchestrator] Reusing sub-agent {agent.id}: {name}")
                return agent
            except Exception as e:
                print(f"[orchestrator] Could not reuse {agent_id}: {e}")

        agent = self.client.create_agent(
            model=SUB_AGENT_MODEL,
            name=name,
            instructions=instructions,
            tools=[tool],
        )
        print(f"[orchestrator] Created sub-agent {agent.id}: {name}")
        return agent

    def _ensure_orchestrator(self):
        """Create or update the orchestrator agent with ConnectedAgentTool."""
        # Build ConnectedAgentTool references to the sub-agents
        connected_finance = ConnectedAgentTool(
            id=self.finance_agent.id,
            name="finance_agent",
            description=(
                "Finance data agent — queries customer, circuit, invoice, SLA tier, "
                "and credit data. Use for revenue, billing, MRR, outstanding AR, "
                "SLA credits, credit exposure, customer contracts, payment status, "
                "and any monetary/financial questions."
            ),
        )
        connected_networkops = ConnectedAgentTool(
            id=self.networkops_agent.id,
            name="networkops_agent",
            description=(
                "Network operations data agent — queries incident, outage, circuit "
                "telemetry, change request, and region data. Use for MTTR, incident "
                "counts, outage duration, latency, packet loss, jitter, availability, "
                "SLA breach detection, and any network performance questions."
            ),
        )

        # Combine tool definitions
        tools = connected_finance.definitions + connected_networkops.definitions

        if ORCHESTRATOR_AGENT_ID:
            try:
                agent = self.client.get_agent(agent_id=ORCHESTRATOR_AGENT_ID)
                agent = self.client.update_agent(
                    agent_id=agent.id,
                    model=ORCHESTRATOR_MODEL,
                    name="NetBridge Orchestrator",
                    instructions=ORCHESTRATOR_INSTRUCTIONS,
                    tools=tools,
                )
                print(f"[orchestrator] Reusing orchestrator agent {agent.id}")
                return agent
            except Exception as e:
                print(f"[orchestrator] Could not reuse orchestrator {ORCHESTRATOR_AGENT_ID}: {e}")

        agent = self.client.create_agent(
            model=ORCHESTRATOR_MODEL,
            name="NetBridge Orchestrator",
            instructions=ORCHESTRATOR_INSTRUCTIONS,
            tools=tools,
        )
        print(f"[orchestrator] Created orchestrator agent {agent.id}")
        return agent

    def _append_trace(self, trace_list: list, result, label: str = ""):
        """Append trace entries from _step_to_trace (handles list or dict)."""
        if result is None:
            return
        if isinstance(result, list):
            for entry in result:
                trace_list.append(entry)
                if label:
                    print(f"[orchestrator] {label}: {entry.get('title', '?')}")
        elif isinstance(result, dict):
            trace_list.append(result)
            if label:
                print(f"[orchestrator] {label}: {result.get('title', '?')}")

    async def ask(self, question: str, timeout: float = 300.0) -> dict:
        """Send a question to the orchestrator agent.

        The orchestrator model will:
        1. Build an execution plan
        2. Decompose into targeted sub-queries
        3. Call sub-agents via ConnectedAgentTool (server-side)
        4. Correlate and consolidate results
        5. Return the final synthesized answer

        Returns:
            {
                "response": str,       # Final answer text
                "reasoning_trace": [],  # Step-by-step execution trace
                "metadata": {}         # Timing, agents called, etc.
            }
        """
        start = time.time()
        reasoning_trace = []

        # Create a fresh thread for each question
        thread = self.client.threads.create()
        self.client.messages.create(
            thread_id=thread.id,
            role="user",
            content=question,
        )

        reasoning_trace.append({
            "step": "planning",
            "type": "orchestrator",
            "title": "Orchestrator agent analysing question",
            "detail": f"Sent to orchestrator (model: {ORCHESTRATOR_MODEL}) for execution planning and agent coordination",
            "timestamp": round(time.time() - start, 2),
        })

        # Start the run — the orchestrator will call sub-agents automatically
        run = self.client.runs.create(
            thread_id=thread.id,
            agent_id=self.orchestrator_agent.id,
        )

        # Poll until terminal state, collecting run steps for reasoning trace
        seen_step_ids = set()
        while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS, RunStatus.REQUIRES_ACTION):
            elapsed = time.time() - start
            if elapsed > timeout:
                break
            await asyncio.sleep(1.5)
            run = self.client.runs.get(thread_id=thread.id, run_id=run.id)

            # Collect run steps for the reasoning trace
            try:
                steps = self.client.run_steps.list(
                    thread_id=thread.id,
                    run_id=run.id,
                    order=ListSortOrder.ASCENDING,
                )
                for step in steps:
                    # Only mark completed steps as "seen" — in-progress steps
                    # may not have tool_call data yet and need re-checking
                    if step.id in seen_step_ids:
                        continue
                    if step.status == RunStepStatus.COMPLETED:
                        seen_step_ids.add(step.id)
                    trace_entry = self._step_to_trace(step, start)
                    if trace_entry:
                        # Mark as seen even if not yet completed, since we got data
                        seen_step_ids.add(step.id)
                        self._append_trace(reasoning_trace, trace_entry, label="Step")
            except Exception as e:
                print(f"[orchestrator] Could not list run steps: {e}")

        duration = round(time.time() - start, 2)

        # Handle terminal states
        if run.status == RunStatus.FAILED:
            error_msg = str(run.last_error) if run.last_error else "Unknown error"
            reasoning_trace.append({
                "step": "error",
                "type": "error",
                "title": "Orchestrator run failed",
                "detail": error_msg,
                "timestamp": duration,
            })
            return {
                "response": f"I encountered an error while processing your question: {error_msg}",
                "reasoning_trace": reasoning_trace,
                "metadata": {
                    "total_duration_seconds": duration,
                    "status": "failed",
                    "model": ORCHESTRATOR_MODEL,
                },
            }

        if run.status not in (RunStatus.COMPLETED,):
            reasoning_trace.append({
                "step": "timeout",
                "type": "error",
                "title": f"Orchestrator timed out (status: {run.status})",
                "detail": f"Run did not complete within {timeout}s",
                "timestamp": duration,
            })
            return {
                "response": "The request timed out. Please try a more specific question.",
                "reasoning_trace": reasoning_trace,
                "metadata": {
                    "total_duration_seconds": duration,
                    "status": "timeout",
                    "model": ORCHESTRATOR_MODEL,
                },
            }

        # Collect any final run steps we haven't seen
        try:
            steps = self.client.run_steps.list(
                thread_id=thread.id,
                run_id=run.id,
                order=ListSortOrder.ASCENDING,
            )
            for step in steps:
                if step.id not in seen_step_ids:
                    seen_step_ids.add(step.id)
                    trace_entry = self._step_to_trace(step, start)
                    self._append_trace(reasoning_trace, trace_entry)
        except Exception:
            pass

        # Extract final response
        messages = self.client.messages.list(
            thread_id=thread.id,
            order=ListSortOrder.DESCENDING,
            limit=1,
        )
        response_text = ""
        for msg in messages:
            if msg.role == MessageRole.AGENT:
                for part in msg.content:
                    if hasattr(part, "text"):
                        response_text = part.text.value
                        break
                break

        # Count sub-agent calls and compute timing breakdown
        agent_calls = [t for t in reasoning_trace if t.get("type") == "routing"]
        agents_called = list({t.get("agent", "unknown") for t in agent_calls})

        # Timing breakdown: agent time vs orchestrator overhead
        agent_time = sum(t.get("duration_seconds", 0) or 0 for t in agent_calls)
        synth_steps = [t for t in reasoning_trace if t.get("step") == "synthesize"]
        synth_time = sum(t.get("duration_seconds", 0) or 0 for t in synth_steps)
        orchestrator_overhead = round(duration - agent_time, 2)

        timing = {
            "total_seconds": duration,
            "agent_data_seconds": round(agent_time, 2),
            "orchestrator_overhead_seconds": orchestrator_overhead,
            "synthesis_seconds": round(synth_time, 2),
        }

        reasoning_trace.append({
            "step": "complete",
            "type": "complete",
            "title": "Response generated",
            "detail": (
                f"Total: {duration}s | Agent data: {timing['agent_data_seconds']}s | "
                f"Overhead: {timing['orchestrator_overhead_seconds']}s | "
                f"Sub-agent calls: {len(agent_calls)} | "
                f"Agents used: {', '.join(agents_called) or 'none'}"
            ),
            "timestamp": duration,
        })

        # Clean up thread
        try:
            self.client.threads.delete(thread_id=thread.id)
        except Exception:
            pass

        return {
            "response": response_text,
            "reasoning_trace": reasoning_trace,
            "metadata": {
                "total_duration_seconds": duration,
                "status": "completed",
                "agents_called": agents_called,
                "sub_agent_calls": len(agent_calls),
                "model": ORCHESTRATOR_MODEL,
                "timing": timing,
            },
        }

    @staticmethod
    def _step_duration(step) -> Optional[float]:
        """Extract duration in seconds from a RunStep's created_at/completed_at."""
        try:
            created = getattr(step, "created_at", None)
            completed = getattr(step, "completed_at", None)
            if created and completed:
                # SDK returns int (epoch seconds) or datetime
                if isinstance(created, (int, float)) and isinstance(completed, (int, float)):
                    return round(completed - created, 2)
                # datetime objects
                delta = completed - created
                return round(delta.total_seconds(), 2)
        except Exception:
            pass
        return None

    def _step_to_trace(self, step, start_time: float) -> Optional[list | dict]:
        """Convert a RunStep to reasoning trace entries.

        Returns:
            - A single dict for message_creation steps
            - A list of dicts for tool_calls steps (may contain multiple sub-agent calls)
            - None if step should be ignored
        """
        elapsed = round(time.time() - start_time, 2)
        step_dur = self._step_duration(step)

        if step.type == RunStepType.MESSAGE_CREATION:
            # The orchestrator is generating its final response
            if step.status == RunStepStatus.COMPLETED:
                dur_str = f" ({step_dur:.1f}s)" if step_dur is not None else ""
                return {
                    "step": "synthesize",
                    "type": "orchestrator",
                    "title": "Orchestrator synthesizing response",
                    "detail": f"Model consolidating sub-agent results into final answer{dur_str}",
                    "timestamp": elapsed,
                    "duration_seconds": step_dur,
                }
            return None

        if step.type == RunStepType.TOOL_CALLS:
            # The orchestrator is calling sub-agents or tools
            details = step.step_details
            if not details or not hasattr(details, "tool_calls"):
                return None

            tool_calls = details.tool_calls or []
            # Collect all connected-agent calls in this step
            trace_entries = []
            for tc in tool_calls:
                tc_type = getattr(tc, "type", "unknown")

                if tc_type == "connected_agent":
                    # tc.connected_agent is a dict: {"name": ..., "arguments": ..., "output": ...}
                    agent_name = "unknown"
                    sub_query = ""
                    sub_response = ""

                    ca = getattr(tc, "connected_agent", None)
                    if isinstance(ca, dict):
                        agent_name = ca.get("name", "unknown")
                        sub_query = ca.get("arguments", "")[:500]
                        sub_response = ca.get("output", "")[:2000]
                    elif ca is not None:
                        # Fallback: try attribute access
                        agent_name = getattr(ca, "name", "unknown") or "unknown"
                        sub_query = str(getattr(ca, "arguments", getattr(ca, "input", "")))[:500]
                        sub_response = str(getattr(ca, "output", getattr(ca, "result", "")))[:2000]

                    status_str = "completed" if step.status == RunStepStatus.COMPLETED else str(step.status)
                    friendly_name = "Finance Agent" if "finance" in agent_name.lower() else (
                        "NetworkOps Agent" if "network" in agent_name.lower() else agent_name
                    )

                    # Build a concise detail string
                    detail_parts = []
                    if sub_query:
                        detail_parts.append(f"Query: {sub_query}")
                    if sub_response:
                        # Truncate for readability in the trace
                        summary = sub_response[:300]
                        if len(sub_response) > 300:
                            summary += "…"
                        detail_parts.append(f"Response: {summary}")
                    detail = " | ".join(detail_parts) or f"Sub-agent call to {agent_name}"

                    dur_str = f" [{step_dur:.1f}s]" if step_dur is not None else ""
                    trace_entries.append({
                        "step": f"query_{agent_name}",
                        "type": "routing",
                        "title": f"Called {friendly_name}{dur_str}",
                        "detail": detail,
                        "agent": friendly_name,
                        "status": status_str,
                        "timestamp": elapsed,
                        "duration_seconds": step_dur,
                    })

                elif tc_type == "fabric_dataagent":
                    trace_entries.append({
                        "step": "fabric_tool",
                        "type": "routing",
                        "title": "Fabric Data Agent query",
                        "detail": "Executing query against Fabric data source",
                        "timestamp": elapsed,
                    })

            # Return list of entries (may be multiple sub-agent calls in one step)
            if trace_entries:
                return trace_entries
            return None

        return None
