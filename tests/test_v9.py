import json, unittest
from unittest.mock import patch
import bot

class V9Tests(unittest.TestCase):
    def test_navigation(self):
        bot.pages.clear()
        rows=json.loads(bot.keyboard(123,'news','第 1 页 · 共 10 条\n下一页：/page 2 news'))['inline_keyboard']
        token=rows[-1][0]['callback_data']
        self.assertEqual(bot.callback_query(123,token),'/page 2 news')
        self.assertIsNone(bot.callback_query(456,token))
        with patch('bot.time.monotonic',return_value=next(iter(bot.pages.values()))[0]+901):
            self.assertIsNone(bot.callback_query(123,token))
    def test_categories(self):
        self.assertEqual(bot.callback_query(123,'cat:0'),'/cat 频道')
        self.assertIsNone(bot.callback_query(123,'cat:99'))
    @patch('bot.ads',return_value={'items':[{'id':7,'title':'Sponsor','url':'https://t.me/example'}]})
    @patch('bot.popular',return_value=[])
    @patch('bot.search',return_value={'total':0,'items':[]})
    def test_delivery(self,search,popular,ads):
        delivered=[]
        self.assertIn('Sponsored',bot.reply('news',delivered))
        self.assertEqual(delivered,[7])
