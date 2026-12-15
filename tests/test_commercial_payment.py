import unittest
import sqlite3
from contextlib import contextmanager
from unittest.mock import patch
import app
import commercial
from fastapi import HTTPException

class PaymentTests(unittest.TestCase):
    def test_activation_and_duplicate(self):
        db=sqlite3.connect(':memory:')
        db.row_factory=sqlite3.Row
        @contextmanager
        def connect():
            with db:
                yield db
        try:
            db.execute("CREATE TABLE resources(id INTEGER PRIMARY KEY,status TEXT)")
            db.execute("INSERT INTO resources VALUES(1,'approved')")
            commercial.init_requests(db)
            db.execute("INSERT INTO ad_requests(resource_id,days,status,created) VALUES(1,7,'accepted','now')")
            db.commit()
            with patch.object(commercial,'connect',connect),patch.object(commercial,'require_admin'):
                item=commercial.PaymentRecord(amount_minor=10000,currency='CNY',reference='test-ref')
                result=commercial.record_payment(1,item,None)
                self.assertTrue(result['activated'])
                self.assertEqual(db.execute("SELECT count(*) FROM ads WHERE active=1").fetchone()[0],1)
                with self.assertRaises(HTTPException):
                    commercial.record_payment(1,item,None)
                self.assertEqual(commercial.revenue(None)['items'][0]['amount_minor'],10000)
        finally:
            db.close()
