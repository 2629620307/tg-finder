"""Commercial management API: manually reviewed sponsored listings."""
from datetime import datetime, timezone, timedelta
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
        return {'items':[dict(r) for r in db.execute("SELECT * FROM ad_requests WHERE status IN ('pending','accepted','paid') ORDER BY id DESC LIMIT 200")]}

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


class PaymentRecord(BaseModel):
    amount_minor: int = Field(gt=0,le=100000000)
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    reference: str = Field(min_length=4,max_length=100)

@router.post('/api/admin/ad-requests/{request_id}/record-payment')
def record_payment(request_id: int, item: PaymentRecord, request: Request):
    """Operator confirms an independently received payment; no payment processing."""
    require_admin(request)
    init_ads()
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        init_requests(db)
        db.execute("""CREATE TABLE IF NOT EXISTS ad_payments(
            request_id INTEGER PRIMARY KEY, reference TEXT UNIQUE NOT NULL,
            amount_minor INTEGER NOT NULL, currency TEXT NOT NULL, recorded TEXT NOT NULL)""")
        row=db.execute("SELECT status,resource_id,days FROM ad_requests WHERE id=?",(request_id,)).fetchone()
        if not row or row[0]!='accepted':
            raise HTTPException(409,'Only accepted unpaid requests can be recorded')
        if db.execute("SELECT 1 FROM ad_payments WHERE reference=? OR request_id=?",(item.reference,request_id)).fetchone():
            raise HTTPException(409,'Payment already recorded')
        if not db.execute("SELECT 1 FROM resources WHERE id=? AND status='approved'",(row[1],)).fetchone():
            raise HTTPException(409,'Resource no longer approved')
        expires=(datetime.now(timezone.utc)+timedelta(days=row[2])).isoformat()
        ad=db.execute("INSERT INTO ads(resource_id,label,expires,active) VALUES(?,?,?,1)",(row[1],'赞助推广',expires))
        db.execute("INSERT INTO ad_payments VALUES(?,?,?,?,?)",(request_id,item.reference,item.amount_minor,item.currency,datetime.now(timezone.utc).isoformat()))
        db.execute("UPDATE ad_requests SET status='paid' WHERE id=?",(request_id,))
    return {'status':'paid','activated':True,'ad_id':ad.lastrowid,'expires':expires}

@router.get('/api/admin/revenue')
def revenue(request: Request):
    require_admin(request)
    with connect() as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='ad_payments'").fetchone():
            return {'items':[]}
        return {'items':[dict(r) for r in db.execute("SELECT currency,sum(amount_minor) AS amount_minor,count(*) AS payments FROM ad_payments GROUP BY currency")]}


@router.get('/api/admin/member-growth')
def member_growth(request: Request):
    require_admin(request)
    from membership import init
    with connect() as db:
        init(db)
        return {'total':db.execute("SELECT count(*) FROM members").fetchone()[0],
                'vip':db.execute("SELECT count(*) FROM members WHERE vip_until>?",(datetime.now(timezone.utc).isoformat(),)).fetchone()[0],
                'referred':db.execute("SELECT count(*) FROM members WHERE inviter IS NOT NULL").fetchone()[0],
                'daily':[dict(r) for r in db.execute("SELECT substr(joined,1,10) AS day,count(*) AS joined FROM members GROUP BY day ORDER BY day DESC LIMIT 30")]}

class VipGrant(BaseModel):
    code: str = Field(min_length=8,max_length=40)
    days: int = Field(ge=1,le=365)

@router.post('/api/admin/vip')
def grant_vip(item: VipGrant, request: Request):
    require_admin(request)
    from membership import init
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        init(db)
        row=db.execute("SELECT vip_until FROM members WHERE code=?",(item.code,)).fetchone()
        if not row: raise HTTPException(404,'Member not found')
        now=datetime.now(timezone.utc)
        base=max(now,datetime.fromisoformat(row[0])) if row[0] else now
        until=(base+timedelta(days=item.days)).isoformat()
        db.execute("UPDATE members SET vip_until=? WHERE code=?",(until,item.code))
    return {'vip_until':until}
