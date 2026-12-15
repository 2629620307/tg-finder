import unittest
from keyword_discovery import quality_names
class QualityDirectoryTests(unittest.TestCase):
    def test_quality(self):
        body='中文编程 https://t.me/pythonzh\n博彩科技 https://t.me/badexample\nordinary https://t.me/ordinaryexample\n教育 https://t.me/learnexample'
        self.assertEqual(quality_names(body),['learnexample','pythonzh'])
