import sqlite3
import unittest
from review import publish_public,init_audit

class PublishTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.db.execute('CREATE TABLE resources(id INTEGER PRIMARY KEY,username TEXT,url TEXT,status TEXT,updated_at TEXT)')
        self.db.execute("INSERT INTO resources VALUES(1,'example','https://t.me/example','pending','')")
    def tearDown(self):
        self.db.close()
    def test_public(self):
        self.assertTrue(publish_public(self.db,'example','中文科技','软件资讯'))
        self.assertFalse(publish_public(self.db,'example','中文科技','软件资讯'))
    def test_risk(self):
        self.assertFalse(publish_public(self.db,'example','诈骗',''))
    def test_hold(self):
        init_audit(self.db)
        self.db.execute("INSERT INTO review_hold VALUES('example')")
        self.assertFalse(publish_public(self.db,'example','中文科技',''))
    def test_wrong_url(self):
        self.db.execute("UPDATE resources SET url='https://example.org'")
        self.assertFalse(publish_public(self.db,'example','中文科技',''))
