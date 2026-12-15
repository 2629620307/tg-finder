import unittest
from collector import PageParser

class MalformedLinkTests(unittest.TestCase):
    def test_malformed_link_does_not_abort_discovery(self):
        parser = PageParser()
        parser.feed('<a href="https://[broken">bad</a><a href="https://t.me/valid_channel">good</a>')
        self.assertEqual(parser.links, {'valid_channel'})

    def test_valueless_attributes_do_not_abort_discovery(self):
        parser = PageParser()
        parser.feed('<div class></div><a href>bad</a><meta property="og:title" content><a href="https://t.me/valid_channel">good</a>')
        self.assertEqual(parser.links, {'valid_channel'})
        self.assertEqual(parser.meta['og:title'], '')
