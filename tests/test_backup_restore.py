import sqlite3
import tempfile
import unittest
from pathlib import Path

class BackupRestoreTests(unittest.TestCase):
    def test_online_backup_and_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'source.db'
            backup=Path(tmp)/'backup.db'
            restored=Path(tmp)/'restored.db'
            with sqlite3.connect(source) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('CREATE TABLE resources(id INTEGER PRIMARY KEY,title TEXT)')
                db.executemany('INSERT INTO resources(title) VALUES(?)',[(str(i),) for i in range(1000)])
                db.commit()
                with sqlite3.connect(backup) as dest:
                    db.backup(dest)
                db.execute('DELETE FROM resources')
            with sqlite3.connect(backup) as snap, sqlite3.connect(restored) as dest:
                snap.backup(dest)
                self.assertEqual(dest.execute('PRAGMA integrity_check').fetchone()[0],'ok')
                self.assertEqual(dest.execute('SELECT count(*) FROM resources').fetchone()[0],1000)
                self.assertEqual(dest.execute('SELECT title FROM resources WHERE id=1000').fetchone()[0],'999')
