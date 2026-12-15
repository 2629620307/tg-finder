import unittest
from collector import PageParser, PublicTelegramRedirect
from urllib.request import Request
from urllib.error import HTTPError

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

    def test_redirect_stays_on_public_telegram_host(self):
        handler = PublicTelegramRedirect()
        req = Request('https://t.me/s/valid_channel')
        for target in ('https://example.org/', 'http://t.me/valid_channel', 'https://t.me@example.org/', 'https://t.me:8443/valid_channel'):
            with self.subTest(target=target), self.assertRaises(HTTPError):
                handler.redirect_request(req, None, 302, 'Found', {}, target)
        redirected = handler.redirect_request(req, None, 302, 'Found', {}, 'https://t.me/valid_channel')
        self.assertEqual(redirected.full_url, 'https://t.me/valid_channel')
