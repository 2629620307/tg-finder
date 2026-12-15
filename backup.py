"""Local consistent SQLite snapshot; keep on persistent private volume."""
import os, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from collector import DB_PATH

def backup():
    folder=Path(os.getenv('BACKUP_DIR',str(DB_PATH.parent/'backups')))
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)
    target=folder/('tg-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'.sqlite')
    fd=os.open(target,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
    os.close(fd)
    try:
        with sqlite3.connect(DB_PATH) as src, sqlite3.connect(target) as dst:
            src.backup(dst)
            if dst.execute('PRAGMA integrity_check').fetchone()[0]!='ok':
                raise RuntimeError('Backup integrity failed')
    except Exception:
        target.unlink(missing_ok=True)
        raise
    # Keep a bounded number of verified snapshots to limit disk consumption.
    keep=max(1,min(30,int(os.getenv('BACKUP_KEEP','2'))))
    snapshots=sorted(folder.glob('tg-*.sqlite'),reverse=True)
    for old in snapshots[keep:]:
        if old.is_file() and not old.is_symlink():
            old.unlink()
    return target

if __name__=='__main__':
    print(backup())
