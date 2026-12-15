import unittest
from collector_v7 import batch_size
class QuotaTests(unittest.TestCase):
    def test_boundaries(self):
        for quota in (7,9):
            checked=preferred=fresh=0
            while checked<30:
                n=batch_size(checked,30,2,quota)
                self.assertGreater(n,0)
                preferred+=n if checked%10<quota else 0
                fresh+=n if checked%10<6 else 0
                checked+=n
            self.assertEqual(preferred,quota*3)
            self.assertEqual(fresh,18)
