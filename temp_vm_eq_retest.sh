TOKEN=$(curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fanalysis.windows.net%2Fpowerbi%2Fapi" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
URL="https://api.powerbi.com/v1.0/myorg/groups/c234c31f-f732-4875-93aa-25adfc70f703/datasets/1c19f0fe-cd55-4f11-8b84-0e33dbf5afed/executeQueries"
BODY='{"queries":[{"query":"EVALUATE TOPN(3, Customers)"}],"serializerSettings":{"includeNulls":true}}'
curl -s -D /tmp/eq_headers_now.txt -o /tmp/eq_body_now.txt -X POST "$URL" -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" --data "$BODY"
echo "---HEADERS---"
cat /tmp/eq_headers_now.txt
echo "---BODY---"
cat /tmp/eq_body_now.txt