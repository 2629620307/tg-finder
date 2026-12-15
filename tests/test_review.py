import unittest,os,sqlite3
from unittest.mock import patch
from review import suggest,trusted,auto_review,init_audit,reconsider
class ReviewTests(unittest.TestCase):
    def test_language(self):
        self.assertEqual(suggest('科技新闻','','example')['language'],'中文')
    def test_risk(self):
        self.assertTrue(suggest('casino','','example')['risk'])
    def test_allowlist(self):
        with patch.dict(os.environ,{'TRUSTED_INSTITUTION_HANDLES':'example'}):
            self.assertTrue(trusted('example','Official news',''))
            self.assertFalse(trusted('other','Official news',''))
            self.assertFalse(trusted('example','casino',''))
    def test_auto(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE resources(id INTEGER PRIMARY KEY,username,title,status,tags,updated_at)')
        db.execute("INSERT INTO resources VALUES(1,'example','Official','pending','自动采集','')")
        with patch.dict(os.environ,{'TRUSTED_INSTITUTION_HANDLES':'example'}):
            self.assertTrue(auto_review(db,'example','Official',''))
            self.assertFalse(auto_review(db,'example','Official',''))

    def test_audit_hold(self):
        db=sqlite3.connect(':memory:')
        db.execute('CREATE TABLE resources(id INTEGER PRIMARY KEY,username,title,status,tags,updated_at)')
        db.execute("INSERT INTO resources VALUES(1,'example','Official','approved','自动采集','')")
        self.assertTrue(reconsider(db,'example','казино',''))
        self.assertEqual(db.execute('SELECT new_status FROM review_events').fetchone()[0],'pending')
        with patch.dict(os.environ,{'TRUSTED_INSTITUTION_HANDLES':'example'}):
            self.assertFalse(auto_review(db,'example','Official',''))
