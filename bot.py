"""Optional Telegram search bot. Run one instance with BOT_TOKEN configured."""
import os, json, time, logging, secrets
from collections import OrderedDict
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from app import search, CATEGORIES, connect
from commercial import ads, record_delivery
from datetime import date, timedelta
from membership import identity, register, is_vip, redeem

def api(method, **params):
    token = os.environ['BOT_TOKEN']
    with urlopen(Request('https://api.telegram.org/bot'+token+'/'+method,
                         data=urlencode(params).encode()), timeout=40) as response:
        result = json.load(response)
    if not result.get('ok'):
        raise RuntimeError('Bot API request failed')
    return result['result']

def popular(query=None):
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS bot_topics(day TEXT, topic TEXT, hits INTEGER, PRIMARY KEY(day,topic))")
        db.execute("DELETE FROM bot_topics WHERE day<?", ((date.today()-timedelta(days=6)).isoformat(),))
        # Only count fixed public topics; never store arbitrary user queries or IDs.
        if query in CATEGORIES:
            db.execute("INSERT INTO bot_topics VALUES(?,?,1) ON CONFLICT(day,topic) DO UPDATE SET hits=hits+1",(date.today().isoformat(),query))
        return db.execute("SELECT topic,sum(hits) FROM bot_topics GROUP BY topic ORDER BY sum(hits) DESC LIMIT 6").fetchall()

def reply(query, delivery=None, vip=False):
    if query.startswith('/start') or query.startswith('/help'):
        return '欢迎使用 TG Finder。发送关键词搜索已审核的公开资源。\n/categories 分类 · /hot 热门分类 · /page 2 关键词 翻页 · /invite 邀请 · /vip 会员 · /redeem 兑换'
    if query == '/hot':
        return '热门分类（近7天）\n' + ('\n'.join(f'{r[0]}: {r[1]}' for r in popular()) or '暂无统计')
    if query == '/categories':
        return '分类搜索：发送 /cat 频道 或 /cat 群组 关键词\n' + ' / '.join(CATEGORIES)
    category = ''
    page = 1
    if query.startswith('/page '):
        parts = query.split(maxsplit=2)
        if len(parts)<3 or not parts[1].isascii() or not parts[1].isdigit() or len(parts[1])>4:
            return '用法：/page 2 Telegram'
        page = max(1,min(100,int(parts[1])))
        query = parts[2]
    if query.startswith('/cat '):
        parts = query.split(maxsplit=2)
        category = parts[1]
        if category not in CATEGORIES:
            return '分类无效，请发送 /categories'
        query = parts[2] if len(parts)>2 else ''
    popular(category)
    result = search(q=query[:100], category=category, limit=5, offset=(page-1)*5)
    body = '\n\n'.join(i['title']+'\n'+i['url'] for i in result['items']) or '暂无匹配资源。'
    body += f"\n\n第 {page} 页 · 共 {result['total']} 条"
    if result['total']>page*5 and page<100:
        body += '\n下一页：/page '+str(page+1)+' '+('/cat '+category+' ' if category else '')+query[:100]
    sponsored = [] if vip else ads()['items']
    if sponsored:
        ad = sponsored[0]
        if delivery is not None and 'id' in ad:
            delivery.append(ad['id'])
        body += '\n\n【广告 / Sponsored】\n'+ad['title']+'\n'+ad['url']
    return body

# Short-lived, bounded in-memory callback state, scoped to the originating chat.
pages = OrderedDict()

def keyboard(chat, query, body):
    now = time.monotonic()
    while pages and (len(pages)>=1000 or now-next(iter(pages.values()))[0]>900):
        pages.popitem(last=False)
    rows = [[{'text':c,'callback_data':'cat:'+str(i)} for i,c in enumerate(CATEGORIES[:3])],
            [{'text':c,'callback_data':'cat:'+str(i+3)} for i,c in enumerate(CATEGORIES[3:])],
            [{'text':'热门分类','callback_data':'hot'}]]
    page=1
    base=query
    if query.startswith('/page '):
        parts=query.split(maxsplit=2)
        if len(parts)==3 and parts[1].isascii() and parts[1].isdigit() and len(parts[1])<=4:
            page=max(1,min(100,int(parts[1])))
            base=parts[2]
    nav=[]
    for label,p in [('上一页',page-1),('下一页',page+1)]:
        if p<1 or p>100 or (p>page and '\n下一页：' not in body):
            continue
        if ' · 共 ' not in body:
            continue
        key=secrets.token_hex(8)
        pages[key]=(now,chat,'/page '+str(p)+' '+base[:120])
        nav.append({'text':label,'callback_data':'p:'+key})
    if nav:
        rows.append(nav)
    return json.dumps({'inline_keyboard':rows},ensure_ascii=False)

def callback_query(chat, data):
    if data=='hot':
        return '/hot'
    if data.startswith('cat:') and data[4:] in [str(i) for i in range(len(CATEGORIES))]:
        return '/cat '+CATEGORIES[int(data[4:])]
    if data.startswith('p:'):
        item=pages.get(data[2:])
        if item and item[1]==chat and time.monotonic()-item[0]<900:
            return item[2]
    return None

def main():
    offset = 0
    while True:
        try:
            for update in api('getUpdates', offset=offset, timeout=25, allowed_updates='["message","callback_query"]'):
                offset = update['update_id']+1
                cb=update.get('callback_query')
                if cb:
                    msg=cb.get('message',{})
                    chat=msg.get('chat',{})
                    query=callback_query(chat.get('id'),cb.get('data','')) if chat.get('type')=='private' else None
                    api('answerCallbackQuery',callback_query_id=cb['id'],text='' if query else '菜单已过期，请重新搜索')
                    if query:
                        delivered=[]
                        with connect() as db:
                            db.execute('BEGIN IMMEDIATE')
                            _,_,until=register(db,identity(chat['id'],os.getenv('MEMBER_SECRET') or os.environ['BOT_TOKEN']))
                        body=reply(query,delivered,vip=is_vip(until))
                        api('sendMessage',chat_id=chat['id'],text=body,reply_markup=keyboard(chat['id'],query,body),disable_web_page_preview='true')
                        for ad_id in delivered:
                            record_delivery(ad_id)
                    continue
                msg = update.get('message', {})
                if msg.get('chat', {}).get('type') != 'private' or not msg.get('text'):
                    continue
                delivered=[]
                query=msg['text']
                uid=identity(msg['chat']['id'],os.getenv('MEMBER_SECRET') or os.environ['BOT_TOKEN'])
                referral=query.split(maxsplit=1)[1] if query.startswith('/start ') else ''
                with connect() as db:
                    db.execute('BEGIN IMMEDIATE')
                    code,points,until=register(db,uid,referral)
                if query=='/redeem':
                    with connect() as db:
                        db.execute('BEGIN IMMEDIATE')
                        expiry=redeem(db,uid)
                    body='兑换成功，VIP有效期至 '+expiry if expiry else '积分不足，需要10积分兑换7天VIP。'
                elif query in ('/vip','/invite'):
                    body='会员状态：'+('VIP' if is_vip(until) else '普通会员')+'\n邀请积分：'+str(points)+'\n邀请链接：https://t.me/TGFinderGlobalSearchBot?start='+code
                else:
                    body=reply(query,delivered,vip=is_vip(until))
                api('sendMessage', chat_id=msg['chat']['id'], text=body, reply_markup=keyboard(msg['chat']['id'],msg['text'],body), disable_web_page_preview='true')
                for ad_id in delivered:
                    record_delivery(ad_id)
        except Exception:
            logging.warning('Bot request failed; retrying in 30 seconds')
            time.sleep(30)

if __name__ == '__main__':
    main()
