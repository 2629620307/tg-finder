import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import collector_v7 as v7
import resource_health

class V7Tests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(v7.normalize(' @Telegram '), 'telegram')
        self.assertIsNone(v7.normalize('+private'))
        self.assertIsNone(v7.normalize('https://t.me/test'))
    def test_queue_dedup(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(v7,'DB_PATH',Path(tmp)/'test.db'):
            v7.init()
            with v7.connect() as db:
                v7.enqueue(db,['Telegram','@telegram','bad!'])
                self.assertEqual(db.execute('SELECT count(*) FROM discovery_queue').fetchone()[0],1)
    def test_archive(self):
        import time
        with tempfile.TemporaryDirectory() as tmp, patch.object(v7,'DB_PATH',Path(tmp)/'test.db'):
            v7.init()
            with v7.connect() as db:
                db.execute('CREATE TABLE resources(username TEXT, status TEXT, category TEXT)')
                db.executemany('INSERT INTO resources VALUES (?,?,?)',[('telegram','approved','频道'),('other','approved','频道')])
                db.execute('INSERT INTO discovery_health VALUES (?,?,?)',('telegram',3,time.time()))
            self.assertEqual(resource_health.archive_missing(),1)
            with v7.connect() as db:
                self.assertEqual(db.execute("SELECT status FROM resources WHERE username='other'").fetchone()[0],'approved')

if __name__ == '__main__':
    unittest.main()
