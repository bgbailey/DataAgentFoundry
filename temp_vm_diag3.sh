set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a
. .venv/bin/activate

python3 <<'PYEOF'
import os
from azure.identity import DefaultAzureCredential, ManagedIdentityCredential
import jwt, json

cred = DefaultAzureCredential()
# Get token for Cognitive Services scope
token = cred.get_token("https://cognitiveservices.azure.com/.default")
decoded = jwt.decode(token.token, options={"verify_signature": False})

print("=== VM Auth Identity ===")
print(f"oid (object id): {decoded.get('oid', 'N/A')}")
print(f"sub: {decoded.get('sub', 'N/A')}")
print(f"appid: {decoded.get('appid', 'N/A')}")
print(f"tid (tenant): {decoded.get('tid', 'N/A')}")
print(f"iss: {decoded.get('iss', 'N/A')}")
print(f"upn: {decoded.get('upn', 'N/A')}")
print(f"name: {decoded.get('name', 'N/A')}")
print(f"idtyp: {decoded.get('idtyp', 'N/A')}")
print(f"aud: {decoded.get('aud', 'N/A')}")

# Also check Fabric scope
try:
    fab_token = cred.get_token("https://api.fabric.microsoft.com/.default")
    fab_decoded = jwt.decode(fab_token.token, options={"verify_signature": False})
    print(f"\n=== Fabric Token ===")
    print(f"oid: {fab_decoded.get('oid', 'N/A')}")
    print(f"appid: {fab_decoded.get('appid', 'N/A')}")
    print(f"idtyp: {fab_decoded.get('idtyp', 'N/A')}")
except Exception as e:
    print(f"\nFabric token error: {e}")
PYEOF