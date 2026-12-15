import os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from datetime import datetime, timezone, timedelta
import app
import commercial

class CommercialTests(unittest.TestCase):
    def test_rank_and_ads(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(app,'DB_PATH',Path(tmp)/'db.sqlite'), patch.object(app,'ADMIN_KEY','test-only'):
            app.init_db()
            with app.connect() as db:
                db.executemany("INSERT INTO resources(title,category,username,url,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",[
                    ('News','频道','newsroom','https://t.me/newsroom','approved','2020','2020'),
                    ('Other news','频道','othernews','https://t.me/othernews','approved','2021','2021')])
            self.assertEqual(app.search(q='News')['items'][0]['title'],'News')
            from starlette.requests import Request
            request=Request({'type':'http','headers':[(b'x-admin-key',b'test-only')]})
            item=commercial.AdIn(resource_id=1,label='Sponsor',expires=datetime.now(timezone.utc)+timedelta(days=1))
            ad=commercial.create_ad(item,request)
            self.assertTrue(commercial.ads()['items'][0]['sponsored'])
            commercial.disable_ad(ad['id'],request)
            self.assertEqual(commercial.ads()['items'],[])
