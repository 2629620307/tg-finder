"""V7 bounded public-channel discovery; no private data or login required."""
import os
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.error import HTTPError
from collector import DB_PATH, fetch, store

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

def enqueue(db, names):
    db.executemany("INSERT OR IGNORE INTO discovery_queue(username) VALUES (?)",
                   [(n,) for raw in names if (n := normalize(raw))])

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
        enqueue(db, os.getenv('COLLECTOR_SEEDS', 'telegram,telegramtips,durov').split(','))
        enqueue(db, [r[0] for r in db.execute(
            "SELECT username FROM resources WHERE status='approved' AND category='频道'")])
    checked = added = 0
    errors = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while checked < budget:
            with connect() as db:
                batch = db.execute("SELECT username, failures FROM discovery_queue WHERE due<=? ORDER BY CASE WHEN due=0 THEN 0 ELSE 1 END, due, username LIMIT ?",
                                   (time.time(), min(workers, budget-checked))).fetchall()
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
                    added += int(store(name, parser))
                with connect() as db:
                    if parser is not None:
                        enqueue(db, parser.links)
                        db.execute("INSERT OR REPLACE INTO discovery_health VALUES (?,0,?)", (name, now))
                        db.execute("UPDATE discovery_queue SET due=?,failures=0 WHERE username=?", (now+86400,name))
                    else:
                        delay = 86400 if blocked else min(86400, 300*2**min(failures,8))
                        db.execute("UPDATE discovery_queue SET due=?,failures=failures+1 WHERE username=?", (now+delay,name))
                        # Ambiguous missing previews and rate limits never trigger removal.
                        if code in (404, 410):
                            db.execute("""INSERT INTO discovery_health VALUES (?,1,?)
                                ON CONFLICT(username) DO UPDATE SET missing=missing+1,checked=excluded.checked""",(name,now))
            if blocked:
                print('Provider restricted requests; stopping this run.', flush=True)
                break
            time.sleep(5)
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS collector_summary (id INTEGER PRIMARY KEY CHECK(id=1), checked INTEGER, added INTEGER, errors TEXT, finished REAL)")
        import json
        db.execute("INSERT OR REPLACE INTO collector_summary VALUES(1,?,?,?,?)",(checked,added,json.dumps(errors),time.time()))
    print(f'V7 checked={checked} added={added} errors={errors}', flush=True)

if __name__ == '__main__':
    main()
