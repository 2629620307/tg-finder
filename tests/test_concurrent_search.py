import tempfile
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import app

class ConcurrentSearchTests(unittest.TestCase):
    def test_parallel_search(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DB_PATH',Path(tmp)/'test.db'):
            app.init_db()
            app.init_search_index()
            with app.connect() as db:
                db.executemany("""INSERT INTO resources(title,category,username,url,status,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    [('科技新闻','频道',f'test_{i}',f'https://t.me/test_{i}','approved','2026','2026') for i in range(1000)])
            with ThreadPoolExecutor(max_workers=8) as pool:
                results=list(pool.map(lambda _:app.search(q='科技新闻',limit=5),range(64)))
            self.assertTrue(all(x['total']==1000 and len(x['items'])==5 for x in results))
