"""
NetBridge Analytics — Query Test Harness
Tests both data agents individually and combined cross-domain queries.
Validates: routing, data retrieval, reasoning trace, and cross-domain correlation.
"""

import json
import sys
import time
import requests

BASE_URL = "http://localhost:8000"
TIMEOUT = 300  # seconds per query


# ── Test Definitions ───────────────────────────────────────────────────────────

TESTS = [
    # ── Finance Agent (individual) ──────────────────────────────────────────
    {
        "id": "F1",
        "domain": "Finance",
        "query": "What is the total revenue across all invoices?",
        "expect_agents": ["Finance Agent"],
        "expect_keywords": ["$", "revenue"],
    },
    {
        "id": "F2",
        "domain": "Finance",
        "query": "List the top 5 customers by outstanding accounts receivable (unpaid invoices).",
        "expect_agents": ["Finance Agent"],
        "expect_keywords": ["$"],
    },
    {
        "id": "F3",
        "domain": "Finance",
        "query": "How many SLA credits have been issued and what is the total credit amount?",
        "expect_agents": ["Finance Agent"],
        "expect_keywords": ["credit"],
    },
    {
        "id": "F4",
        "domain": "Finance",
        "query": "Break down monthly recurring revenue (MRR) by SLA tier: Platinum, Gold, Silver, Bronze, Basic.",
        "expect_agents": ["Finance Agent"],
        "expect_keywords": ["Platinum", "Gold"],
    },

    # ── NetworkOps Agent (individual) ───────────────────────────────────────
    {
        "id": "N1",
        "domain": "NetworkOps",
        "query": "How many incidents are there by priority level (P1 through P4)?",
        "expect_agents": ["NetworkOps Agent"],
        "expect_keywords": ["P1", "P2"],
    },
    {
        "id": "N2",
        "domain": "NetworkOps",
        "query": "What is the average MTTR in hours for resolved incidents, broken down by priority?",
        "expect_agents": ["NetworkOps Agent"],
        "expect_keywords": ["MTTR", "hour"],
    },
    {
        "id": "N3",
        "domain": "NetworkOps",
        "query": "Which region has the most outages? Show outage count and average duration by region.",
        "expect_agents": ["NetworkOps Agent"],
        "expect_keywords": ["region", "outage"],
    },
    {
        "id": "N4",
        "domain": "NetworkOps",
        "query": "List circuits with average availability below 99.9% from telemetry data.",
        "expect_agents": ["NetworkOps Agent"],
        "expect_keywords": ["availability", "CKT"],
    },

    # ── Cross-Domain (combined) ─────────────────────────────────────────────
    {
        "id": "X1",
        "domain": "Cross-Domain",
        "query": "Which customers have both overdue invoices and open P1 or P2 incidents? Show customer name, overdue amount, and incident count.",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["$"],
    },
    {
        "id": "X2",
        "domain": "Cross-Domain",
        "query": "For Platinum SLA tier customers, what is their total MRR and how many incidents have they had? Are they getting value for their premium?",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["Platinum", "$"],
    },
    {
        "id": "X3",
        "domain": "Cross-Domain",
        "query": "Show me the top 5 circuits by total credit amount issued, along with their incident count, average MTTR, and monthly recurring revenue.",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["CKT", "$"],
    },
]


# ── Runner ─────────────────────────────────────────────────────────────────────

def run_test(test: dict) -> dict:
    """Run a single test query and return results."""
    test_id = test["id"]
    print(f"\n{'='*70}")
    print(f"  [{test_id}] {test['domain']}")
    print(f"  Q: {test['query']}")
    print(f"{'='*70}")

    start = time.time()
    try:
        resp = requests.post(
            f"{BASE_URL}/chat",
            json={"message": test["query"]},
            timeout=TIMEOUT,
        )
        elapsed = time.time() - start
        resp.raise_for_status()
        data = resp.json()
    except requests.exceptions.Timeout:
        elapsed = time.time() - start
        print(f"  ✗ TIMEOUT after {elapsed:.1f}s")
        return {"id": test_id, "status": "TIMEOUT", "elapsed": elapsed}
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ✗ ERROR: {e}")
        return {"id": test_id, "status": "ERROR", "elapsed": elapsed, "error": str(e)}

    answer = data.get("response", data.get("answer", ""))
    trace = data.get("reasoning_trace", [])
    agents_called = set()

    # Parse trace for agent names
    for step in trace:
        detail = step.get("detail", "")
        agent = step.get("agent", "")
        if "Finance Agent" in detail or agent == "Finance Agent":
            agents_called.add("Finance Agent")
        if "NetworkOps Agent" in detail or agent == "NetworkOps Agent":
            agents_called.add("NetworkOps Agent")

    # Print trace
    print(f"\n  Trace ({len(trace)} steps):")
    for step in trace:
        stage = step.get("stage", "")
        detail = step.get("detail", "")
        # Truncate long details
        if len(detail) > 200:
            detail = detail[:200] + "..."
        print(f"    [{stage}] {detail}")

    # Print answer (truncated)
    answer_preview = answer[:500] + "..." if len(answer) > 500 else answer
    print(f"\n  Answer:\n  {answer_preview}")

    # ── Validation ──
    checks = []

    # Check 1: Got a non-empty answer
    if answer.strip():
        checks.append(("has_answer", True))
    else:
        checks.append(("has_answer", False))

    # Check 2: Correct agents were called
    expected = set(test["expect_agents"])
    if expected.issubset(agents_called):
        checks.append(("correct_agents", True))
    else:
        missing = expected - agents_called
        checks.append(("correct_agents", False))
        print(f"  ⚠ Missing agents: {missing}")

    # Check 3: Expected keywords in answer
    answer_lower = answer.lower()
    missing_kw = [kw for kw in test["expect_keywords"] if kw.lower() not in answer_lower]
    if not missing_kw:
        checks.append(("keywords", True))
    else:
        checks.append(("keywords", False))
        print(f"  ⚠ Missing keywords: {missing_kw}")

    # Check 4: Reasoning trace is non-empty
    if len(trace) >= 2:
        checks.append(("has_trace", True))
    else:
        checks.append(("has_trace", False))

    all_pass = all(v for _, v in checks)
    status = "PASS" if all_pass else "WARN"
    icon = "✓" if all_pass else "⚠"
    print(f"\n  {icon} {status} | {elapsed:.1f}s | Agents: {', '.join(sorted(agents_called)) or 'none'}")
    for name, ok in checks:
        print(f"    {'✓' if ok else '✗'} {name}")

    return {
        "id": test_id,
        "domain": test["domain"],
        "status": status,
        "elapsed": elapsed,
        "agents_called": sorted(agents_called),
        "checks": {k: v for k, v in checks},
        "answer_length": len(answer),
    }


def main():
    # Health check
    print("Checking server health...")
    try:
        r = requests.get(f"{BASE_URL}/health", timeout=5)
        info = r.json()
        print(f"Server: {info.get('agent', '?')} v{info.get('version', '?')} — {info.get('status', '?')}")
    except Exception as e:
        print(f"Server not reachable: {e}")
        sys.exit(1)

    # Determine which tests to run
    if len(sys.argv) > 1:
        ids = [a.upper() for a in sys.argv[1:]]
        tests = [t for t in TESTS if t["id"] in ids]
        if not tests:
            print(f"No tests match IDs: {ids}")
            print(f"Available: {[t['id'] for t in TESTS]}")
            sys.exit(1)
    else:
        tests = TESTS

    print(f"\nRunning {len(tests)} tests...\n")
    total_start = time.time()
    results = []

    for test in tests:
        result = run_test(test)
        results.append(result)

    total_elapsed = time.time() - total_start

    # ── Summary ────────────────────────────────────────────────────────────
    print(f"\n{'='*70}")
    print(f"  TEST SUMMARY")
    print(f"{'='*70}")
    print(f"  Total time: {total_elapsed:.1f}s")
    print()

    # Group by domain
    for domain in ["Finance", "NetworkOps", "Cross-Domain"]:
        domain_results = [r for r in results if r.get("domain") == domain]
        if not domain_results:
            continue
        passed = sum(1 for r in domain_results if r["status"] == "PASS")
        total = len(domain_results)
        print(f"  {domain}: {passed}/{total} passed")
        for r in domain_results:
            icon = {"PASS": "✓", "WARN": "⚠", "TIMEOUT": "✗", "ERROR": "✗"}.get(r["status"], "?")
            agents = ", ".join(r.get("agents_called", []))
            print(f"    {icon} [{r['id']}] {r['status']} ({r['elapsed']:.1f}s) → {agents}")
        print()

    # Overall
    passed = sum(1 for r in results if r["status"] == "PASS")
    warned = sum(1 for r in results if r["status"] == "WARN")
    failed = sum(1 for r in results if r["status"] in ("TIMEOUT", "ERROR"))
    total = len(results)
    print(f"  Overall: {passed} passed, {warned} warnings, {failed} failed — {total} total")
    print(f"{'='*70}")

    # Exit code
    if failed > 0:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
