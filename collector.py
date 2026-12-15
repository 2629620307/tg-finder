import os
import re
import sqlite3
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import HTTPError
from urllib.parse import urlsplit
from html.parser import HTMLParser
from review import suggest,publish_public,reconsider

DB_PATH = Path(os.getenv('DATABASE_PATH', '/app/data/tg_finder.db'))
LIMIT = 50

class PublicTelegramRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if target.scheme != 'https' or target.netloc.lower() != 't.me':
            raise HTTPError(req.full_url, code, 'Non-Telegram redirect refused', headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

urlopen = build_opener(PublicTelegramRedirect()).open

class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}
        self.links = set()
        self.channel = False
        self.group = False
        self.extra = False
        self.extra_text = ''
        self.samples = []
        self.sample_depth = 0
    def handle_starttag(self, tag, attrs):
        data = {key: value or '' for key, value in attrs}
        if tag=='div' and (self.sample_depth or 'tgme_widget_message_text' in data.get('class','').split()): self.sample_depth+=1
        if tag == 'meta' and data.get('property'):
            self.meta[data['property']] = data.get('content', '')
        if 'tgme_channel_info_header_title' in data.get('class', '').split():
            self.channel = True
        if 'tgme_page_extra' in data.get('class','').split(): self.extra=True
        if tag == 'a':
            try:
                u = urlsplit(data.get('href', ''))
            except ValueError:
                return
            if u.scheme == 'https' and u.hostname == 't.me':
                parts = u.path.strip('/').split('/')
                if parts[0] == 's':
                    parts = parts[1:]
                if parts and re.fullmatch(r'[a-zA-Z0-9_]{5,32}', parts[0]):
                    self.links.add(parts[0].lower())

    def handle_data(self,data):
        if self.extra: self.extra_text += data
        if self.sample_depth and len(self.samples)<200: self.samples.append(data[:500])
    def handle_endtag(self,tag):
        if tag=='div' and self.extra: self.extra=False
        if tag=='div' and self.sample_depth: self.sample_depth-=1

def fetch(username):
    if not re.fullmatch(r'[a-zA-Z0-9_]{5,32}', username):
        return None
    request = Request('https://t.me/s/' + username, headers={'User-Agent':'TGFinder/2.0'})
    try:
        with urlopen(request, timeout=15) as response:
            if urlsplit(response.geturl()).hostname != 't.me':
                return None
            html = response.read(1500000).decode('utf-8', errors='replace')
        parser = PageParser()
        parser.feed(html)
        if parser.channel: return parser
        # Separate public group landing page; never join or read member lists.
        with urlopen(Request('https://t.me/'+username,headers={'User-Agent':'TGFinder/2.0'}),timeout=15) as response:
            if urlsplit(response.geturl()).hostname!='t.me': return None
            group=PageParser(); group.feed(response.read(500000).decode('utf-8',errors='replace'))
        group.group=bool(re.search(r'\b\d[\d, .]*\s+members\b',group.extra_text,re.I))
        return group if group.group and group.meta.get('og:title') else None
    finally:
        time.sleep(3)

def store(username, parser):
    title = parser.meta.get('og:title', '').strip()
    description = parser.meta.get('og:description', '').strip()
    if not title or not (parser.channel or parser.group):
        return False
    sample=' '.join(parser.samples)[:8000]
    language=suggest('',sample,username)['language'] if len(sample)>=100 else suggest(title,description,username)['language']
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH, timeout=15) as conn:
        conn.execute('BEGIN IMMEDIATE')
        conn.execute("CREATE TABLE IF NOT EXISTS deleted_handles(username TEXT PRIMARY KEY)")
        if conn.execute("SELECT 1 FROM deleted_handles WHERE username=?",(username.lower(),)).fetchone(): return False
        if conn.execute('SELECT id FROM resources WHERE lower(username)=?', (username,)).fetchone():
            conn.execute("UPDATE resources SET title=?,description=?,language=?,category=?,updated_at=? WHERE lower(username)=? AND url=?",(title[:100],description[:500],language,'群组' if parser.group else '频道',now,username,'https://t.me/'+username))
            if not reconsider(conn,username,title,description):
                publish_public(conn,username,title,description)
            return False
        advice=suggest(title,description,username)
        conn.execute('''INSERT INTO resources (title, category, username, url, description, tags, language, status, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''', (title[:100], '群组' if parser.group else '频道', username, 'https://t.me/'+username, description[:500], '自动采集', language, 'pending', now, now))
        publish_public(conn,username,title,description)
    return True

def main():
    seeds = os.getenv('COLLECTOR_SEEDS', 'telegram,telegramtips,durov').split(',')
    with sqlite3.connect(DB_PATH, timeout=15) as conn:
        seeds += [r[0] for r in conn.execute("SELECT username FROM resources WHERE status='approved' AND category='频道' ORDER BY updated_at DESC LIMIT 20")]
    queue = deque(seeds)
    seen = set()
    added = 0
    while queue and len(seen) < LIMIT:
        name = queue.popleft().strip().lstrip('@').lower()
        if name in seen or not re.fullmatch(r'[a-z0-9_]{5,32}', name):
            continue
        seen.add(name)
        try:
            parser = fetch(name)
            if parser is None:
                continue
            added += int(store(name, parser))
            queue.extend(sorted(parser.links - seen))
        except Exception as error:
            print(name, str(error), flush=True)
            if getattr(error, 'code', None) in (403, 429):
                break
    print(f'Discovery finished: checked={len(seen)} added={added}', flush=True)

if __name__ == '__main__':
    main()
