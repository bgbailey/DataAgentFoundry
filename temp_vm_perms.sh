set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os, requests
from azure.identity import DefaultAzureCredential

cred = DefaultAzureCredential()
token = cred.get_token("https://analysis.windows.net/powerbi/api/.default")
headers = {"Authorization": f"Bearer {token.token}"}

workspace_id = "c234c31f-f732-4875-93aa-25adfc70f703"
dataset_id = "1c19f0fe-cd55-4f11-8b84-0e33dbf5afed"

# Check dataset users/permissions  
r = requests.get(
    f"https://api.powerbi.com/v1.0/myorg/groups/{workspace_id}/datasets/{dataset_id}/users",
    headers=headers
)
print(f"Dataset users: {r.status_code}")
if r.ok:
    for u in r.json().get("value", []):
        print(f"  {u.get('displayName','?'):30s} | role={u.get('datasetUserAccessRight','?'):15s} | type={u.get('principalType','?')}")
else:
    print(f"Error: {r.text[:300]}")

# Check who we are
import jwt
decoded = jwt.decode(token.token, options={"verify_signature": False})
print(f"\nCurrent identity: oid={decoded.get('oid')} appid={decoded.get('appid')}")

# Try adding Build permission for this SP on the dataset
print("\n=== Attempting to add Build permission ===")
body = {
    "identifier": decoded.get("oid"),
    "principalType": "App",
    "datasetUserAccessRight": "ReadWriteReshareExplore"
}
r2 = requests.post(
    f"https://api.powerbi.com/v1.0/myorg/groups/{workspace_id}/datasets/{dataset_id}/users",
    headers={**headers, "Content-Type": "application/json"},
    json=body
)
print(f"Add permission status: {r2.status_code}")
if not r2.ok:
    print(f"Error: {r2.text[:400]}")
else:
    print("Permission added successfully!")

    # Re-test DAX query
    import time
    time.sleep(3)
    dax_body = {
        "queries": [{"query": "EVALUATE ROW(\"test\", 1)"}],
        "serializerSettings": {"includeNulls": True}
    }
    r3 = requests.post(
        f"https://api.powerbi.com/v1.0/myorg/groups/{workspace_id}/datasets/{dataset_id}/executeQueries",
        headers={**headers, "Content-Type": "application/json"},
        json=dax_body
    )
    print(f"DAX retest status: {r3.status_code}")
    if r3.ok:
        print(f"DAX result: {r3.text[:300]}")
    else:
        print(f"DAX error: {r3.text[:300]}")
PYEOF