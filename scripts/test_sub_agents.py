import asyncio
import json
import os
from dotenv import load_dotenv
import sys

# Load env from project root and ensure import path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

from orchestrator.tools import query_finance_agent, query_network_ops_agent  # noqa: E402


def _print(label: str, payload):
    print(f"\n=== {label} ===")
    try:
        obj = json.loads(payload) if isinstance(payload, str) else payload
        print(json.dumps(obj, indent=2))
    except Exception:
        print(payload)


async def main():
    # Network Ops test question (matches user-reported case)
    q_net = "For resolved or closed P1-Critical incidents in the West region, what is the average MTTR in hours?"
    net_resp = await query_network_ops_agent(q_net)
    _print("NetworkOps", net_resp)

    # Finance test question
    q_fin = "What is the total revenue?"
    fin_resp = await query_finance_agent(q_fin)
    _print("Finance", fin_resp)

    # Optional MCP path tests
    from orchestrator.tools import query_finance_agent_mcp, query_network_ops_agent_mcp  # type: ignore
    try:
        net_mcp = await query_network_ops_agent_mcp(q_net)
        _print("NetworkOps_MCP", net_mcp)
    except Exception as exc:
        print(f"[warn] MCP network ops call failed: {exc}")
    try:
        fin_mcp = await query_finance_agent_mcp(q_fin)
        _print("Finance_MCP", fin_mcp)
    except Exception as exc:
        print(f"[warn] MCP finance call failed: {exc}")


if __name__ == "__main__":
    asyncio.run(main())
