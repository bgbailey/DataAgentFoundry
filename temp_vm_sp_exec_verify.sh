python3 - <<'PY'
import json,urllib.parse,urllib.request
creds=json.load(open('/tmp/temp_sp_finance_credentials.json','r',encoding='utf-8'))
params={
  'client_id':creds['appId'],
  'client_secret':creds['clientSecret'],
  'scope':'https://analysis.windows.net/powerbi/api/.default',
  'grant_type':'client_credentials'
}
req=urllib.request.Request(f"https://login.microsoftonline.com/{creds['tenantId']}/oauth2/v2.0/token",data=urllib.parse.urlencode(params).encode(),headers={'Content-Type':'application/x-www-form-urlencoded'})
with urllib.request.urlopen(req,timeout=30) as r:
    token=json.loads(r.read().decode())['access_token']
body=json.dumps({"queries":[{"query":"EVALUATE TOPN(3, Customers)"}],"serializerSettings":{"includeNulls":True}}).encode()
req2=urllib.request.Request('https://api.powerbi.com/v1.0/myorg/groups/c234c31f-f732-4875-93aa-25adfc70f703/datasets/1c19f0fe-cd55-4f11-8b84-0e33dbf5afed/executeQueries',data=body,headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'})
try:
    with urllib.request.urlopen(req2,timeout=30) as r2:
        print('VM_APP_EXEC_STATUS='+str(r2.status))
        print(r2.read().decode()[:500])
except Exception as e:
    if hasattr(e,'code'):
        print('VM_APP_EXEC_STATUS='+str(e.code))
        print((e.read().decode() if hasattr(e,'read') else str(e))[:500])
    else:
        print('VM_APP_EXEC_ERROR='+str(e))
PY