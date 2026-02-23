set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os, time, json, requests
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import ListSortOrder, MessageRole, RunStatus

endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
cred = DefaultAzureCredential()

# === Test 1: Retest finance sub-agent via SDK ===
print("=== TEST 1: Finance sub-agent via Foundry SDK ===")
agent_id = "asst_jhAWHCJZDzJcSOPhCiKRSxl0"
client = AgentsClient(endpoint=endpoint, credential=cred)
agent = client.get_agent(agent_id=agent_id)

thread = client.threads.create()
client.messages.create(thread_id=thread.id, role="user",
    content="What are the top 3 customers by total outstanding invoice amount?")
run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

elapsed = 0
while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS):
    time.sleep(2)
    elapsed += 2
    run = client.runs.get(thread_id=thread.id, run_id=run.id)

print(f"Status: {run.status} ({elapsed}s)")

# Get tool output
steps = list(client.run_steps.list(thread_id=thread.id, run_id=run.id))
for step in steps:
    sd = step.step_details
    if hasattr(sd, 'tool_calls'):
        for tc in sd.tool_calls:
            if hasattr(tc, 'microsoft_fabric'):
                out = str(getattr(tc.microsoft_fabric, 'output', ''))
                print(f"Fabric output ({len(out)} chars): {out[:500]}")

msgs = list(client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=1))
for msg in msgs:
    for part in msg.content:
        if hasattr(part, 'text'):
            print(f"Response: {part.text.value[:400]}")

# === Test 2: Direct semantic model query via XMLA/REST ===
print("\n=== TEST 2: Direct semantic model DAX query ===")
workspace_id = os.environ.get("FABRIC_WORKSPACE_ID", "c234c31f-f732-4875-93aa-25adfc70f703")
dataset_id = "1c19f0fe-cd55-4f11-8b84-0e33dbf5afed"  # NetBridge_Finance_SM

token = cred.get_token("https://analysis.windows.net/powerbi/api/.default")
headers = {"Authorization": f"Bearer {token.token}", "Content-Type": "application/json"}

# Try to execute a DAX query
dax_body = {
    "queries": [{"query": "EVALUATE TOPN(3, SUMMARIZE('invoices', 'invoices'[customer_id], \"Total\", SUM('invoices'[amount])), [Total], DESC)"}],
    "serializerSettings": {"includeNulls": True}
}

r = requests.post(
    f"https://api.powerbi.com/v1.0/myorg/groups/{workspace_id}/datasets/{dataset_id}/executeQueries",
    headers=headers,
    json=dax_body
)
print(f"DAX query status: {r.status_code}")
if r.ok:
    print(f"DAX result: {json.dumps(r.json(), indent=2)[:500]}")
else:
    print(f"DAX error: {r.text[:500]}")

# Also try listing datasets
r2 = requests.get(
    f"https://api.powerbi.com/v1.0/myorg/groups/{workspace_id}/datasets",
    headers={"Authorization": f"Bearer {token.token}"}
)
print(f"\nList datasets status: {r2.status_code}")
if r2.ok:
    for ds in r2.json().get("value", []):
        print(f"  {ds.get('name')} | {ds.get('id')} | configuredBy={ds.get('configuredBy','?')}")
else:
    print(f"List datasets error: {r2.text[:300]}")
PYEOF