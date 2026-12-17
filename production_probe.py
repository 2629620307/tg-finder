"""Read-only production smoke check; no credentials or writes."""
import json
import os
from urllib.request import urlopen, Request
from urllib.error import HTTPError
BASE='https://tg-finder-production.up.railway.app'
def get(path, key=None):
    with urlopen(Request(BASE+path,headers={'User-Agent':'TGFinder-health-check/1.0', **({'x-admin-key':key} if key else {})}),timeout=20) as r:
        return json.load(r)
def main():
    health=get('/health')
    assert health['ok'] is True
    try:
        get('/api/admin/operational-health')
    except HTTPError as exc:
        assert exc.code in (401,403), f'Unexpected admin response: {exc.code}'
    else:
        raise AssertionError('Unauthenticated admin health endpoint is accessible')
    status=get('/api/collection-status')
    assert status['approved']>=0 and status['pending']>=0
    meta=get('/api/meta')
    assert meta['total']>=0
    expected=os.getenv('GITHUB_SHA')
    actual=health.get('revision')
    result={'health':health,'collection':status,'anonymous_admin_denied':True,
            'search_metadata_ok':True,
            'deployment_revision':{'expected':expected,'actual':actual,'verified':bool(expected and expected==actual)},
            'volume_verified':health.get('volume_detected') is True}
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
    # Smoke checks can pass during a rolling deployment. They are not release acceptance.
    result['release_accepted']=bool(result['database_ok'] is True and result['deployment_revision']['verified'] and result['volume_verified'])
    print(json.dumps(result,ensure_ascii=False))
    if os.getenv('REQUIRE_RELEASE_ACCEPTANCE')=='1' and not result['release_accepted']:
        raise SystemExit('Production release acceptance incomplete')
if __name__=='__main__':
    main()
