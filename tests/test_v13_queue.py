import sqlite3
import unittest
from collector_v7 import enqueue

class QueueTests(unittest.TestCase):
    def test_deleted_and_duplicates(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE discovery_queue(username TEXT PRIMARY KEY)')
            db.execute('CREATE TABLE deleted_handles(username TEXT PRIMARY KEY)')
            db.execute("INSERT INTO deleted_handles VALUES('blocked')")
            enqueue(db,['blocked','@BLOCKED','Example','example',None],priority=1)
            self.assertEqual(db.execute('SELECT username FROM discovery_queue').fetchall(),[('example',)])
            self.assertEqual(db.execute('SELECT username FROM discovery_priority').fetchall(),[('example',)])
