"""
NetBridge Analytics — Synthetic Data Generator
Generates medium-scale demo data for Finance (semantic model) and Network Ops (lakehouse) domains.
Ensures referential integrity across all datasets via shared circuit_id and customer_id keys.
"""

import csv
import os
import random
import uuid
from datetime import datetime, timedelta
from pathlib import Path

# ── Configuration ──────────────────────────────────────────────────────────────

OUTPUT_DIR = Path(__file__).parent / "output"
SEED = 42
random.seed(SEED)

# Date ranges
START_DATE = datetime(2024, 1, 1)
END_DATE = datetime(2025, 12, 31)

# ── Reference Data ─────────────────────────────────────────────────────────────

REGIONS = [
    {"region_id": "REG-001", "region_name": "Northeast", "region_code": "NE", "timezone": "America/New_York"},
    {"region_id": "REG-002", "region_name": "Southeast", "region_code": "SE", "timezone": "America/New_York"},
    {"region_id": "REG-003", "region_name": "Midwest", "region_code": "MW", "timezone": "America/Chicago"},
    {"region_id": "REG-004", "region_name": "Southwest", "region_code": "SW", "timezone": "America/Denver"},
    {"region_id": "REG-005", "region_name": "West", "region_code": "WE", "timezone": "America/Los_Angeles"},
    {"region_id": "REG-006", "region_name": "Northwest", "region_code": "NW", "timezone": "America/Los_Angeles"},
    {"region_id": "REG-007", "region_name": "Central", "region_code": "CT", "timezone": "America/Chicago"},
    {"region_id": "REG-008", "region_name": "Mid-Atlantic", "region_code": "MA", "timezone": "America/New_York"},
]

SLA_TIERS = [
    {"sla_tier_id": "SLA-001", "tier_name": "Platinum", "uptime_pct": 99.999, "credit_multiplier": 3.0, "mttr_target_hours": 1, "monthly_premium": 5000},
    {"sla_tier_id": "SLA-002", "tier_name": "Gold", "uptime_pct": 99.99, "credit_multiplier": 2.0, "mttr_target_hours": 2, "monthly_premium": 2500},
    {"sla_tier_id": "SLA-003", "tier_name": "Silver", "uptime_pct": 99.95, "credit_multiplier": 1.5, "mttr_target_hours": 4, "monthly_premium": 1000},
    {"sla_tier_id": "SLA-004", "tier_name": "Bronze", "uptime_pct": 99.9, "credit_multiplier": 1.0, "mttr_target_hours": 8, "monthly_premium": 500},
    {"sla_tier_id": "SLA-005", "tier_name": "Basic", "uptime_pct": 99.5, "credit_multiplier": 0.5, "mttr_target_hours": 24, "monthly_premium": 0},
]

COMPANY_PREFIXES = [
    "Apex", "Beacon", "Cascade", "Delta", "Evergreen", "Falcon", "Granite",
    "Harbor", "Iron", "Jade", "Keystone", "Liberty", "Meridian", "Nova",
    "Olympus", "Pinnacle", "Quantum", "Ridge", "Summit", "Titan", "Unity",
    "Vertex", "Westfield", "Zenith", "Alpine", "BlueStar", "Crown", "Drake",
    "Eclipse", "Frontier", "Globe", "Highland", "Ignite", "Jupiter", "Kestrel",
    "Lakeview", "Metro", "Northwind", "Orion", "Pacific", "Quest", "Redwood",
    "Sierra", "Trident", "Urban", "Valor", "Windward", "Xceed", "Yarrow", "Zephyr",
]

COMPANY_SUFFIXES = [
    "Industries", "Corp", "Systems", "Solutions", "Technologies", "Group",
    "Holdings", "Enterprises", "Services", "Networks", "Digital", "Partners",
    "Global", "Capital", "Financial", "Healthcare", "Logistics", "Manufacturing",
    "Consulting", "Analytics",
]

BANDWIDTH_OPTIONS = ["100 Mbps", "200 Mbps", "500 Mbps", "1 Gbps", "2 Gbps", "5 Gbps", "10 Gbps"]
CIRCUIT_TYPES = ["MPLS", "Ethernet", "Dark Fiber", "Broadband", "SD-WAN", "Wavelength"]
INVOICE_STATUSES = ["Paid", "Paid", "Paid", "Paid", "Outstanding", "Outstanding", "Overdue", "Disputed"]
INCIDENT_PRIORITIES = ["P1-Critical", "P2-High", "P3-Medium", "P4-Low"]
INCIDENT_STATUSES = ["Open", "In Progress", "Resolved", "Closed"]
ROOT_CAUSES = [
    "Fiber Cut", "Hardware Failure", "Power Outage", "Software Bug",
    "Configuration Error", "Capacity Exceeded", "Weather Event",
    "Third-Party Provider", "Planned Maintenance", "DDoS Attack",
    "Routing Issue", "DNS Failure",
]
CHANGE_TYPES = ["Maintenance Window", "Firmware Upgrade", "Capacity Upgrade", "Configuration Change", "Emergency Fix", "Decommission"]


# ── Helper Functions ───────────────────────────────────────────────────────────

def random_date(start: datetime, end: datetime) -> datetime:
    delta = end - start
    return start + timedelta(seconds=random.randint(0, int(delta.total_seconds())))


def random_date_str(start: datetime, end: datetime) -> str:
    return random_date(start, end).strftime("%Y-%m-%d")


def random_datetime_str(start: datetime, end: datetime) -> str:
    return random_date(start, end).strftime("%Y-%m-%d %H:%M:%S")


def write_csv(filename: str, rows: list[dict]):
    filepath = OUTPUT_DIR / filename
    if not rows:
        return
    with open(filepath, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"  ✓ {filename}: {len(rows)} rows")


# ── Generators ─────────────────────────────────────────────────────────────────

def generate_customers(count: int = 200) -> list[dict]:
    customers = []
    used_names = set()
    for i in range(count):
        while True:
            name = f"{random.choice(COMPANY_PREFIXES)} {random.choice(COMPANY_SUFFIXES)}"
            if name not in used_names:
                used_names.add(name)
                break
        region = random.choice(REGIONS)
        contract_start = random_date(datetime(2019, 1, 1), datetime(2024, 6, 1))
        contract_end = contract_start + timedelta(days=random.choice([365, 730, 1095, 1825]))
        customers.append({
            "customer_id": f"CUST-{i+1:04d}",
            "customer_name": name,
            "region_id": region["region_id"],
            "region_name": region["region_name"],
            "industry": random.choice([
                "Financial Services", "Healthcare", "Manufacturing", "Retail",
                "Technology", "Energy", "Government", "Education", "Media",
                "Transportation", "Hospitality", "Telecommunications",
            ]),
            "tier": random.choice(["Enterprise", "Mid-Market", "SMB"]),
            "contract_start_date": contract_start.strftime("%Y-%m-%d"),
            "contract_end_date": contract_end.strftime("%Y-%m-%d"),
            "account_manager": random.choice([
                "Sarah Chen", "Marcus Johnson", "Emily Rodriguez", "David Kim",
                "Lisa Patel", "James Wilson", "Ana Martinez", "Robert Taylor",
                "Michelle Lee", "Thomas Brown",
            ]),
            "is_active": random.choices([True, False], weights=[92, 8])[0],
        })
    return customers


def generate_circuits(customers: list[dict], count: int = 1500) -> list[dict]:
    circuits = []
    for i in range(count):
        customer = random.choice(customers)
        sla = random.choice(SLA_TIERS)
        bandwidth = random.choice(BANDWIDTH_OPTIONS)
        circuit_type = random.choice(CIRCUIT_TYPES)

        # Higher bandwidth / better SLA = higher MRR
        bw_multiplier = {"100 Mbps": 1, "200 Mbps": 1.5, "500 Mbps": 2.5, "1 Gbps": 4, "2 Gbps": 7, "5 Gbps": 12, "10 Gbps": 20}
        base_mrr = random.uniform(800, 2000)
        mrr = round(base_mrr * bw_multiplier.get(bandwidth, 1) + sla["monthly_premium"], 2)

        install_date = random_date(datetime(2019, 6, 1), datetime(2024, 12, 1))
        circuits.append({
            "circuit_id": f"CKT-{i+1:05d}",
            "customer_id": customer["customer_id"],
            "customer_name": customer["customer_name"],
            "region_id": customer["region_id"],
            "region_name": customer["region_name"],
            "circuit_type": circuit_type,
            "bandwidth": bandwidth,
            "sla_tier_id": sla["sla_tier_id"],
            "sla_tier_name": sla["tier_name"],
            "monthly_recurring_revenue": mrr,
            "install_date": install_date.strftime("%Y-%m-%d"),
            "status": random.choices(["Active", "Active", "Active", "Inactive", "Pending"], weights=[80, 5, 5, 7, 3])[0],
            "location_a": f"{random.choice(['DC', 'Office', 'Campus', 'Branch', 'HQ'])} - {customer['region_name']}",
            "location_b": f"POP - {customer['region_name']}",
        })
    return circuits


def generate_invoices(circuits: list[dict], count: int = 5000) -> list[dict]:
    invoices = []
    for i in range(count):
        circuit = random.choice(circuits)
        invoice_date = random_date(START_DATE, END_DATE)
        due_date = invoice_date + timedelta(days=30)
        status = random.choice(INVOICE_STATUSES)

        amount = circuit["monthly_recurring_revenue"]
        # Add some variation (usage charges, one-time fees)
        amount = round(amount * random.uniform(0.95, 1.15), 2)

        payment_date = None
        days_to_pay = None
        if status == "Paid":
            days_to_pay = random.choices(
                [random.randint(1, 25), random.randint(26, 35), random.randint(36, 60), random.randint(61, 120)],
                weights=[60, 25, 10, 5],
            )[0]
            payment_date = (invoice_date + timedelta(days=days_to_pay)).strftime("%Y-%m-%d")

        invoices.append({
            "invoice_id": f"INV-{i+1:06d}",
            "circuit_id": circuit["circuit_id"],
            "customer_id": circuit["customer_id"],
            "customer_name": circuit["customer_name"],
            "invoice_date": invoice_date.strftime("%Y-%m-%d"),
            "due_date": due_date.strftime("%Y-%m-%d"),
            "amount": amount,
            "tax_amount": round(amount * 0.08, 2),
            "total_amount": round(amount * 1.08, 2),
            "status": status,
            "payment_date": payment_date or "",
            "days_to_pay": days_to_pay or "",
            "billing_period": invoice_date.strftime("%Y-%m"),
        })
    return invoices


def generate_credits(circuits: list[dict], incidents: list[dict], count: int = 500) -> list[dict]:
    credits = []
    # Pick incidents that could trigger SLA credits (P1/P2 resolved incidents)
    eligible_incidents = [inc for inc in incidents if inc["priority"] in ("P1-Critical", "P2-High") and inc["status"] in ("Resolved", "Closed")]
    chosen_incidents = random.sample(eligible_incidents, min(count, len(eligible_incidents)))

    for i, incident in enumerate(chosen_incidents):
        circuit = next((c for c in circuits if c["circuit_id"] == incident["circuit_id"]), None)
        if not circuit:
            continue
        sla = next((s for s in SLA_TIERS if s["sla_tier_id"] == circuit["sla_tier_id"]), None)
        if not sla:
            continue

        # Credit = MRR * credit_multiplier * severity factor * duration factor
        duration_hours = float(incident.get("mttr_hours", 4))
        severity_factor = 2.0 if incident["priority"] == "P1-Critical" else 1.0
        credit_amount = round(
            circuit["monthly_recurring_revenue"] * sla["credit_multiplier"] * severity_factor * (duration_hours / 720) * random.uniform(0.8, 1.2),
            2,
        )

        credits.append({
            "credit_id": f"CRD-{i+1:05d}",
            "circuit_id": circuit["circuit_id"],
            "customer_id": circuit["customer_id"],
            "customer_name": circuit["customer_name"],
            "incident_id": incident["incident_id"],
            "sla_tier_id": circuit["sla_tier_id"],
            "sla_tier_name": circuit["sla_tier_name"],
            "credit_amount": credit_amount,
            "credit_date": incident.get("resolved_at", random_date_str(START_DATE, END_DATE)),
            "reason": f"SLA breach - {incident['priority']} incident, {duration_hours:.1f}h resolution",
            "status": random.choice(["Approved", "Approved", "Approved", "Pending", "Applied"]),
            "approved_by": random.choice(["Sarah Chen", "Marcus Johnson", "Emily Rodriguez", "Auto-Approved"]),
        })
    return credits


def generate_incidents(circuits: list[dict], count: int = 3000) -> list[dict]:
    incidents = []
    for i in range(count):
        circuit = random.choice(circuits)
        priority = random.choices(INCIDENT_PRIORITIES, weights=[5, 15, 45, 35])[0]
        status = random.choices(INCIDENT_STATUSES, weights=[8, 12, 40, 40])[0]

        created_at = random_date(START_DATE, END_DATE)

        # MTTR based on priority
        if priority == "P1-Critical":
            mttr_hours = round(random.uniform(0.25, 6), 2)
        elif priority == "P2-High":
            mttr_hours = round(random.uniform(1, 12), 2)
        elif priority == "P3-Medium":
            mttr_hours = round(random.uniform(4, 48), 2)
        else:
            mttr_hours = round(random.uniform(8, 168), 2)

        resolved_at = ""
        if status in ("Resolved", "Closed"):
            resolved_at = (created_at + timedelta(hours=mttr_hours)).strftime("%Y-%m-%d %H:%M:%S")

        incidents.append({
            "incident_id": f"INC-{i+1:06d}",
            "circuit_id": circuit["circuit_id"],
            "customer_id": circuit["customer_id"],
            "customer_name": circuit["customer_name"],
            "region_id": circuit["region_id"],
            "region_name": circuit["region_name"],
            "priority": priority,
            "status": status,
            "title": f"{random.choice(ROOT_CAUSES)} - {circuit['circuit_type']} {circuit['bandwidth']}",
            "root_cause": random.choice(ROOT_CAUSES),
            "created_at": created_at.strftime("%Y-%m-%d %H:%M:%S"),
            "resolved_at": resolved_at,
            "mttr_hours": mttr_hours if status in ("Resolved", "Closed") else "",
            "assigned_team": random.choice(["NOC Tier 1", "NOC Tier 2", "Field Services", "Engineering", "Vendor Support"]),
            "impact_level": random.choice(["Single Circuit", "Multi-Circuit", "Regional", "Network-Wide"]),
            "affected_services": random.choice(["Data", "Voice", "Video", "All Services"]),
        })
    return incidents


def generate_outages(circuits: list[dict], count: int = 800) -> list[dict]:
    outages = []
    for i in range(count):
        circuit = random.choice(circuits)
        start_time = random_date(START_DATE, END_DATE)
        duration_minutes = random.choices(
            [random.randint(5, 30), random.randint(31, 120), random.randint(121, 480), random.randint(481, 1440)],
            weights=[30, 40, 20, 10],
        )[0]
        end_time = start_time + timedelta(minutes=duration_minutes)

        outages.append({
            "outage_id": f"OUT-{i+1:05d}",
            "circuit_id": circuit["circuit_id"],
            "customer_id": circuit["customer_id"],
            "customer_name": circuit["customer_name"],
            "region_id": circuit["region_id"],
            "region_name": circuit["region_name"],
            "start_time": start_time.strftime("%Y-%m-%d %H:%M:%S"),
            "end_time": end_time.strftime("%Y-%m-%d %H:%M:%S"),
            "duration_minutes": duration_minutes,
            "root_cause": random.choice(ROOT_CAUSES),
            "severity": random.choices(["Critical", "Major", "Minor"], weights=[15, 35, 50])[0],
            "customers_impacted": random.randint(1, 50),
            "is_planned": random.choices([True, False], weights=[15, 85])[0],
            "resolution_notes": random.choice([
                "Fiber splice completed", "Hardware replaced", "Configuration rollback applied",
                "Vendor escalated and resolved", "Rerouted traffic via backup path",
                "Power restored by utility provider", "Software patch applied",
                "Traffic engineering adjustment", "BGP session reset", "Firewall rule corrected",
            ]),
        })
    return outages


def generate_circuit_telemetry(circuits: list[dict], count: int = 10000) -> list[dict]:
    telemetry = []
    # Generate daily snapshots for a sample of circuits
    sample_circuits = random.sample(circuits, min(200, len(circuits)))

    for i in range(count):
        circuit = random.choice(sample_circuits)
        snapshot_date = random_date_str(START_DATE, END_DATE)

        # Most circuits are healthy; some have issues
        is_degraded = random.random() < 0.08
        telemetry.append({
            "telemetry_id": f"TEL-{i+1:06d}",
            "circuit_id": circuit["circuit_id"],
            "customer_id": circuit["customer_id"],
            "region_id": circuit["region_id"],
            "snapshot_date": snapshot_date,
            "latency_ms": round(random.uniform(1, 15) if not is_degraded else random.uniform(50, 500), 2),
            "packet_loss_pct": round(random.uniform(0, 0.05) if not is_degraded else random.uniform(1, 15), 4),
            "jitter_ms": round(random.uniform(0.1, 3) if not is_degraded else random.uniform(10, 100), 2),
            "availability_pct": round(random.uniform(99.95, 100) if not is_degraded else random.uniform(85, 99.5), 4),
            "bandwidth_utilization_pct": round(random.uniform(10, 75) if not is_degraded else random.uniform(80, 100), 2),
            "error_count": 0 if not is_degraded else random.randint(10, 500),
            "status": "Healthy" if not is_degraded else random.choice(["Degraded", "Critical"]),
        })
    return telemetry


def generate_change_requests(circuits: list[dict], count: int = 600) -> list[dict]:
    changes = []
    for i in range(count):
        circuit = random.choice(circuits)
        change_type = random.choice(CHANGE_TYPES)
        requested_date = random_date(START_DATE, END_DATE)
        scheduled_date = requested_date + timedelta(days=random.randint(3, 21))
        status = random.choices(
            ["Completed", "Completed", "Scheduled", "In Progress", "Cancelled", "Failed"],
            weights=[40, 20, 15, 10, 10, 5],
        )[0]

        duration_hours = round(random.uniform(0.5, 8), 1)

        changes.append({
            "change_request_id": f"CHG-{i+1:05d}",
            "circuit_id": circuit["circuit_id"],
            "customer_id": circuit["customer_id"],
            "customer_name": circuit["customer_name"],
            "region_id": circuit["region_id"],
            "region_name": circuit["region_name"],
            "change_type": change_type,
            "description": f"{change_type} for {circuit['circuit_type']} circuit {circuit['bandwidth']}",
            "requested_date": requested_date.strftime("%Y-%m-%d"),
            "scheduled_date": scheduled_date.strftime("%Y-%m-%d"),
            "status": status,
            "duration_hours": duration_hours,
            "requires_outage": random.choices([True, False], weights=[30, 70])[0],
            "approved_by": random.choice(["Change Board", "Auto-Approved", "NOC Manager", "VP Engineering"]),
            "risk_level": random.choice(["Low", "Medium", "High"]),
        })
    return changes


# ── Main ───────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("  NetBridge Analytics — Synthetic Data Generator")
    print("=" * 60)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # ── Reference data ──
    print("\n📋 Reference Data:")
    write_csv("regions.csv", REGIONS)
    write_csv("sla_tiers.csv", SLA_TIERS)

    # ── Finance domain (semantic model) ──
    print("\n💰 Finance Domain (Semantic Model):")
    customers = generate_customers(200)
    write_csv("customers.csv", customers)

    circuits = generate_circuits(customers, 1500)
    write_csv("circuits.csv", circuits)

    # Generate incidents first (credits depend on them)
    print("\n🔧 Network Ops Domain (Lakehouse):")
    incidents = generate_incidents(circuits, 3000)
    write_csv("incidents.csv", incidents)

    # Back to finance
    print("\n💰 Finance Domain (continued):")
    invoices = generate_invoices(circuits, 5000)
    write_csv("invoices.csv", invoices)

    credits = generate_credits(circuits, incidents, 500)
    write_csv("credits.csv", credits)

    # ── Network ops domain (lakehouse) ──
    print("\n🔧 Network Ops Domain (continued):")
    outages = generate_outages(circuits, 800)
    write_csv("outages.csv", outages)

    telemetry = generate_circuit_telemetry(circuits, 10000)
    write_csv("circuit_telemetry.csv", telemetry)

    change_requests = generate_change_requests(circuits, 600)
    write_csv("change_requests.csv", change_requests)

    # ── Summary ──
    print("\n" + "=" * 60)
    print("  ✅ Data generation complete!")
    print(f"  📁 Output directory: {OUTPUT_DIR}")
    print("=" * 60)
    print("\n  Finance Domain (Semantic Model):")
    print(f"    • customers.csv:    {len(customers)} rows")
    print(f"    • circuits.csv:     {len(circuits)} rows")
    print(f"    • invoices.csv:     {len(invoices)} rows")
    print(f"    • sla_tiers.csv:    {len(SLA_TIERS)} rows")
    print(f"    • credits.csv:      {len(credits)} rows")
    print("\n  Network Ops Domain (Lakehouse):")
    print(f"    • incidents.csv:    {len(incidents)} rows")
    print(f"    • outages.csv:      {len(outages)} rows")
    print(f"    • circuit_telemetry.csv: {len(telemetry)} rows")
    print(f"    • change_requests.csv:   {len(change_requests)} rows")
    print(f"    • regions.csv:      {len(REGIONS)} rows")
    print(f"\n  Shared keys: {len(customers)} customers, {len(circuits)} circuits")


if __name__ == "__main__":
    main()
