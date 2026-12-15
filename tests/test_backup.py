import tempfile, sqlite3, unittest
from pathlib import Path
from unittest.mock import patch
import backup

class BackupTests(unittest.TestCase):
    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'source.db'
            with sqlite3.connect(p) as db:
                db.execute('CREATE TABLE example(value TEXT)')
                db.execute("INSERT INTO example VALUES ('ok')")
            with patch.object(backup,'DB_PATH',p), patch.dict('os.environ',{'BACKUP_DIR':str(Path(tmp)/'snapshots')}):
                target=backup.backup()
            with sqlite3.connect(target) as db:
                self.assertEqual(db.execute('SELECT value FROM example').fetchone()[0],'ok')
