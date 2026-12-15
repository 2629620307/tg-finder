import unittest
from unittest.mock import patch
import bot

class BotV8Tests(unittest.TestCase):
    @patch('bot.ads', return_value={'items': []})
    @patch('bot.popular', return_value=[])
    @patch('bot.search', return_value={'total':20,'items':[]})
    def test_category_page(self, search, popular, ads):
        result=bot.reply('/page 2 /cat 频道 news')
        search.assert_called_once_with(q='news',category='频道',limit=5,offset=5)
        self.assertIn('/page 3 /cat 频道 news',result)

    @patch('bot.ads', return_value={'items':[{'title':'Sponsor','url':'https://t.me/example'}]})
    @patch('bot.popular', return_value=[])
    @patch('bot.search', return_value={'total':0,'items':[]})
    def test_ad_label(self, search, popular, ads):
        self.assertIn('【广告 / Sponsored】',bot.reply('news'))

    def test_invalid_page(self):
        self.assertIn('用法',bot.reply('/page x news'))
