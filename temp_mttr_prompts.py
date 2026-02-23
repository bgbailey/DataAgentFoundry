import json, urllib.request
prompts = [
  'For incidents in the West region with priority P1-Critical and status Resolved or Closed, what is the average mttr_hours?',
  'Using incidents data only, calculate AVG(mttr_hours) for West region where priority starts with P1 and status is Resolved or Closed.',
  'What is the average MTTR in hours for P1-Critical incidents in West (Resolved/Closed only)? Return count and average.',
  'In incidents, filter region_name=West and priority like P1%; for status in Resolved,Closed, what is average mttr_hours and incident count?'
]
url='http://localhost:8000/chat'
for i,p in enumerate(prompts,1):
    req = urllib.request.Request(url, data=json.dumps({'message':p}).encode('utf-8'), headers={'Content-Type':'application/json'}, method='POST')
    with urllib.request.urlopen(req, timeout=180) as r:
        body = json.loads(r.read().decode('utf-8'))
    resp = (body.get('response') or '').replace('\n',' ')
    print(f'[{i}] {p}')
    print('   ', resp[:320])
