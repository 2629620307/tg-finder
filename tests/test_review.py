import unittest,os,sqlite3
from unittest.mock import patch
from review import suggest,trusted,auto_review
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
        db.execute('CREATE TABLE resources(username,title,status,tags,updated_at)')
        db.execute("INSERT INTO resources VALUES('example','Official','pending','自动采集','')")
        with patch.dict(os.environ,{'TRUSTED_INSTITUTION_HANDLES':'example'}):
            self.assertTrue(auto_review(db,'example','Official',''))
            self.assertFalse(auto_review(db,'example','Official',''))
