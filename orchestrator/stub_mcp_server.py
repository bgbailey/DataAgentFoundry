import asyncio
import csv
import json
import os
from datetime import datetime, timedelta
from typing import Any, Dict

from mcp.server.fastmcp import FastMCP, Context

app = FastMCP("fabric-data-agent-stub")

INCIDENTS_CSV = os.path.join(os.path.dirname(__file__), "..", "data", "output", "incidents.csv")
DEFAULT_LOOKBACK_DAYS = 365


def parse_timestamp(ts: str) -> datetime | None:
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(ts, fmt)
        except Exception:
            continue
    return None


def compute_mttr(question: str) -> Dict[str, Any]:
    """
    Simple parser to detect filters from the question.
    Defaults: last 12 months, region='West', severity contains 'P1', status resolved/closed.
    """
    now = datetime.utcnow()
    lookback_days = DEFAULT_LOOKBACK_DAYS
    region_filter = "west"
    severity_substr = "p1"
    status_allow = {"resolved", "closed"}

    # naive heuristics to adjust filters from question
    q_lower = question.lower()
    if "24 months" in q_lower:
        lookback_days = 730
    if "90 days" in q_lower:
        lookback_days = 90
    # region
    for region in ["west", "east", "central", "south", "north", "us-west", "us-east"]:
        if region in q_lower:
            region_filter = region.split("-")[0]
            break
    # severity
    if "p2" in q_lower:
        severity_substr = "p2"

    cutoff = now - timedelta(days=lookback_days)

    incidents = []
    if not os.path.exists(INCIDENTS_CSV):
        return {"status": "failed", "error": f"incidents.csv not found at {INCIDENTS_CSV}"}

    with open(INCIDENTS_CSV, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            region = (row.get("region") or row.get("Region") or "").lower()
            severity = (row.get("priority") or row.get("severity") or "").lower()
            status = (row.get("status") or "").lower()
            opened = parse_timestamp(row.get("opened_at") or row.get("opened") or "")
            closed = parse_timestamp(row.get("closed_at") or row.get("closed") or "")
            if not opened:
                    continue
            # Filter logic
            if region_filter and region_filter not in region:
                continue
            if severity_substr and severity_substr not in severity:
                continue
            if status_allow and status not in status_allow:
                continue
            # cutoff
            if closed and closed < cutoff:
                continue
            if not closed:
                # skip if unresolved for MTTR calc
                continue
            mttr_hours = (closed - opened).total_seconds() / 3600.0
            incidents.append({"opened_at": opened.isoformat(), "closed_at": closed.isoformat(), "mttr_hours": mttr_hours, "region": region, "severity": severity, "status": status})

    if not incidents:
        return {
            "status": "no_data",
            "question": question,
            "detail": f"No incidents found for region filter '{region_filter}', severity contains '{severity_substr}', statuses {sorted(status_allow)}, lookback {lookback_days} days.",
        }

    avg_mttr = sum(i["mttr_hours"] for i in incidents) / len(incidents)
    return {
        "status": "succeeded",
        "question": question,
        "lookback_days": lookback_days,
        "region_filter": region_filter,
        "severity_contains": severity_substr,
        "status_filter": sorted(status_allow),
        "incident_count": len(incidents),
        "avg_mttr_hours": round(avg_mttr, 2),
        "incidents_sample": incidents[:5],
    }


@app.tool()
def ask_data_agent(ctx: Context, query: str) -> Dict[str, Any]:
    """
    Stub MCP tool that either computes MTTR from local CSV or returns canned responses.
    """
    # For demo, we only implement MTTR logic. Additional question types could be routed to other functions.
    if "mttr" in query.lower():
        return compute_mttr(query)
    return {
        "status": "succeeded",
        "question": query,
        "response": "Stub MCP server: no specific handler for this query yet.",
    }


if __name__ == "__main__":
    # Run the MCP server
    app.run()
