set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os, time
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import ListSortOrder, MessageRole, RunStatus

endpoint = os.environ["FOUNDRY_PROJECT_ENDPOINT"]
agent_id = "asst_tfo7GLzWVoqQ1YxZXy8WK1nb"
question = "How many total incidents are there and what is the average MTTR?"

client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())
agent = client.get_agent(agent_id=agent_id)
print(f"Agent: {agent.id} | {agent.name}")

thread = client.threads.create()
client.messages.create(thread_id=thread.id, role="user", content=question)
run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

elapsed = 0
while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS):
    time.sleep(2)
    elapsed += 2
    run = client.runs.get(thread_id=thread.id, run_id=run.id)

print(f"Final: {run.status} ({elapsed}s) | last_error={run.last_error}")

# Check tool output
steps = list(client.run_steps.list(thread_id=thread.id, run_id=run.id))
for step in steps:
    sd = step.step_details
    if hasattr(sd, 'tool_calls'):
        for tc in sd.tool_calls:
            for attr in ['microsoft_fabric']:
                if hasattr(tc, attr):
                    out = str(getattr(getattr(tc, attr), 'output', ''))
                    print(f"  fabric output ({len(out)} chars): {out[:400]}")

msgs = list(client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=2))
for msg in msgs:
    for part in msg.content:
        if hasattr(part, 'text'):
            print(f"\n[{msg.role}] {part.text.value[:500]}")
PYEOF