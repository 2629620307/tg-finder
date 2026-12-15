import unittest, sqlite3
from membership import register,identity,is_vip,redeem
class MemberTests(unittest.TestCase):
    def test_referral_once(self):
        with sqlite3.connect(':memory:') as db:
            code,_,_=register(db,'a')
            register(db,'b',code)
            register(db,'b',code)
            self.assertEqual(register(db,'a',code)[1],1)
            self.assertFalse(is_vip(None))
    def test_identity(self):
        self.assertEqual(identity(123,'secret'),identity(123,'secret'))
        self.assertNotEqual(identity(123,'secret'),identity(124,'secret'))
    def test_redeem(self):
        with sqlite3.connect(':memory:') as db:
            code,_,_=register(db,'a')
            for i in range(10):
                register(db,'invite'+str(i),code)
            self.assertTrue(is_vip(redeem(db,'a')))
            self.assertIsNone(redeem(db,'a'))
            self.assertEqual(register(db,'a')[1],0)
