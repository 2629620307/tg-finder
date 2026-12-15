"""Optional keyword discovery using an operator-authorized JSON search API.
Endpoint must return {"items":[{"url":"https://t.me/publicname"}]}.
"""
import os, json, time, re
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from collector_v7 import init, connect, enqueue

DEFAULT = '中文新闻,華人新聞,科技资讯,科技資訊,中文学习,中文學習,马来西亚华人,馬來西亞華人,新加坡华人,新加坡華人,越南华人,越南華人,泰国华人,泰國華人,柬埔寨华人,柬埔寨華人,印尼华人,印尼華人,海外华人,海外華人,中文频道,中文頻道,中文群组,中文群組,旅行攻略,旅遊攻略,东南亚生活,東南亞生活,华人商业,華人商業,开源软件,開源軟體,中文教育,news,technology,travel,education,noticias,berita,tin tức,ข่าว,ニュース,교육,actualités,Nachrichten'

# Public directory candidates, not an institutional trust allowlist.
# Sources: github.com/5icorgi/telegram-cn-list and chanscout.com/topics/chinese-news-channels/
CHINESE_SEEDS = ('sspai','solidot','jike_collection','ce_observe','readhub_me','zaobaosg','enanyang','rthk_new_c','theinitiumnews','et_today','sspai_group','coderzh','rust_zh','zaobao_sg','tgtcn','tgtcm','pythonzh','cpluspluszh','golangcn','safe2you','emacs_usr','weekly_books','lianshufa','xueshufa','wikipedia_zh_patrol')

def wikimedia_seeds():
    # Public project group identifiers only; no personal accounts or private invitations.
    return ['wikipedia_zh_n']

def wikidata_names(data):
    return sorted({v.lower() for row in data.get('results',{}).get('bindings',[])
        if isinstance(v:=row.get('name',{}).get('value'),str) and re.fullmatch(r'[A-Za-z0-9_]{4,32}',v)})

def discover_wikidata():
    # One bounded query per invocation; no personal accounts.
    query = """SELECT DISTINCT ?name WHERE {
      ?item wdt:P3789 ?name; wdt:P31 ?type.
      VALUES ?root { wd:Q43229 wd:Q2001305 }
      ?type wdt:P279* ?root.
      FILTER NOT EXISTS { ?item wdt:P31 wd:Q5 }
    } ORDER BY ?name LIMIT 1000"""
    url='https://query.wikidata.org/sparql?'+urlencode({'query':query,'format':'json'})
    req=Request(url,headers={'Accept':'application/sparql-results+json','User-Agent':'TGFinder/1.0 (https://github.com/2629620307/tg-finder)'})
    try:
        with urlopen(req,timeout=45) as response:
            names=wikidata_names(json.loads(response.read(2000000)))
        with connect() as db:
            before=db.total_changes
            enqueue(db,names)
            inserted=db.total_changes-before
            db.execute("CREATE TABLE IF NOT EXISTS wikidata_summary (id INTEGER PRIMARY KEY CHECK(id=1), candidates INTEGER, inserted INTEGER, finished REAL)")
            db.execute("INSERT OR REPLACE INTO wikidata_summary VALUES(1,?,?,?)",(len(names),inserted,time.time()))
        print('Wikidata candidate usernames:',len(names),flush=True)
        return len(names)
    except Exception as exc:
        print('Wikidata discovery stopped:',type(exc).__name__,flush=True)
        return None

def directory_names(body):
    return sorted({m.lower() for m in re.findall(r'https://t\.me/(?:s/)?([A-Za-z0-9_]{5,32})(?![A-Za-z0-9_/])',body) if m.lower() not in {'share','proxy','boost','addstickers','joinchat','login','contact','invoice'}})[:1000]

DIRECTORIES = {
    'somesover': 'https://raw.githubusercontent.com/SomesOver/Telegram/main/README.md',
    'itgoyo': 'https://raw.githubusercontent.com/itgoyo/TelegramGroup/master/README.md',
}

def quality_names(body):
    # Directory labels are hints, not proof of language or safety.
    positive=re.compile(r'开源|開源|编程|程式|科技|教育|学习|學習|语言|語言|新闻|新聞|旅行|旅遊|摄影|攝影|数学|數學|Linux|Python',re.I)
    negative=re.compile(r'博彩|赌博|賭博|色情|成人|诈骗|詐騙|盗版|盜版|破解|账号交易|帳號交易')
    return sorted({name for line in body.splitlines() if positive.search(line) and not negative.search(line) for name in directory_names(line)})[:1000]

def import_public_directory():
    for source,url in DIRECTORIES.items():
        with connect() as db:
            db.execute("CREATE TABLE IF NOT EXISTS discovery_clock(source TEXT PRIMARY KEY, attempted INTEGER)")
            db.execute("CREATE TABLE IF NOT EXISTS directory_sources(source TEXT PRIMARY KEY,candidates INTEGER,inserted INTEGER,error TEXT,finished REAL)")
            due=db.execute("INSERT INTO discovery_clock VALUES(?,?) ON CONFLICT(source) DO UPDATE SET attempted=excluded.attempted WHERE discovery_clock.attempted<=excluded.attempted-86400",('directory_v18_'+source,int(time.time()))).rowcount
        if not due: continue
        count=added=0
        error=''
        try:
            with urlopen(Request(url,headers={'User-Agent':'TGFinder/1.0'}),timeout=15) as response:
                body=response.read(500000).decode('utf-8')
                names=directory_names(body)
                preferred=quality_names(body)
            count=len(names)
            if not count: error='empty_directory'
            with connect() as db:
                before=db.execute('SELECT count(*) FROM discovery_queue').fetchone()[0]
                enqueue(db,names)
                db.executemany('DELETE FROM discovery_priority WHERE username=? AND username NOT IN (SELECT username FROM resources WHERE language=\'中文\')',[(n,) for n in set(names)-set(preferred)-set(CHINESE_SEEDS)])
                enqueue(db,preferred,priority=1)
                added=db.execute('SELECT count(*) FROM discovery_queue').fetchone()[0]-before
        except Exception as exc:
            error=type(exc).__name__+':'+str(getattr(exc,'code',''))
        with connect() as db:
            db.execute('INSERT OR REPLACE INTO directory_sources VALUES(?,?,?,?,?)',(source,count,added,error,time.time()))
            db.execute('CREATE TABLE IF NOT EXISTS directory_summary(id INTEGER PRIMARY KEY,candidates INTEGER,inserted INTEGER,error TEXT,finished REAL)')
            db.execute("INSERT OR REPLACE INTO directory_summary SELECT 1,sum(candidates),sum(inserted),coalesce(group_concat(nullif(error,'')),''),max(finished) FROM directory_sources")
        print('Directory',source,count,added,error,flush=True)

def main():
    init()
    # Operator-curated public usernames, plus user-submitted public channels.
    with connect() as db:
        enqueue(db, list(CHINESE_SEEDS)+wikimedia_seeds(), priority=1)
        enqueue(db, os.getenv('DISCOVERY_PUBLIC_SEEDS', 'telegram,telegramtips,durov,telegram_es,telegrambr,telegramitalia,telegramde,telegramarabic,telegramkr').split(','))
        enqueue(db, [row[0] for row in db.execute("SELECT username FROM resources WHERE status='pending' AND category='频道' ORDER BY id DESC LIMIT 100")])
        # Import operator-provided, permissioned public usernames from a local file.
        seed_file=os.getenv('DISCOVERY_SEED_FILE')
        if seed_file:
            with open(seed_file,encoding='utf-8') as source:
                from itertools import islice
                enqueue(db,[line.strip() for line in islice(source,10000)])
    import_public_directory()
    print('Public seed and submission discovery queued', flush=True)
    if os.getenv('ENABLE_WIKIDATA','1') == '1':
        # At most one attempt per day, including failures.
        with connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS discovery_clock (source TEXT PRIMARY KEY, attempted INTEGER)')
            cur=db.execute("INSERT INTO discovery_clock VALUES('wikidata',?) ON CONFLICT(source) DO UPDATE SET attempted=excluded.attempted WHERE discovery_clock.attempted <= excluded.attempted-86400",(int(time.time()),))
            due=cur.rowcount
        if due:
            discover_wikidata()
    endpoint = os.getenv('DISCOVERY_SEARCH_URL')
    if not endpoint:
        print('External keyword search disabled: public seed discovery remains enabled')
        return
    if urlsplit(endpoint).scheme != 'https':
        raise ValueError('HTTPS search endpoint required')
    init()
    for term in os.getenv('DISCOVERY_KEYWORDS', DEFAULT).split(',')[:40]:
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
                enqueue(db,names, priority=int(bool(re.search(r'[\u3400-\u9fff]',term))))
        except Exception:
            print('Search provider failed; stopping discovery')
            break
        time.sleep(5)

if __name__=='__main__':
    main()
