"""Read-only production smoke check; no credentials or writes."""
import json
from urllib.request import urlopen, Request
BASE='https://tg-finder-production.up.railway.app'
def get(path):
    with urlopen(Request(BASE+path,headers={'User-Agent':'TGFinder-health-check/1.0'}),timeout=20) as r:
        return json.load(r)
def main():
    health=get('/health')
    assert health['ok'] is True
    status=get('/api/collection-status')
    assert status['approved']>=0 and status['pending']>=0
    print(json.dumps({'health':health,'collection':status},ensure_ascii=False))
if __name__=='__main__':
    main()
