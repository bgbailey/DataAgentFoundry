set -e
cd /home/azureuser/DataAgentFoundry
set -a
. ./.env
set +a
. .venv/bin/activate
cd orchestrator
python -u - <<'PY'
import os
from datetime import datetime
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient

endpoint = os.environ.get('FOUNDRY_PROJECT_ENDPOINT') or os.environ.get('AZURE_AI_PROJECT_ENDPOINT') or os.environ.get('AZURE_AI_AGENTS_ENDPOINT')
client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())

rows = []
for a in client.list_agents(limit=200):
    created = getattr(a, 'created_at', None)
    rows.append({
        'id': a.id,
        'name': a.name,
        'model': getattr(a, 'model', ''),
        'created_at': created,
        'tools': [getattr(t, 'type', str(t)) for t in (getattr(a, 'tools', None) or [])],
    })

rows.sort(key=lambda r: r['created_at'] or 0, reverse=True)
print('TOTAL_AGENTS=', len(rows))
for r in rows:
    print(f"{r['created_at']} | {r['name']} | {r['id']} | tools={','.join(r['tools'])}")

# keep newest by name for NetBridge* only
from collections import defaultdict
by_name = defaultdict(list)
for r in rows:
    if r['name'] and r['name'].startswith('NetBridge'):
        by_name[r['name']].append(r)

print('--- DUPLICATES_CANDIDATES ---')
for name, items in by_name.items():
    if len(items) > 1:
        keep = items[0]
        print(f"KEEP {name}: {keep['id']} ({keep['created_at']})")
        for stale in items[1:]:
            print(f"DELETE {name}: {stale['id']} ({stale['created_at']})")
PY