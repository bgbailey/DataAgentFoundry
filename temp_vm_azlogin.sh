set -e
cd /home/azureuser/DataAgentFoundry
set -a; . ./.env; set +a

# Check current az login status
echo "=== Current az account ==="
az account show -o json 2>/dev/null | python3 -c "import sys,json; d=json.load(sys.stdin); print(f'User: {d.get(\"user\",{}).get(\"name\",\"?\")} | Type: {d.get(\"user\",{}).get(\"type\",\"?\")} | Tenant: {d.get(\"tenantId\",\"?\")}')" 2>/dev/null || echo "Not logged in"

# Login as FabricAdmin with device code flow
echo ""
echo "=== Logging in as FabricAdmin ==="
az login --tenant d4b934bb-c868-4c34-b03a-68236fb65aed --use-device-code 2>&1 | head -5