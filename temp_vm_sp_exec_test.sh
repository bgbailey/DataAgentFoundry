set -e
cat >/tmp/sp_exec_test.py <<'PY'
import json,sys
from urllib.parse import quote_plus
import requests
creds=json.load(open('/tmp/temp_sp_finance_credentials.json','r',encoding='utf-8'))
tenant=creds['tenantId']
client_id=creds['appId']
client_secret=creds['clientSecret']
tok=requests.post(f'https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token',headers={'Content-Type':'application/x-www-form-urlencoded'},data=f"client_id={client_id}&client_secret={quote_plus(client_secret)}&scope={quote_plus('https://analysis.windows.net/powerbi/api/.default')}&grant_type=client_credentials",timeout=30)
tok.raise_for_status()
access=tok.json()['access_token']
url='https://api.powerbi.com/v1.0/myorg/groups/c234c31f-f732-4875-93aa-25adfc70f703/datasets/1c19f0fe-cd55-4f11-8b84-0e33dbf5afed/executeQueries'
body={"queries":[{"query":"EVALUATE TOPN(3, Customers)"}],"serializerSettings":{"includeNulls":True}}
r=requests.post(url,headers={'Authorization':f'Bearer {access}','Content-Type':'application/json'},json=body,timeout=30)
print('VM_EXEC_STATUS='+str(r.status_code))
print(r.text[:300])
PY
python3 -m pip -q install requests >/dev/null 2>&1 || true
python3 /tmp/sp_exec_test.py