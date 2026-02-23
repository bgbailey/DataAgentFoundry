set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os, requests
from azure.identity import DefaultAzureCredential

cred = DefaultAzureCredential()
token = cred.get_token("https://api.fabric.microsoft.com/.default")
headers = {"Authorization": f"Bearer {token.token}"}

workspace_id = os.environ.get("FABRIC_WORKSPACE_ID", "c234c31f-f732-4875-93aa-25adfc70f703")

# Check workspace access
r = requests.get(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace_id}", headers=headers)
print(f"Workspace access: {r.status_code}")
if r.ok:
    ws = r.json()
    print(f"  Name: {ws.get('displayName')}, Type: {ws.get('type')}")

# List items in workspace to see the semantic model and lakehouse
r2 = requests.get(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace_id}/items", headers=headers)
print(f"\nItems: {r2.status_code}")
if r2.ok:
    items = r2.json().get("value", [])
    for item in items:
        print(f"  {item.get('type'):25s} | {item.get('displayName'):40s} | {item.get('id')}")

# Try to query the semantic model directly via DAX
fin_agent_id = os.environ.get("FABRIC_FINANCE_AGENT_ID", "1e604743-65fb-40ab-9d9a-71604d6aebd8")
r3 = requests.get(f"https://api.fabric.microsoft.com/v1/workspaces/{workspace_id}/datamarts", headers=headers)
print(f"\nDatamarts: {r3.status_code} {r3.text[:300] if not r3.ok else ''}")
PYEOF