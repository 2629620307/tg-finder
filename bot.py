"""Optional Telegram search bot. Run one instance with BOT_TOKEN configured."""
import os, json, time, logging
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from app import search

def api(method, **params):
    token = os.environ['BOT_TOKEN']
    with urlopen(Request('https://api.telegram.org/bot'+token+'/'+method,
                         data=urlencode(params).encode()), timeout=40) as response:
        result = json.load(response)
    if not result.get('ok'):
        raise RuntimeError('Bot API request failed')
    return result['result']

def reply(query):
    if query.startswith('/start') or query.startswith('/help'):
        return '欢迎使用 TG Finder。发送关键词搜索已审核的公开资源。'
    items = search(q=query[:100], limit=5)['items']
    return '\n\n'.join(i['title']+'\n'+i['url'] for i in items) or '暂无匹配资源。'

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
