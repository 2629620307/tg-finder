import os,re,unicodedata
from datetime import datetime,timezone

RISK=re.compile(r'诈骗|洗钱|盗号|裸聊|未成年色情|赌博|博彩|色情|casino|porn|stolen|scam|malware|phishing|betting|drugs',re.I)
def suggest(title,description,username):
    s=unicodedata.normalize('NFKC',title+' '+description)
    scripts=[('中文',r'[\u3400-\u9fff]'),('日文',r'[\u3040-\u30ff]'),('韩文',r'[\uac00-\ud7af]'),('俄文',r'[\u0400-\u04ff]'),('阿拉伯文',r'[\u0600-\u06ff]'),('泰文',r'[\u0e00-\u0e7f]')]
    language='不限'
    for label,pattern in scripts:
        if re.search(pattern,s): language=label
    if language=='不限' and re.search(r'[ăâđêôơư]',s,re.I): language='越南文'
    # Latin script alone cannot establish English or Malay.
    if language=='不限' and re.search(r'\b(the|and|with|official|news)\b',s,re.I): language='英文'
    topic='资讯' if re.search(r'新闻|资讯|news|noticias',s,re.I) else '频道'
    risk=bool(RISK.search(s+' '+username))
    return {'language':language,'category':topic,'risk':risk,'reason':'风险词命中，人工复核' if risk else '未发现已知风险词，仍需核验'}

def trusted(username,title,description):
    # Only operator-verified institutional handles, never inferred from a title.
    allow={x.strip().lower() for x in os.getenv('TRUSTED_INSTITUTION_HANDLES','').split(',') if x.strip()}
    return username.lower() in allow and not suggest(title,description,username)['risk']

def auto_review(db,username,title,description):
    if not trusted(username,title,description): return False
    # Called only after a fresh public channel preview, never on arbitrary submissions.
    now=datetime.now(timezone.utc).isoformat()
    return bool(db.execute("UPDATE resources SET status='approved',updated_at=? WHERE username=? AND status='pending' AND tags='自动采集'",(now,username)).rowcount)
