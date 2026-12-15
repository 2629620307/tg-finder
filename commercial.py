"""Commercial management API: manually reviewed sponsored listings."""
from datetime import datetime, timezone
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from app import connect, require_admin
router = APIRouter()

def init_ads():
    with connect() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS ads (
          id INTEGER PRIMARY KEY, resource_id INTEGER NOT NULL,
          label TEXT NOT NULL, expires TEXT NOT NULL, active INTEGER DEFAULT 0)""")

class AdIn(BaseModel):
    resource_id: int
    label: str = Field(min_length=1,max_length=80)
    expires: datetime

@router.post('/api/admin/ads')
def create_ad(item: AdIn, request: Request):
    require_admin(request)
    if item.expires.tzinfo is None or item.expires <= datetime.now(timezone.utc):
        raise HTTPException(400,'Invalid expiry')
    init_ads()
    with connect() as db:
        if not db.execute("SELECT id FROM resources WHERE id=? AND status='approved'",(item.resource_id,)).fetchone():
            raise HTTPException(400,'Resource must be approved')
        cur=db.execute("INSERT INTO ads(resource_id,label,expires,active) VALUES(?,?,?,1)",
            (item.resource_id,item.label,item.expires.astimezone(timezone.utc).isoformat()))
        return {'id':cur.lastrowid}

@router.delete('/api/admin/ads/{ad_id}')
def disable_ad(ad_id: int, request: Request):
    require_admin(request)
    init_ads()
    with connect() as db:
        db.execute('UPDATE ads SET active=0 WHERE id=?',(ad_id,))
    return {'ok':True}

@router.get('/api/ads')
def ads():
    init_ads()
    with connect() as db:
        rows=db.execute("""SELECT a.id,a.label,r.title,r.url FROM ads a JOIN resources r
            ON r.id=a.resource_id WHERE a.active=1 AND a.expires>? AND r.status='approved'
            ORDER BY a.id DESC LIMIT 5""",(datetime.now(timezone.utc).isoformat(),)).fetchall()
        return {'items':[dict(row)|{'sponsored':True} for row in rows]}

@router.get('/api/admin/stats')
def stats(request: Request):
    require_admin(request)
    init_ads()
    with connect() as db:
        return {'resources':{r[0]:r[1] for r in db.execute('SELECT status,count(*) FROM resources GROUP BY status')},
                'active_ads':db.execute('SELECT count(*) FROM ads WHERE active=1 AND expires>?',(datetime.now(timezone.utc).isoformat(),)).fetchone()[0]}

@router.get('/api/admin/ads')
def list_ads(request: Request):
    require_admin(request)
    init_ads()
    with connect() as db:
        return {'items':[dict(row) for row in db.execute('SELECT * FROM ads ORDER BY id DESC LIMIT 200')]}

@router.get('/api/admin/resources')
def list_resources(request: Request, status: str = 'approved', offset: int = 0):
    require_admin(request)
    with connect() as db:
        return {'items':[dict(row) for row in db.execute(
            'SELECT id,title,url,status FROM resources WHERE status=? ORDER BY id DESC LIMIT 100 OFFSET ?',
            (status,max(0,offset)))]}

@router.post('/api/admin/resources/{resource_id}/restore')
def restore(resource_id: int, request: Request):
    require_admin(request)
    with connect() as db:
        cur=db.execute("UPDATE resources SET status='pending' WHERE id=? AND status='unavailable'",(resource_id,))
        if not cur.rowcount:
            raise HTTPException(404,'Unavailable resource not found')
    return {'ok':True}

def record_delivery(ad_id):
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS ad_delivery(ad_id INTEGER PRIMARY KEY, deliveries INTEGER NOT NULL)")
        db.execute("INSERT INTO ad_delivery VALUES(?,1) ON CONFLICT(ad_id) DO UPDATE SET deliveries=deliveries+1",(ad_id,))

@router.get('/api/admin/ad-delivery')
def delivery_stats(request: Request):
    require_admin(request)
    with connect() as db:
        db.execute("CREATE TABLE IF NOT EXISTS ad_delivery(ad_id INTEGER PRIMARY KEY, deliveries INTEGER NOT NULL)")
        return {'items':[dict(r) for r in db.execute("SELECT * FROM ad_delivery ORDER BY deliveries DESC LIMIT 200")]}

class AdRequestIn(BaseModel):
    resource_id: int
    days: int = Field(ge=1,le=30)

def init_requests(db):
    db.execute("""CREATE TABLE IF NOT EXISTS ad_requests(
        id INTEGER PRIMARY KEY, resource_id INTEGER NOT NULL, days INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending', created TEXT NOT NULL)""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_pending_ad ON ad_requests(resource_id) WHERE status='pending'")

@router.post('/api/ad-requests')
def request_ad(item: AdRequestIn):
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        init_requests(db)
        if not db.execute("SELECT 1 FROM resources WHERE id=? AND status='approved'",(item.resource_id,)).fetchone():
            raise HTTPException(400,'Resource must be approved')
        if db.execute("SELECT count(*) FROM ad_requests WHERE status='pending'").fetchone()[0]>=200:
            raise HTTPException(429,'Request queue full')
        if db.execute("SELECT 1 FROM ad_requests WHERE resource_id=? AND status='pending'",(item.resource_id,)).fetchone():
            raise HTTPException(409,'Request already pending')
        cur=db.execute("INSERT INTO ad_requests(resource_id,days,created) VALUES(?,?,?)",(item.resource_id,item.days,datetime.now(timezone.utc).isoformat()))
        return {'id':cur.lastrowid,'status':'pending'}

@router.get('/api/admin/ad-requests')
def ad_requests(request: Request):
    require_admin(request)
    with connect() as db:
        init_requests(db)
        return {'items':[dict(r) for r in db.execute("SELECT * FROM ad_requests WHERE status='pending' ORDER BY id LIMIT 200")]}

@router.post('/api/admin/ad-requests/{request_id}/resolve')
def resolve_request(request_id: int, request: Request, accepted: bool=False):
    require_admin(request)
    with connect() as db:
        init_requests(db)
        cur=db.execute("UPDATE ad_requests SET status=? WHERE id=? AND status='pending'",('accepted' if accepted else 'rejected',request_id))
        if not cur.rowcount:
            raise HTTPException(404,'Pending request not found')
    # Acceptance is not payment confirmation and never activates an ad.
    return {'ok':True}
