import unittest
from unittest.mock import patch
import collector

class CollectorHandleTests(unittest.TestCase):
    def test_invalid_handles_never_make_requests(self):
        with patch.object(collector, 'urlopen') as request:
            for handle in ('', '../private', 'joinchat/abc', '+invite', 'abc?query=1', 'a'*33):
                with self.subTest(handle=handle):
                    self.assertIsNone(collector.fetch(handle))
            request.assert_not_called()
