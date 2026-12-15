"""Read-only production smoke check; no credentials or writes."""
import json
import os
from urllib.request import urlopen, Request
BASE='https://tg-finder-production.up.railway.app'
def get(path, key=None):
    with urlopen(Request(BASE+path,headers={'User-Agent':'TGFinder-health-check/1.0', **({'x-admin-key':key} if key else {})}),timeout=20) as r:
        return json.load(r)
def main():
    health=get('/health')
    assert health['ok'] is True
    status=get('/api/collection-status')
    assert status['approved']>=0 and status['pending']>=0
    result={'health':health,'collection':status}
    total=status['approved']
    zh=status.get('approved_zh',0)
    assert 0<=zh<=total
    result['chinese_target']={'target_percent':70,'current_percent':round(100*zh/max(1,total),2),'additional_chinese_if_other_languages_fixed':max(0,(7*total-10*zh+2)//3)}
    key=os.getenv('PROBE_ADMIN_KEY')
    if key:
        check=get('/api/admin/operational-health',key)
        assert check['database_ok'] is True
        result['database_ok']=True
    else:
        result['database_ok']='not checked: no probe credential'
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':
    main()
