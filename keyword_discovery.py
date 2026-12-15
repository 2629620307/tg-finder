"""Optional keyword discovery using an operator-authorized JSON search API.
Endpoint must return {"items":[{"url":"https://t.me/publicname"}]}.
"""
import os, json, time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from collector_v7 import init, connect, enqueue

DEFAULT = '新闻,科技,旅行,学习,news,technology,travel,education,noticias,tecnología,أخبار,تعليم,новости,образование'

def main():
    endpoint = os.getenv('DISCOVERY_SEARCH_URL')
    if not endpoint:
        print('Keyword discovery disabled: no authorized search provider configured')
        return
    if urlsplit(endpoint).scheme != 'https':
        raise ValueError('HTTPS search endpoint required')
    init()
    for term in os.getenv('DISCOVERY_KEYWORDS', DEFAULT).split(',')[:20]:
        query = urlencode({'q': 'site:t.me '+term.strip()})
        headers = {'Accept':'application/json'}
        if os.getenv('DISCOVERY_SEARCH_TOKEN'):
            headers['Authorization'] = 'Bearer '+os.environ['DISCOVERY_SEARCH_TOKEN']
        try:
            with urlopen(Request(endpoint+('&' if '?' in endpoint else '?')+query,headers=headers),timeout=15) as response:
                data=json.loads(response.read(1000000))
            names=[]
            for item in data.get('items',[])[:20]:
                u=urlsplit(item.get('url',''))
                if u.scheme=='https' and u.hostname=='t.me':
                    names.append(u.path.strip('/').removeprefix('s/').split('/')[0])
            with connect() as db:
                enqueue(db,names)
        except Exception:
            print('Search provider failed; stopping discovery')
            break
        time.sleep(5)

if __name__=='__main__':
    main()
