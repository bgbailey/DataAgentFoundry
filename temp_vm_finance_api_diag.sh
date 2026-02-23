set -e
cd /home/azureuser/DataAgentFoundry
set -a
. ./.env
set +a
. .venv/bin/activate
cd orchestrator
python -u - <<'PY'
import json
import os
import time
from azure.identity import DefaultAzureCredential
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import FabricTool, ListSortOrder, MessageRole, RunStatus

endpoint = os.environ.get('FOUNDRY_PROJECT_ENDPOINT') or os.environ.get('AZURE_AI_PROJECT_ENDPOINT') or os.environ.get('AZURE_AI_AGENTS_ENDPOINT')
model = os.environ.get('FOUNDRY_MODEL_DEPLOYMENT_NAME') or os.environ.get('AZURE_AI_MODEL_DEPLOYMENT_NAME') or os.environ.get('AZURE_OPENAI_DEPLOYMENT') or 'gpt-4o'
sub = os.environ.get('AZURE_SUBSCRIPTION_ID')
rg = os.environ.get('AZURE_RESOURCE_GROUP')
conn_id = f"/subscriptions/{sub}/resourceGroups/{rg}/providers/Microsoft.CognitiveServices/accounts/dagentfndry-aoai-x2yibw/projects/dagentfndry-aoai-x2yibw-project/connections/fabric-finance-agent"

print('ENDPOINT=', endpoint)
print('MODEL=', model)
print('CONNECTION_ID=', conn_id)

client = AgentsClient(endpoint=endpoint, credential=DefaultAzureCredential())
fabric = FabricTool(connection_id=conn_id)
agent = client.create_agent(
    model=model,
    name='Finance API Diagnostic Agent',
    instructions='Use the Fabric data source. Return top 3 customers by outstanding invoices with amounts.',
    tools=fabric.definitions,
    headers={'x-ms-enable-preview': 'true'},
)

thread = client.threads.create()
client.messages.create(thread_id=thread.id, role='user', content='Top 3 customers by outstanding invoices.')
run = client.runs.create(thread_id=thread.id, agent_id=agent.id)

for i in range(120):
    if run.status in (RunStatus.COMPLETED, RunStatus.FAILED, RunStatus.CANCELLED, RunStatus.EXPIRED):
        break
    time.sleep(1)
    run = client.runs.get(thread_id=thread.id, run_id=run.id)

print('RUN_STATUS=', run.status)
print('LAST_ERROR=', getattr(run, 'last_error', None))

try:
    steps = client.run_steps.list(thread_id=thread.id, run_id=run.id)
    print('RUN_STEPS:')
    for step in steps:
        print(json.dumps({'id': step.id, 'status': getattr(step, 'status', None), 'type': getattr(step, 'type', None), 'last_error': getattr(step, 'last_error', None)}, default=str))
except Exception as e:
    print('RUN_STEPS_ERROR=', repr(e))

msgs = client.messages.list(thread_id=thread.id, order=ListSortOrder.DESCENDING, limit=5)
for msg in msgs:
    if msg.role == MessageRole.AGENT:
        for part in msg.content:
            if hasattr(part, 'text'):
                print('AGENT_MESSAGE=', part.text.value)
                break

try:
    client.delete_agent(agent.id)
except Exception:
    pass
PY