import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
import app

class SearchIndexTests(unittest.TestCase):
    def test_index_sync(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DB_PATH',Path(tmp)/'test.db'):
            app.init_db()
            app.init_search_index()
            with app.connect() as db:
                db.execute("INSERT INTO resources(title,category,username,url,status,created_at,updated_at) VALUES('全球科技新闻','频道','example','https://t.me/example','approved','1','1')")
            self.assertEqual(app.search(q='科技新闻')['total'],1)
            with app.connect() as db:
                db.execute("UPDATE resources SET title='其他内容',status='pending'")
            self.assertEqual(app.search(q='科技新闻')['total'],0)
            self.assertEqual(app.search(q='其他内容')['total'],0)
