import unittest
from unittest.mock import patch
import bot

class VipAdsTests(unittest.TestCase):
    def test_vip_skips_ads_and_delivery(self):
        with patch.object(bot,'popular'), patch.object(bot,'search',return_value={'items':[],'total':0}), patch.object(bot,'ads',return_value={'items':[{'id':7,'title':'Sponsor','url':'https://t.me/sponsor'}]}) as ads:
            delivery=[]
            self.assertNotIn('Sponsored',bot.reply('test',delivery,vip=True))
            ads.assert_not_called()
            self.assertEqual(delivery,[])
            self.assertIn('Sponsored',bot.reply('test',delivery,vip=False))
            self.assertEqual(delivery,[7])
