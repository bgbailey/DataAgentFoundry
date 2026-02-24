"""
NetBridge Analytics — Demo Query Test Harness
Runs every example query from the frontend landing page.
Validates answers and breaks out timing: agent data retrieval vs orchestrator overhead.
"""

import json
import sys
import time
import requests

BASE_URL = "http://localhost:8000"
TIMEOUT = 300  # seconds per query


# ── The 6 demo queries exactly as shown on the frontend ────────────────────────

DEMO_QUERIES = [
    {
        "id": "D1",
        "domain": "Cross-Domain",
        "query": "Which root causes of network incidents are costing us the most in SLA credits? Show total credit amount, average MTTR, and affected customer count per root cause.",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["$", "root cause"],
    },
    {
        "id": "D2",
        "domain": "Cross-Domain",
        "query": "Build a risk scorecard for our top 5 revenue customers: combine their financial exposure (outstanding AR, credits issued) with their network reliability (incident count, average MTTR, outage hours). Flag any needing executive attention.",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["CUST", "risk"],
    },
    {
        "id": "D3",
        "domain": "Cross-Domain",
        "query": "If we reduced average MTTR by 20%, estimate how many SLA breaches would have been prevented and the annual credit savings. Break down by SLA tier.",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["$", "tier"],
    },
    {
        "id": "D4",
        "domain": "Cross-Domain",
        "query": "Identify circuits with degraded telemetry health (high latency or packet loss) that belong to Platinum or Gold SLA tier customers. What's the total MRR at risk and potential credit exposure?",
        "expect_agents": ["Finance Agent", "NetworkOps Agent"],
        "expect_keywords": ["$", "circuit"],
    },
    {
        "id": "D5",
        "domain": "NetworkOps",
        "query": "For resolved P1-Critical incidents in the West region, what is the average MTTR? Show the top 5 slowest incidents.",
        "expect_agents": ["NetworkOps Agent"],
        "expect_keywords": ["MTTR", "hour"],
    },
    {
        "id": "D6",
        "domain": "Finance",
        "query": "Which customers have the highest outstanding AR over 90 days? Show amounts and days outstanding.",
        "expect_agents": ["Finance Agent"],
        "expect_keywords": ["$"],
    },
]


# ── Runner ─────────────────────────────────────────────────────────────────────

def run_test(test: dict) -> dict:
    """Run a single demo query and return structured results."""
    test_id = test["id"]
    print(f"\n{'='*80}")
    print(f"  [{test_id}] {test['domain']}")
    print(f"  Q: {test['query']}")
    print(f"{'='*80}")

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
        return {"id": test_id, "domain": test["domain"], "status": "TIMEOUT", "elapsed": elapsed}
    except Exception as e:
        elapsed = time.time() - start
        print(f"  ✗ ERROR: {e}")
        return {"id": test_id, "domain": test["domain"], "status": "ERROR", "elapsed": elapsed, "error": str(e)}

    answer = data.get("response", data.get("answer", ""))
    trace = data.get("reasoning_trace", [])
    metadata = data.get("metadata", {})
    timing = metadata.get("timing", {})
    agents_called = set()

    # Parse trace for agent names
    for step in trace:
        detail = step.get("detail", "")
        agent = step.get("agent", "")
        if "Finance Agent" in detail or agent == "Finance Agent":
            agents_called.add("Finance Agent")
        if "NetworkOps Agent" in detail or agent == "NetworkOps Agent":
            agents_called.add("NetworkOps Agent")

    # ── Timing Breakdown ──
    print(f"\n  ⏱  TIMING BREAKDOWN:")
    total = timing.get("total_seconds", elapsed)
    agent_data = timing.get("agent_data_seconds", 0)
    overhead = timing.get("orchestrator_overhead_seconds", 0)
    synth = timing.get("synthesis_seconds", 0)
    print(f"     Total wall clock:       {total:7.2f}s")
    print(f"     Agent data retrieval:   {agent_data:7.2f}s  ({agent_data/total*100:.0f}%)" if total > 0 else "")
    print(f"     Orchestrator overhead:  {overhead:7.2f}s  ({overhead/total*100:.0f}%)" if total > 0 else "")
    print(f"     └─ Synthesis step:      {synth:7.2f}s" if synth else "")

    # Per-agent timing from trace
    for step in trace:
        if step.get("type") == "routing" and step.get("duration_seconds"):
            agent_name = step.get("agent", "?")
            dur = step["duration_seconds"]
            print(f"     └─ {agent_name}:  {dur:7.2f}s")

    # ── Trace ──
    print(f"\n  Trace ({len(trace)} steps):")
    for step in trace:
        stage = step.get("stage", step.get("step", ""))
        title = step.get("title", "")
        detail = step.get("detail", "")
        if len(detail) > 150:
            detail = detail[:150] + "..."
        print(f"    [{stage}] {title}: {detail}")

    # ── Answer ──
    answer_preview = answer[:600] + "..." if len(answer) > 600 else answer
    print(f"\n  Answer ({len(answer)} chars):")
    for line in answer_preview.split("\n"):
        print(f"  {line}")

    # ── Validation ──
    checks = []

    # Check 1: Got a non-empty answer
    checks.append(("has_answer", bool(answer.strip())))

    # Check 2: Correct agents were called
    expected = set(test["expect_agents"])
    if expected.issubset(agents_called):
        checks.append(("correct_agents", True))
    else:
        missing = expected - agents_called
        checks.append(("correct_agents", False))
        print(f"  ⚠ Missing agents: {missing}")

    # Check 3: Expected keywords somewhere in answer
    answer_lower = answer.lower()
    missing_kw = [kw for kw in test["expect_keywords"] if kw.lower() not in answer_lower]
    if not missing_kw:
        checks.append(("keywords", True))
    else:
        checks.append(("keywords", False))
        print(f"  ⚠ Missing keywords: {missing_kw}")

    # Check 4: Reasoning trace is non-trivial
    checks.append(("has_trace", len(trace) >= 2))

    # Check 5: Answer has substantive content (>50 chars)
    checks.append(("substantive", len(answer.strip()) > 50))

    all_pass = all(v for _, v in checks)
    status = "PASS" if all_pass else "WARN"
    icon = "✓" if all_pass else "⚠"
    print(f"\n  {icon} {status} | {elapsed:.1f}s | Agents: {', '.join(sorted(agents_called)) or 'none'}")
    for name, ok in checks:
        print(f"    {'✓' if ok else '✗'} {name}")

    return {
        "id": test_id,
        "domain": test["domain"],
        "query": test["query"][:80],
        "status": status,
        "elapsed": round(elapsed, 2),
        "agents_called": sorted(agents_called),
        "checks": {k: v for k, v in checks},
        "answer_length": len(answer),
        "timing": timing,
    }


def main():
    # Health check
    print("Checking server health...")
    try:
        r = requests.get(f"{BASE_URL}/health", timeout=5)
        info = r.json()
        print(f"Server: {info.get('agent', '?')} v{info.get('version', '?')} — {info.get('status', '?')}")
        print(f"Model: {info.get('model', 'check orchestration_agent.py')}")
    except Exception as e:
        print(f"Server not reachable: {e}")
        sys.exit(1)

    # Determine which tests to run
    if len(sys.argv) > 1:
        ids = [a.upper() for a in sys.argv[1:]]
        tests = [t for t in DEMO_QUERIES if t["id"] in ids]
        if not tests:
            print(f"No tests match IDs: {ids}")
            print(f"Available: {[t['id'] for t in DEMO_QUERIES]}")
            sys.exit(1)
    else:
        tests = DEMO_QUERIES

    print(f"\nRunning {len(tests)} demo queries...\n")
    total_start = time.time()
    results = []

    for test in tests:
        result = run_test(test)
        results.append(result)

    total_elapsed = time.time() - total_start

    # ── Summary ────────────────────────────────────────────────────────────
    print(f"\n{'='*80}")
    print(f"  DEMO QUERY RESULTS")
    print(f"{'='*80}")

    # Results table
    print(f"\n  {'ID':<4} {'Domain':<14} {'Status':<6} {'Total':>7} {'Agent':>7} {'Overhead':>9}  Query")
    print(f"  {'─'*4} {'─'*14} {'─'*6} {'─'*7} {'─'*7} {'─'*9}  {'─'*40}")
    for r in results:
        t = r.get("timing", {})
        icon = {"PASS": "✓", "WARN": "⚠", "TIMEOUT": "✗", "ERROR": "✗"}.get(r["status"], "?")
        total = t.get("total_seconds", r["elapsed"])
        agent = t.get("agent_data_seconds", 0)
        overhead = t.get("orchestrator_overhead_seconds", 0)
        print(f"  {icon} {r['id']:<3} {r['domain']:<14} {r['status']:<6} {total:6.1f}s {agent:6.1f}s {overhead:7.1f}s  {r['query']}")

    # Aggregate timing
    all_timings = [r.get("timing", {}) for r in results if r.get("timing")]
    if all_timings:
        avg_total = sum(t.get("total_seconds", 0) for t in all_timings) / len(all_timings)
        avg_agent = sum(t.get("agent_data_seconds", 0) for t in all_timings) / len(all_timings)
        avg_overhead = sum(t.get("orchestrator_overhead_seconds", 0) for t in all_timings) / len(all_timings)
        total_agent_pct = (sum(t.get("agent_data_seconds", 0) for t in all_timings) /
                          sum(t.get("total_seconds", 1) for t in all_timings) * 100)

        print(f"\n  ⏱  TIMING ANALYSIS:")
        print(f"     Average total:      {avg_total:.1f}s")
        print(f"     Average agent data: {avg_agent:.1f}s ({total_agent_pct:.0f}% of total)")
        print(f"     Average overhead:   {avg_overhead:.1f}s ({100-total_agent_pct:.0f}% of total)")
        print(f"     Total wall clock:   {total_elapsed:.1f}s (sequential)")

    # Overall
    passed = sum(1 for r in results if r["status"] == "PASS")
    warned = sum(1 for r in results if r["status"] == "WARN")
    failed = sum(1 for r in results if r["status"] in ("TIMEOUT", "ERROR"))
    total = len(results)
    print(f"\n  Overall: {passed} passed, {warned} warnings, {failed} failed — {total} total")
    print(f"{'='*80}")

    sys.exit(1 if failed > 0 else 0)


if __name__ == "__main__":
    main()
