#!/bin/bash
TOKEN=$(curl -s -H "Metadata:true" "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https://analysis.windows.net/powerbi/api" | python3 -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
echo "TOKEN_LEN=${#TOKEN}"
curl -s -w "\nHTTP_CODE:%{http_code}\n" -X POST \
  "https://api.powerbi.com/v1.0/myorg/groups/c234c31f-f732-4875-93aa-25adfc70f703/datasets/1c19f0fe-cd55-4f11-8b84-0e33dbf5afed/executeQueries" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"queries":[{"query":"EVALUATE ROW(\"test\", 1)"}],"serializerSettings":{"includeNulls":true}}'
