import unittest
from unittest.mock import patch
from institution_verify import Links,verified
class InstitutionTests(unittest.TestCase):
    def test_exact(self):
        p=Links()
        p.feed('<a href="https://t.me/OfficialNews">yes</a><a href="https://evil.example/t.me/fake">no</a><a href="https://t.me/other/123">no</a>')
        self.assertEqual(p.names,{'officialnews'})
    def test_default(self):
        with patch.dict('os.environ',{'TRUSTED_INSTITUTION_PAGES':'{}'}):
            self.assertFalse(verified('officialnews'))
    def test_invalid(self):
        with patch.dict('os.environ',{'TRUSTED_INSTITUTION_PAGES':'{"officialnews":"http://example.org"}'}):
            self.assertFalse(verified('officialnews'))
