import sqlite3
import unittest
from datetime import datetime, timezone, timedelta
from membership import is_vip, init, register, redeem

class ExpiryTests(unittest.TestCase):
    def test_offsets(self):
        now=datetime.now(timezone.utc)
        self.assertFalse(is_vip((now-timedelta(hours=1)).astimezone(timezone(timedelta(hours=8))).isoformat()))
        self.assertTrue(is_vip((now+timedelta(hours=1)).astimezone(timezone(timedelta(hours=-8))).isoformat()))
    def test_invalid(self):
        for value in (None,'invalid','2999-01-01T00:00:00'):
            self.assertFalse(is_vip(value))
    def test_redeem_invalid_legacy_expiry(self):
        with sqlite3.connect(':memory:') as db:
            init(db)
            register(db,'user')
            db.execute("UPDATE members SET points=10,vip_until='invalid' WHERE uid='user'")
            self.assertTrue(is_vip(redeem(db,'user')))
            self.assertEqual(db.execute("SELECT points FROM members WHERE uid='user'").fetchone()[0],0)
