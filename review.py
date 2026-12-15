import os,re,unicodedata
from datetime import datetime,timezone
from institution_verify import verified

RISK=re.compile(r'诈骗|洗钱|盗号|裸聊|未成年色情|赌博|博彩|色情|casino|porn|stolen|scam|malware|phishing|betting|drugs|мошенничество|казино|наркотики|احتيال|قمار|مخدرات|lừa đảo|cá cược|ma túy|penipuan|judi|詐欺|違法薬物',re.I)
def suggest(title,description,username):
    s=unicodedata.normalize('NFKC',title+' '+description)
    scripts=[('中文',r'[\u3400-\u9fff]'),('日文',r'[\u3040-\u30ff]'),('韩文',r'[\uac00-\ud7af]'),('俄文',r'[\u0400-\u04ff]'),('阿拉伯文',r'[\u0600-\u06ff]'),('泰文',r'[\u0e00-\u0e7f]')]
    language='不限'
    clean=re.sub(r'https?://\S+|@\w+','',s)
    letters=sum(ch.isalpha() for ch in clean)
    counts=[(label,len(re.findall(pattern,clean))) for label,pattern in scripts]
    label,n=max(counts,key=lambda item:item[1])
    if re.search(r'[\u3040-\u30ff]',clean): language='日文'
    elif n>=3 and n/max(1,letters)>=0.35: language=label
    if language=='不限' and re.search(r'[ăâđêôơư]',s,re.I): language='越南文'
    # Latin script alone cannot establish English or Malay.
    if language=='不限' and re.search(r'\b(the|and|with|official|news)\b',s,re.I): language='英文'
    topic='资讯' if re.search(r'新闻|资讯|news|noticias',s,re.I) else '频道'
    risk=bool(RISK.search(s+' '+username))
    return {'language':language,'category':topic,'risk':risk,'reason':'风险词命中，人工复核' if risk else '未发现已知风险词，仍需核验'}

def trusted(username,title,description):
    # Only operator-verified institutional handles, never inferred from a title.
    allow={x.strip().lower() for x in os.getenv('TRUSTED_INSTITUTION_HANDLES','').split(',') if x.strip()}
    return not suggest(title,description,username)['risk'] and (username.lower() in allow or verified(username))

def auto_review(db,username,title,description):
    if not trusted(username,title,description): return False
    # Called only after a fresh public channel preview, never on arbitrary submissions.
    now=datetime.now(timezone.utc).isoformat()
    init_audit(db)
    return bool(db.execute("UPDATE resources SET status='approved',updated_at=? WHERE username=? AND status='pending' AND tags='自动采集' AND NOT EXISTS (SELECT 1 FROM review_hold WHERE username=?)",(now,username,username)).rowcount)

def init_audit(db):
    db.execute("CREATE TABLE IF NOT EXISTS review_hold(username TEXT PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS review_events(id INTEGER PRIMARY KEY, resource_id INTEGER, username TEXT, old_status TEXT, new_status TEXT, happened TEXT DEFAULT CURRENT_TIMESTAMP)")
    db.execute("""CREATE TRIGGER IF NOT EXISTS review_status_event AFTER UPDATE OF status ON resources
      WHEN old.status<>new.status BEGIN
      INSERT INTO review_events(resource_id,username,old_status,new_status) VALUES(new.id,new.username,old.status,new.status);
      END""")

def reconsider(db,username,title,description):
    if not suggest(title,description,username)['risk']: return False
    init_audit(db)
    db.execute("INSERT OR IGNORE INTO review_hold VALUES(?)",(username,))
    return bool(db.execute("UPDATE resources SET status='pending' WHERE username=? AND status='approved'",(username,)).rowcount)


def publish_public(db,username,title,description):
    """Only called after fresh public preview and canonical metadata refresh."""
    if not title.strip() or suggest(title,description,username)['risk']: return False
    init_audit(db)
    return bool(db.execute("UPDATE resources SET status='approved',updated_at=? WHERE lower(username)=? AND url=? AND status='pending' AND NOT EXISTS (SELECT 1 FROM review_hold WHERE username=?)",(datetime.now(timezone.utc).isoformat(),username,'https://t.me/'+username,username)).rowcount)
