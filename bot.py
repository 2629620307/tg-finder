"""Optional Telegram search bot. Run one instance with BOT_TOKEN configured."""
import os, json, time, logging
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from app import search, CATEGORIES, connect
from commercial import ads
from datetime import date, timedelta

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

def reply(query):
    if query.startswith('/start') or query.startswith('/help'):
        return '欢迎使用 TG Finder。发送关键词搜索已审核的公开资源。\n/categories 分类 · /hot 热门分类 · /page 2 关键词 翻页'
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
    sponsored = ads()['items']
    if sponsored:
        ad = sponsored[0]
        body += '\n\n【广告 / Sponsored】\n'+ad['title']+'\n'+ad['url']
    return body

def main():
    offset = 0
    while True:
        try:
            for update in api('getUpdates', offset=offset, timeout=25, allowed_updates='["message"]'):
                offset = update['update_id']+1
                msg = update.get('message', {})
                if msg.get('chat', {}).get('type') != 'private' or not msg.get('text'):
                    continue
                api('sendMessage', chat_id=msg['chat']['id'], text=reply(msg['text']), disable_web_page_preview='true')
        except Exception:
            logging.warning('Bot request failed; retrying in 30 seconds')
            time.sleep(30)

if __name__ == '__main__':
    main()
