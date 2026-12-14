import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request
from html.parser import HTMLParser

DB_PATH = Path(os.getenv(
    "DATABASE_PATH",
    "/app/data/tg_finder.db"
))


class PageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            data = dict(attrs)
            key = data.get("property")
            if key:
                self.meta[key] = data.get("content", "")


def collect(username):
    username = username.strip().lstrip("@").lower()

    if not re.fullmatch(r"[a-z0-9_]{4,64}", username):
        return False

    url = "https://t.me/" + username

    request = Request(
        url,
        headers={"User-Agent": "TGFinder/1.0"}
    )

    with urlopen(request, timeout=15) as response:
        html = response.read(1000000).decode(
            "utf-8", errors="replace"
        )

    parser = PageParser()
    parser.feed(html)

    title = parser.meta.get("og:title", "").strip()
    description = parser.meta.get("og:description", "")

    if not title or not description:
        return False

    now = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(DB_PATH, timeout=15) as conn:
        conn.execute("BEGIN IMMEDIATE")

        exists = conn.execute(
            "SELECT id FROM resources WHERE lower(username)=?",
            (username,)
        ).fetchone()

        if exists:
            return False

        conn.execute(
            """INSERT INTO resources
            (title, category, username, url,
             description, tags, language,
             status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                title[:100], "其他", username, url,
                description[:500], "自动采集", "不限",
                "pending", now, now
            )
        )

    return True


if __name__ == "__main__":
    import time

    seeds = os.getenv("COLLECTOR_SEEDS", "telegram")
    for username in seeds.split(",")[:50]:
        try:
            print(username, collect(username))
        except Exception as error:
            print(username, str(error))
        time.sleep(3)
