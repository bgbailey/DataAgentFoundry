set -e
cd /home/azureuser/DataAgentFoundry
set -a
. ./.env
set +a
. .venv/bin/activate
cd orchestrator
python -u - <<'PY'
import os
from collections import defaultdict
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient

endpoint = os.environ.get('FOUNDRY_PROJECT_ENDPOINT') or os.environ.get('AZURE_AI_PROJECT_ENDPOINT') or os.environ.get('AZURE_AI_AGENTS_ENDPOINT')
client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())

agents = list(client.list_agents(limit=100))
rows = []
for a in agents:
    rows.append({
        'id': a.id,
        'name': a.name,
        'created_at': getattr(a, 'created_at', 0) or 0,
    })

rows.sort(key=lambda r: r['created_at'], reverse=True)
by_name = defaultdict(list)
for r in rows:
    if r['name'] and r['name'].startswith('NetBridge'):
        by_name[r['name']].append(r)

to_delete = []
print('--- KEEP/DELETE PLAN ---')
for name, items in by_name.items():
    keep = items[0]
    print(f"KEEP  {name}: {keep['id']} ({keep['created_at']})")
    for stale in items[1:]:
        print(f"DELETE {name}: {stale['id']} ({stale['created_at']})")
        to_delete.append(stale['id'])

print(f"DELETE_COUNT={len(to_delete)}")
for agent_id in to_delete:
    try:
        client.delete_agent(agent_id)
        print(f"DELETED {agent_id}")
    except Exception as e:
        print(f"DELETE_FAILED {agent_id}: {e}")
PY