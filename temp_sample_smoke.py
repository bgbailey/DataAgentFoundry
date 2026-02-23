import re, json, urllib.request
from pathlib import Path
html = Path('frontend/index.html').read_text(encoding='utf-8')
questions = re.findall(r'<div class="question-card"[^>]*>\s*<span class="tag [^"]+">[^<]+</span>\s*<div>(.*?)</div>', html, flags=re.S)
questions = [re.sub(r'\s+', ' ', q).strip() for q in questions]
print('SAMPLE_COUNT', len(questions))
url = 'http://localhost:8000/chat'
headers = {'Content-Type':'application/json'}
for i,q in enumerate(questions,1):
    payload = json.dumps({'message': q}).encode('utf-8')
    req = urllib.request.Request(url, data=payload, headers=headers, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            body = json.loads(r.read().decode('utf-8'))
    except Exception as e:
        print(f'[{i}] FAIL HTTP {q} :: {e}')
        continue
    txt = (body.get('response') or '').lower()
    bad_markers = ['technical issue','couldn\'t retrieve','unable to retrieve','no data found']
    bad = any(m in txt for m in bad_markers)
    print(f'[{i}]', 'BAD' if bad else 'OK ', q)
    print('    RESP:', (body.get('response') or '')[:220].replace('\n',' '))
