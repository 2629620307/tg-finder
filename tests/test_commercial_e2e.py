import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import app

class CommercialE2E(unittest.TestCase):
    def test_order_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DB_PATH',Path(tmp)/'test.db'), patch.object(app,'ADMIN_KEY','test-only-key'):
            app.init_db()
            with app.connect() as db:
                db.execute("INSERT INTO resources(title,category,username,url,status,created_at,updated_at) VALUES('Test','频道','testchannel','https://t.me/testchannel','approved','2026','2026')")
            client=TestClient(app.app)
            headers={'x-admin-key':'test-only-key'}
            self.assertEqual(client.get('/api/admin/revenue').status_code,401)
            order=client.post('/api/ad-requests',json={'resource_id':1,'days':7})
            self.assertEqual(order.status_code,200)
            oid=order.json()['id']
            base=f'/api/admin/ad-requests/{oid}'
            self.assertEqual(client.post(base+'/resolve?accepted=true',headers=headers).status_code,200)
            self.assertEqual(client.get('/api/ads').json()['items'],[])
            payment={'amount_minor':10000,'currency':'CNY','reference':'e2e-test-only'}
            self.assertEqual(client.post(base+'/record-payment',headers=headers,json=payment).status_code,200)
            self.assertEqual(len(client.get('/api/ads').json()['items']),1)
            self.assertEqual(client.post(base+'/record-payment',headers=headers,json=payment).status_code,409)
            self.assertEqual(client.get('/api/admin/revenue',headers=headers).json()['items'][0]['amount_minor'],10000)

    def test_admin_vip_legacy_expiry(self):
        from datetime import datetime, timezone, timedelta
        from membership import register
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DB_PATH',Path(tmp)/'test.db'), patch.object(app,'ADMIN_KEY','test-only-key'):
            app.init_db()
            with app.connect() as db:
                code, _, _ = register(db, 'test-member')
            client=TestClient(app.app)
            headers={'x-admin-key':'test-only-key'}
            for expiry in ('invalid', '2026-01-01T00:00:00', (datetime.now(timezone.utc)+timedelta(days=30)).isoformat()):
                with self.subTest(expiry=expiry):
                    with app.connect() as db:
                        db.execute("UPDATE members SET vip_until=? WHERE code=?", (expiry,code))
                    before=datetime.now(timezone.utc)
                    payload={'code':code,'days':7}
                    self.assertEqual(client.post('/api/admin/vip',json=payload).status_code,401)
                    response=client.post('/api/admin/vip',headers=headers,json=payload)
                    self.assertEqual(response.status_code,200)
                    actual=datetime.fromisoformat(response.json()['vip_until'])
                    expected=(datetime.fromisoformat(expiry) if expiry.endswith('+00:00') else before)+timedelta(days=7)
                    self.assertGreaterEqual(actual,expected)
                    self.assertLess(actual,expected+timedelta(seconds=10))
                    with app.connect() as db:
                        self.assertEqual(db.execute("SELECT vip_until FROM members WHERE code=?", (code,)).fetchone()[0],response.json()['vip_until'])
