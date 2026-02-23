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
agent_id = os.environ.get("FINANCE_AGENT_ID", "asst_jhAWHCJZDzJcSOPhCiKRSxl0")

client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())
agent = client.get_agent(agent_id=agent_id)
print(f"Agent: {agent.id} | {agent.name}")
print(f"Tools: {[t['type'] if isinstance(t,dict) else getattr(t,'type',str(t)) for t in (agent.tools or [])]}")

thread = client.threads.create()
client.messages.create(thread_id=thread.id, role="user", content="Top 3 customers by outstanding invoices")
run = client.runs.create(thread_id=thread.id, agent_id=agent.id)
print(f"\nRun {run.id} — polling...")

elapsed = 0
while run.status in (RunStatus.QUEUED, RunStatus.IN_PROGRESS):
    time.sleep(2)
    elapsed += 2
    run = client.runs.get(thread_id=thread.id, run_id=run.id)
    print(f"  [{elapsed}s] status={run.status}")

print(f"\nFinal status: {run.status}")
print(f"Last error: {run.last_error}")

# Get run steps for tool call details
try:
    steps = client.run_steps.list(thread_id=thread.id, run_id=run.id)
    for step in steps:
        print(f"\nStep: type={step.type}, status={step.status}")
        sd = step.step_details
        if hasattr(sd, 'tool_calls'):
            for tc in sd.tool_calls:
                print(f"  Tool call: type={tc.type}")
                if hasattr(tc, 'microsoft_fabric'):
                    mf = tc.microsoft_fabric
                    print(f"    Fabric output length: {len(str(getattr(mf, 'output', '')))}")
                    output = str(getattr(mf, 'output', ''))
                    print(f"    Fabric output (first 500): {output[:500]}")
                elif hasattr(tc, 'function'):
                    print(f"    Function: {tc.function.name}")
except Exception as e:
    print(f"Steps error: {e}")

# Get messages
msgs = client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=3)
for msg in msgs:
    role = msg.role
    for part in msg.content:
        if hasattr(part, 'text'):
            print(f"\n[{role}] {part.text.value[:600]}")
PYEOF