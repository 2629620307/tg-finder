import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app
from membership import register

class ReleaseAcceptance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = patch.object(app, 'DB_PATH', Path(self.tmp.name)/'test.db')
        self.db.start()
        self.addCleanup(self.db.stop)
        self.key = patch.object(app, 'ADMIN_KEY', 'isolated-test-only')
        self.key.start()
        self.addCleanup(self.key.stop)
        app.init_db()
        self.client = TestClient(app.app)

    def test_literal_search_with_and_without_fts(self):
        with app.connect() as db:
            for i,title in enumerate(('a_b','axb','100%','1000','中文科技','"quoted"','a\\b')):
                name = f'example{i}'
                db.execute("INSERT INTO resources(title,category,username,url,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                           (title,'频道',name,'https://t.me/'+name,'approved','2026','2026'))
        for indexed in (False,True):
            if indexed:
                app.init_search_index()
            for q, expected in [('_','a_b'),('a_b','a_b'),('%','100%'),('100%','100%'),('科技','中文科技'),('"quoted"','"quoted"'),('a\\b','a\\b')]:
                with self.subTest(indexed=indexed,q=q):
                    result=app.search(q=q,category='频道')
                    self.assertEqual([x['title'] for x in result['items']], [expected])

    def test_vip_stats_parse_expiries(self):
        now=datetime.now(timezone.utc)
        with app.connect() as db:
            for i, expiry in enumerate(('invalid', '9999-01-01T00:00:00', (now+timedelta(days=1)).isoformat(), (now-timedelta(days=1)).isoformat(), (now+timedelta(days=1)).astimezone(timezone(timedelta(hours=-7))).isoformat())):
                register(db,str(i))
                db.execute('UPDATE members SET vip_until=? WHERE uid=?',(expiry,str(i)))
        self.assertEqual(self.client.get('/api/admin/member-growth').status_code,401)
        result=self.client.get('/api/admin/member-growth',headers={'x-admin-key':'isolated-test-only'}).json()
        self.assertEqual(result['total'],5)
        self.assertEqual(result['vip'],2)

    def test_health_revision_and_admin_integrity(self):
        with patch.dict('os.environ',{'RAILWAY_GIT_COMMIT_SHA':'a'*40}):
            self.assertEqual(self.client.get('/health').json()['revision'],'a'*40)
        with patch.dict('os.environ',{'RAILWAY_GIT_COMMIT_SHA':'not-a-commit'}):
            self.assertIsNone(self.client.get('/health').json()['revision'])
        self.assertEqual(self.client.get('/api/admin/operational-health').status_code,401)
        response=self.client.get('/api/admin/operational-health',headers={'x-admin-key':'isolated-test-only'})
        self.assertTrue(response.json()['database_ok'])
        self.assertEqual(response.headers['cache-control'],'no-store')
