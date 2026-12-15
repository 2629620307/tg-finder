"""V7 bounded public-channel discovery; no private data or login required."""
import os
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError
from collector import DB_PATH, fetch, store
from institution_verify import pages
from review import init_audit, suggest

def connect():
    return sqlite3.connect(DB_PATH, timeout=30)

def normalize(name):
    name = name.strip().lstrip('@').lower()
    return name if re.fullmatch(r'[a-z0-9_]{5,32}', name) else None

def init():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS discovery_queue (
            username TEXT PRIMARY KEY, due REAL NOT NULL DEFAULT 0,
            failures INTEGER NOT NULL DEFAULT 0)""")
        db.execute("""CREATE TABLE IF NOT EXISTS discovery_health (
            username TEXT PRIMARY KEY, missing INTEGER NOT NULL DEFAULT 0,
            checked REAL NOT NULL)""")

def enqueue(db, names, priority=0):
    db.execute("CREATE TABLE IF NOT EXISTS discovery_priority(username TEXT PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS deleted_handles(username TEXT PRIMARY KEY)")
    blocked={row[0] for row in db.execute("SELECT username FROM deleted_handles")}
    valid=[(n,) for raw in names if isinstance(raw,str) and (n := normalize(raw)) and n not in blocked]
    db.executemany("INSERT OR IGNORE INTO discovery_queue(username) VALUES (?)",valid)
    if priority: db.executemany("INSERT OR IGNORE INTO discovery_priority VALUES (?)",valid)

def batch_size(checked,budget,workers,quota):
    slot=checked%10
    boundary=min(x for x in (6,quota,10) if x>slot)
    return min(workers,budget-checked,boundary-slot)

def inspect(name):
    try:
        return name, fetch(name), None
    except Exception as exc:
        return name, None, getattr(exc, 'code', 0) or 0

def main():
    init()
    budget = min(50, max(1, int(os.getenv('V7_LIMIT', '30'))))
    workers = min(2, max(1, int(os.getenv('V7_WORKERS', '2'))))
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS deleted_handles(username TEXT PRIMARY KEY)")
        db.execute("DELETE FROM discovery_queue WHERE username IN (SELECT username FROM deleted_handles)")
        enqueue(db, os.getenv('COLLECTOR_SEEDS', 'telegram,telegramtips,durov').split(','))
        enqueue(db, [r[0] for r in db.execute(
            "SELECT username FROM resources WHERE status='approved' AND category IN ('频道','群组')")])
        init_audit(db)
        db.execute("CREATE TABLE IF NOT EXISTS language_recheck_v2(id INTEGER PRIMARY KEY)")
        for rid,title,description,username in db.execute("SELECT id,title,description,username FROM resources WHERE status IN ('pending','approved') AND id NOT IN (SELECT id FROM language_recheck_v2) ORDER BY id LIMIT 500").fetchall():
            db.execute("UPDATE resources SET language=? WHERE id=?",(suggest(title,description or '',username)['language'],rid))
            db.execute("INSERT INTO language_recheck_v2 VALUES(?)",(rid,))
        db.execute("CREATE TABLE IF NOT EXISTS historical_recheck_v3(username TEXT PRIMARY KEY)")
        for (name,) in db.execute("SELECT username FROM resources WHERE status='pending' AND category IN ('频道','群组') AND username NOT IN (SELECT username FROM historical_recheck_v3) ORDER BY CASE WHEN language='中文' THEN 0 ELSE 1 END,id LIMIT 500").fetchall():
            if not normalize(name): continue
            enqueue(db,[name],priority=int(db.execute("SELECT 1 FROM resources WHERE username=? AND language='中文'",(name,)).fetchone() is not None))
            db.execute("UPDATE discovery_queue SET due=0 WHERE username=? AND failures=0",(name,))
            db.execute("INSERT OR IGNORE INTO historical_recheck_v3 VALUES(?)",(name,))
        names=list(pages())[:200]
        enqueue(db,names)
        # Recheck eligible historical pending channels, without overriding provider backoff.
        db.execute("CREATE TABLE IF NOT EXISTS institution_recheck(username TEXT PRIMARY KEY)")
        for name in names:
            if db.execute("SELECT 1 FROM resources WHERE username=? AND status='pending' AND tags='自动采集'",(name,)).fetchone():
                if db.execute("INSERT OR IGNORE INTO institution_recheck VALUES(?)",(name,)).rowcount:
                    db.execute("UPDATE discovery_queue SET due=? WHERE username=? AND failures=0",(time.time()-1,name))
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS collector_heartbeat(id INTEGER PRIMARY KEY, state TEXT, checked INTEGER, budget INTEGER, updated REAL)")
        db.execute("INSERT OR REPLACE INTO collector_heartbeat VALUES(1,'running',0,?,?)",(budget,time.time()))
    checked = added = 0
    auto_approved=0
    published=0
    published_zh=0
    trusted_checked=0
    errors = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while checked < budget:
            with connect() as db:
                total,zh=db.execute("SELECT count(*),coalesce(sum(language='中文'),0) FROM resources WHERE status='approved'").fetchone()
                quota=9 if zh/max(1,total)<0.7 else 7
                # Reserve new Chinese candidates separately from historical rechecks.
                prefer=int(checked % 10 < quota)
                fresh=int(checked % 10 < 6)
                batch = db.execute("""SELECT q.username,q.failures FROM discovery_queue q
                    WHERE q.due<=? AND q.username NOT IN (SELECT username FROM deleted_handles)
                    ORDER BY CASE WHEN (EXISTS (SELECT 1 FROM discovery_priority p WHERE p.username=q.username))=? THEN 0 ELSE 1 END,
                    CASE WHEN (NOT EXISTS (SELECT 1 FROM resources r WHERE lower(r.username)=q.username))=? THEN 0 ELSE 1 END,
                    CASE WHEN EXISTS (SELECT 1 FROM resources r WHERE r.username=q.username AND r.status='pending' AND r.language='中文') THEN 0 WHEN NOT EXISTS (SELECT 1 FROM resources r WHERE r.username=q.username AND r.status='approved') THEN 1 ELSE 2 END,
                    q.due,q.username LIMIT ?""",(time.time(),prefer,fresh,batch_size(checked,budget,workers,quota))).fetchall()
            if not batch:
                break
            results = list(pool.map(inspect, [r[0] for r in batch]))
            checked += len(results)
            blocked = any(code in (403, 429) for _, _, code in results)
            for (name, parser, code), (_, failures) in zip(results, batch):
                now = time.time()
                if parser is None:
                    errors[code or 'no_preview'] = errors.get(code or 'no_preview',0)+1
                if parser is not None:
                    with connect() as db:
                        before=db.execute("SELECT status FROM resources WHERE username=?",(name,)).fetchone()
                    added += int(store(name, parser))
                    with connect() as db:
                        after=db.execute("SELECT status,language FROM resources WHERE username=?",(name,)).fetchone()
                    changed=int(bool(after and after[0]=='approved' and (not before or before[0]!='approved')))
                    published+=changed
                    published_zh+=int(bool(changed and after[1]=='中文'))
                    if name in names:
                        trusted_checked+=1
                        auto_approved+=changed
                with connect() as db:
                    if parser is not None:
                        enqueue(db, sorted(parser.links - {name})[:50], priority=int(bool(after and after[1]=='中文')))
                        db.execute("INSERT OR REPLACE INTO discovery_health VALUES (?,0,?)", (name, now))
                        db.execute("UPDATE discovery_queue SET due=?,failures=0 WHERE username=?", (now+86400,name))
                    else:
                        delay = 86400 if blocked else min(86400, 300*2**min(failures,8))
                        db.execute("UPDATE discovery_queue SET due=?,failures=failures+1 WHERE username=?", (now+delay,name))
                        # Ambiguous missing previews and rate limits never trigger removal.
                        if code in (404, 410):
                            db.execute("""INSERT INTO discovery_health VALUES (?,1,?)
                                ON CONFLICT(username) DO UPDATE SET missing=missing+1,checked=excluded.checked""",(name,now))
            with connect() as db:
                db.execute("UPDATE collector_heartbeat SET checked=?,updated=? WHERE id=1",(checked,time.time()))
            if blocked:
                print('Provider restricted requests; stopping this run.', flush=True)
                break
            time.sleep(5)
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS collector_summary (id INTEGER PRIMARY KEY CHECK(id=1), checked INTEGER, added INTEGER, errors TEXT, finished REAL)")
        db.execute('CREATE TABLE IF NOT EXISTS institution_summary (id INTEGER PRIMARY KEY, configured INTEGER, checked INTEGER, approved INTEGER, finished REAL)')
        db.execute('INSERT OR REPLACE INTO institution_summary VALUES(1,?,?,?,?)',(len(names),trusted_checked,auto_approved,time.time()))
        db.execute("UPDATE collector_heartbeat SET state='finished',checked=?,updated=? WHERE id=1",(checked,time.time()))
        db.execute('CREATE TABLE IF NOT EXISTS daily_publication(day TEXT PRIMARY KEY, published INTEGER NOT NULL)')
        db.execute("INSERT INTO daily_publication VALUES(date('now'),?) ON CONFLICT(day) DO UPDATE SET published=published+excluded.published",(published,))
        db.execute("CREATE TABLE IF NOT EXISTS daily_chinese_publication(day TEXT PRIMARY KEY,published INTEGER NOT NULL)")
        db.execute("INSERT INTO daily_chinese_publication VALUES(date('now'),?) ON CONFLICT(day) DO UPDATE SET published=published+excluded.published",(published_zh,))
        import json
        db.execute("INSERT OR REPLACE INTO collector_summary VALUES(1,?,?,?,?)",(checked,added,json.dumps(dict(errors,auto_published=published)),time.time()))
    print(f'V7 checked={checked} added={added} errors={errors}', flush=True)

if __name__ == '__main__':
    main()
