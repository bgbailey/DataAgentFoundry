set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os, json, time
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import ListSortOrder, MessageRole, RunStatus

endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
netops_id = os.environ.get("NETWORKOPS_AGENT_ID", "asst_tfo7GLzWVoqQ1YxZXy8WK1nb")

client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())

# === Test NetworkOps ===
agent = client.get_agent(agent_id=netops_id)
print(f"Agent: {agent.id} | {agent.name}")
print(f"Tools: {[t['type'] if isinstance(t,dict) else getattr(t,'type',str(t)) for t in (agent.tools or [])]}")

thread = client.threads.create()
client.messages.create(thread_id=thread.id, role="user", content="How many open incidents are there?")
run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

elapsed = 0
while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS):
    time.sleep(2)
    elapsed += 2
    run = client.runs.get(thread_id=thread.id, run_id=run.id)

print(f"Final status: {run.status} | Last error: {run.last_error}")

steps = client.run_steps.list(thread_id=thread.id, run_id=run.id)
for step in steps:
    print(f"\nStep: type={step.type}, status={step.status}")
    sd = step.step_details
    if hasattr(sd, 'tool_calls'):
        for tc in sd.tool_calls:
            print(f"  Tool call: type={tc.type}")
            if hasattr(tc, 'fabric_dataagent'):
                out = str(getattr(tc.fabric_dataagent, 'output', ''))
                print(f"    Output length: {len(out)}")
                print(f"    Output (first 500): {out[:500]}")
            # Try other attribute names
            for attr in ['microsoft_fabric', 'fabric']:
                if hasattr(tc, attr):
                    out2 = str(getattr(getattr(tc, attr), 'output', ''))
                    print(f"    {attr} output length: {len(out2)}")
                    print(f"    {attr} output (first 300): {out2[:300]}")

msgs = client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=2)
for msg in msgs:
    for part in msg.content:
        if hasattr(part, 'text'):
            print(f"\n[{msg.role}] {part.text.value[:500]}")
PYEOF