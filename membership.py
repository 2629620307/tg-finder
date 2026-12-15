"""Private bot membership and one-time referral attribution."""
import secrets, hashlib, hmac, os
from datetime import datetime, timezone, timedelta
def identity(user_id, secret):
    return hmac.new(secret.encode(),str(user_id).encode(),hashlib.sha256).hexdigest()
def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS members(uid TEXT PRIMARY KEY, code TEXT UNIQUE NOT NULL, joined TEXT NOT NULL, inviter TEXT, points INTEGER DEFAULT 0, vip_until TEXT)""")
def register(db, uid, referral=''):
    init(db)
    existing=db.execute("SELECT code,points,vip_until FROM members WHERE uid=?",(uid,)).fetchone()
    if existing: return tuple(existing)
    inviter=db.execute("SELECT uid FROM members WHERE code=? AND uid!=?",(referral,uid)).fetchone() if referral else None
    code=secrets.token_urlsafe(12)
    db.execute("INSERT INTO members(uid,code,joined,inviter) VALUES(?,?,?,?)",(uid,code,datetime.now(timezone.utc).isoformat(),inviter[0] if inviter else None))
    if inviter: db.execute("UPDATE members SET points=points+1 WHERE uid=?",(inviter[0],))
    return code,0,None
def parse_expiry(until):
    try:
        value=datetime.fromisoformat(until)
        return value.astimezone(timezone.utc) if value.tzinfo is not None else None
    except (ValueError, TypeError, OverflowError):
        return None

def is_vip(until):
    expiry=parse_expiry(until)
    return expiry is not None and expiry>datetime.now(timezone.utc)


def redeem(db, uid):
    """Caller holds a write transaction. Ten points buy seven days."""
    init(db)
    row=db.execute("SELECT points,vip_until FROM members WHERE uid=?",(uid,)).fetchone()
    if not row or row[0]<10: return None
    now=datetime.now(timezone.utc)
    base=max(now,parse_expiry(row[1]) or now)
    until=(base+timedelta(days=7)).isoformat()
    db.execute("UPDATE members SET points=points-10,vip_until=? WHERE uid=?",(until,uid))
    return until
