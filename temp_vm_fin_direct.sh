set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os, time, json
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import ListSortOrder, MessageRole, RunStatus

endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
agent_id = "asst_jhAWHCJZDzJcSOPhCiKRSxl0"
question = "What are the top 3 customers by total outstanding invoice amount?"

client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())
agent = client.get_agent(agent_id=agent_id)
print(f"Agent: {agent.id} | {agent.name}")
print(f"Tools count: {len(agent.tools or [])}")
for t in (agent.tools or []):
    ttype = t.get('type') if isinstance(t, dict) else getattr(t, 'type', str(t))
    print(f"  tool type: {ttype}")
    # Dump the full tool def
    if isinstance(t, dict):
        print(f"  tool def: {json.dumps(t, indent=2)[:500]}")
    else:
        print(f"  tool repr: {repr(t)[:500]}")

thread = client.threads.create()
client.messages.create(thread_id=thread.id, role="user", content=question)
run = client.runs.create(thread_id=thread.id, agent_id=agent.id)
print(f"\nRun {run.id} started | thread {thread.id}")

elapsed = 0
while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS):
    time.sleep(2)
    elapsed += 2
    run = client.runs.get(thread_id=thread.id, run_id=run.id)
    if elapsed % 10 == 0:
        print(f"  [{elapsed}s] {run.status}")

print(f"\nFinal: {run.status} ({elapsed}s) | last_error={run.last_error}")

# Run steps
steps = list(client.run_steps.list(thread_id=thread.id, run_id=run.id))
for step in steps:
    sd = step.step_details
    print(f"\nStep type={step.type} status={step.status}")
    if hasattr(sd, 'tool_calls'):
        for tc in sd.tool_calls:
            print(f"  tool_call type={tc.type}")
            # Try to dump all attrs
            for attr in dir(tc):
                if attr.startswith('_') or attr in ('type', 'id', 'as_dict', 'clear',
                    'copy', 'items', 'keys', 'values', 'popitem', 'setdefault',
                    'get', 'pop', 'update', 'fromkeys'):
                    continue
                val = getattr(tc, attr, None)
                if val is not None and not callable(val):
                    print(f"    {attr} = {str(val)[:300]}")

# Messages
msgs = list(client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=2))
for msg in msgs:
    for part in msg.content:
        if hasattr(part, 'text'):
            print(f"\n[{msg.role}] {part.text.value[:600]}")
PYEOF