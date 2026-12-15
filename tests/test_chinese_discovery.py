import unittest
from review import suggest
from keyword_discovery import directory_names

class ChineseDiscoveryTests(unittest.TestCase):
    def test_mixed(self):
        self.assertEqual(suggest('Fragment Monitor','The channel sends notifications and updates. 商业合作','fragment_monitor')['language'],'英文')
    def test_chinese(self):
        self.assertEqual(suggest('每日消费电子观察','中文科技新闻与软件资讯','ce_observe')['language'],'中文')
    def test_directory(self):
        self.assertEqual(directory_names('https://t.me/SSPAI https://t.me/sspai https://t.me/share https://t.me/+private'),['sspai'])

if __name__=='__main__':
    unittest.main()
