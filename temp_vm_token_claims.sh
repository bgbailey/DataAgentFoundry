TOKEN=$(curl -s -H Metadata:true "http://169.254.169.254/metadata/identity/oauth2/token?api-version=2018-02-01&resource=https%3A%2F%2Fanalysis.windows.net%2Fpowerbi%2Fapi" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
export TOKEN
python3 - <<'PY'
import os,base64,json
jwt=os.environ['TOKEN'].split('.')[1]
pad='='*(-len(jwt)%4)
claims=json.loads(base64.urlsafe_b64decode(jwt+pad))
for k in ['aud','iss','tid','appid','oid','xms_mirid','exp']:
    print(f"{k}={claims.get(k)}")
PY