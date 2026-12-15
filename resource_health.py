"""Conservative removal of repeatedly missing public channels; reversible."""
import time
from collector_v7 import connect, init

def archive_missing():
    init()
    with connect() as db:
        cur = db.execute("""UPDATE resources SET status='unavailable'
            WHERE status='approved' AND category IN ('频道','群组')
            AND lower(username) IN (SELECT username FROM discovery_health
            WHERE missing>=3 AND checked>=?)""", (time.time()-86400,))
        return cur.rowcount

if __name__ == '__main__':
    print('Archived:', archive_missing())
