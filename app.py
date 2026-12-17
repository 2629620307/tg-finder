import os, sqlite3, csv, io, re, hmac, time, json
from datetime import datetime, timezone
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, StreamingResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, HttpUrl
from review import suggest,init_audit

BASE = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv('DATABASE_PATH', str(BASE / 'data' / 'tg_finder.db')))
ADMIN_KEY = os.getenv('ADMIN_KEY', 'change-this-admin-key')
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title='TG Finder', version='1.0.0', description='Telegram public resource directory MVP')

@app.middleware('http')
async def security_headers(request: Request, call_next):
    response=await call_next(request)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Referrer-Policy']='no-referrer'
    response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=()'
    if request.url.path.startswith('/api/admin'):
        response.headers['Cache-Control']='no-store'
    return response

CATEGORIES = ['频道', '群组', '机器人', '工具', '资讯', '其他']


def connect():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS resources (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            username TEXT NOT NULL,
            url TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT '',
            tags TEXT DEFAULT '',
            language TEXT DEFAULT '不限',
            status TEXT NOT NULL DEFAULT 'pending',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )''')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_resources_status ON resources(status)')
        conn.execute('CREATE INDEX IF NOT EXISTS idx_resources_category ON resources(category)')

def init_search_index():
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_resource_browse ON resources(status,category,created_at DESC,id DESC)")
        try:
            conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS resource_fts USING fts5(title,description,tags,username,content='resources',content_rowid='id',tokenize='trigram')")
        except sqlite3.OperationalError:
            return
        if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='resource_fts_insert'").fetchone():
            conn.execute("INSERT INTO resource_fts(resource_fts) VALUES('rebuild')")
            conn.execute("""CREATE TRIGGER resource_fts_insert AFTER INSERT ON resources BEGIN
                INSERT INTO resource_fts(rowid,title,description,tags,username) VALUES(new.id,new.title,new.description,new.tags,new.username); END""")
            conn.execute("""CREATE TRIGGER resource_fts_delete AFTER DELETE ON resources BEGIN
                INSERT INTO resource_fts(resource_fts,rowid,title,description,tags,username) VALUES('delete',old.id,old.title,old.description,old.tags,old.username); END""")
            conn.execute("""CREATE TRIGGER resource_fts_update AFTER UPDATE OF title,description,tags,username ON resources BEGIN
                INSERT INTO resource_fts(resource_fts,rowid,title,description,tags,username) VALUES('delete',old.id,old.title,old.description,old.tags,old.username);
                INSERT INTO resource_fts(rowid,title,description,tags,username) VALUES(new.id,new.title,new.description,new.tags,new.username); END""")

init_db()
init_search_index()
with connect() as db:
    init_audit(db)

class ResourceIn(BaseModel):
    title: str = Field(min_length=2, max_length=100)
    category: str
    username: str = Field(min_length=3, max_length=64)
    url: str
    description: str = Field(default='', max_length=500)
    tags: str = Field(default='', max_length=250)
    language: str = Field(default='不限', max_length=30)


def clean_public_tg_url(url: str) -> str:
    url = url.strip()
    if not re.fullmatch(r'https?://t\.me/[A-Za-z0-9_]{4,64}/?', url):
        raise ValueError('只接受公开的 t.me 用户名链接，例如 https://t.me/example；不接受私密邀请链接。')
    return 'https://t.me/' + url.rstrip('/').split('/')[-1].lower()


def require_admin(request: Request):
    supplied = request.headers.get('x-admin-key', '')
    if not ADMIN_KEY or ADMIN_KEY == 'change-this-admin-key' or not hmac.compare_digest(supplied.encode(), ADMIN_KEY.encode()):
        raise HTTPException(status_code=401, detail='管理员密钥错误，或尚未在环境变量中设置 ADMIN_KEY。')


@app.get('/', response_class=HTMLResponse)
def home():
    return (BASE / 'templates' / 'index.html').read_text(encoding='utf-8')

@app.get('/api/meta')
def meta():
    with connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM resources WHERE status='approved'").fetchone()[0]
        categories = [dict(name=c, count=conn.execute("SELECT COUNT(*) FROM resources WHERE status='approved' AND category=?", (c,)).fetchone()[0]) for c in CATEGORIES]
    return {'name':'TG Finder', 'version':'1.0.0', 'total':total, 'categories':categories}

@app.get('/api/collection-status')
def collection_status():
    with connect() as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        out={'approved':db.execute("SELECT count(*) FROM resources WHERE status='approved'").fetchone()[0],
             'pending':db.execute("SELECT count(*) FROM resources WHERE status='pending'").fetchone()[0]}
        if 'discovery_queue' in tables:
            out['queue_total']=db.execute("SELECT count(*) FROM discovery_queue").fetchone()[0]
            out['queue_due']=db.execute("SELECT count(*) FROM discovery_queue WHERE due<=?",(time.time(),)).fetchone()[0]
        if 'discovery_priority' in tables and 'discovery_queue' in tables:
            out['zh_priority_total']=db.execute('SELECT count(*) FROM discovery_queue JOIN discovery_priority USING(username)').fetchone()[0]
            out['zh_priority_due']=db.execute('SELECT count(*) FROM discovery_queue JOIN discovery_priority USING(username) WHERE due<=?',(time.time(),)).fetchone()[0]
        for table,key in [('directory_summary','directory'),('wikidata_summary','wikidata'),('collector_summary','collector'),('institution_summary','institution'),('collector_heartbeat','heartbeat')]:
            if table in tables:
                row=db.execute(f'SELECT * FROM {table} WHERE id=1').fetchone()
                if row:
                    out[key]=dict(row)
        if 'daily_publication' in tables:
            out['daily_publication']=[dict(r) for r in db.execute("SELECT day,published FROM daily_publication ORDER BY day DESC LIMIT 30")]
        if 'daily_chinese_publication' in tables:
            out['daily_chinese_publication']=[dict(r) for r in db.execute("SELECT day,published FROM daily_chinese_publication ORDER BY day DESC LIMIT 30")]
        out['languages']=[dict(r) for r in db.execute("SELECT language,status,count(*) AS count FROM resources GROUP BY language,status")]
        codes={'中文':'zh','英文':'en','日文':'ja','韩文':'ko','俄文':'ru','阿拉伯文':'ar','泰文':'th','越南文':'vi','不限':'und'}
        for row in out['languages']:
            row['code']=codes.get(row['language'],'und')
        for status in ('approved','pending'):
            n=sum(row['count'] for row in out['languages'] if row['status']==status and row['code']=='zh')
            out[status+'_zh']=n
            out[status+'_zh_percent']=round(100*n/max(1,out[status]),2)
        return JSONResponse(out,media_type='application/json; charset=utf-8')

@app.get('/collection-dashboard',response_class=HTMLResponse)
def collection_dashboard():
    return (BASE / 'templates' / 'collection.html').read_text(encoding='utf-8')

@app.get('/api/admin/review-events')
def review_events(request: Request):
    require_admin(request)
    with connect() as db:
        return {'items':[dict(r) for r in db.execute("SELECT * FROM review_events ORDER BY id DESC LIMIT 100")]}

@app.post('/api/admin/review-events/{event_id}/undo')
def undo_review(event_id: int, request: Request):
    require_admin(request)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute("SELECT * FROM review_events WHERE id=? AND new_status='approved'",(event_id,)).fetchone()
        if not row or db.execute("SELECT max(id) FROM review_events WHERE resource_id=?",(row['resource_id'],)).fetchone()[0]!=event_id:
            raise HTTPException(409,'Only the latest approval can be undone')
        cur=db.execute("UPDATE resources SET status='pending' WHERE id=? AND status='approved'",(row['resource_id'],))
        if not cur.rowcount: raise HTTPException(409,'Resource changed')
        db.execute("INSERT OR IGNORE INTO review_hold VALUES(?)",(row['username'],))
    return {'ok':True}

@app.get('/api/admin/growth')
def growth(request: Request):
    require_admin(request)
    with connect() as db:
        return {'daily':[dict(r) for r in db.execute("""SELECT substr(happened,1,10) AS day,
          sum(new_status='approved') AS approvals,sum(old_status='approved' AND new_status<>'approved') AS removals
          FROM review_events GROUP BY day ORDER BY day DESC LIMIT 30""")]}

@app.get('/api/search')
def search(q: str = '', category: str = '', language: str = '', limit: int = 50, offset: int = 0):
    q = q[:200].strip().lstrip('@')
    limit = max(1, min(limit, 100)); offset = max(0, offset)
    clauses = ["status='approved'"]
    params = []
    if q.strip():
        term = '%' + q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_') + '%'
        clauses.append("(title LIKE ? ESCAPE '\\' OR description LIKE ? ESCAPE '\\' OR tags LIKE ? ESCAPE '\\' OR username LIKE ? ESCAPE '\\')")
        params += [term, term, term, term]
    if category and category in CATEGORIES:
        clauses.append('category=?'); params.append(category)
    if language and language != '不限':
        clauses.append('language=?'); params.append(language)
    where = ' AND '.join(clauses)
    order = "CASE WHEN language='中文' THEN 0 ELSE 1 END, created_at DESC, id DESC"
    rank_params = []
    if q.strip():
        order = 'CASE WHEN lower(username)=lower(?) THEN 0 WHEN lower(title)=lower(?) THEN 1 WHEN title LIKE ? ESCAPE \'\\\' THEN 2 ELSE 3 END, CASE WHEN language=\'中文\' THEN 0 ELSE 1 END, created_at DESC, id DESC'
        rank_params = [q.strip().lstrip('@'), q.strip(), term]
    with connect() as conn:
        # Trigram candidates preserve literal substring matching; short queries use escaped LIKE.
        if len(q)>=3 and conn.execute("SELECT 1 FROM sqlite_master WHERE name='resource_fts_insert'").fetchone():
            # FTS already implements literal substring matching; avoid redundant scans.
            where = ' AND '.join(clauses[0:1] + clauses[2:])
            params = params[4:]
            where += ' AND id IN (SELECT rowid FROM resource_fts WHERE resource_fts MATCH ?)'
            params.append('"'+q.replace('"','""')+'"')
        total = conn.execute(f'SELECT COUNT(*) FROM resources WHERE {where}', params).fetchone()[0]
        rows = conn.execute(f'''SELECT id,title,category,username,url,description,tags,language,created_at
            FROM resources WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?''', params + rank_params + [limit, offset]).fetchall()
    return {'total':total, 'items':[dict(r) for r in rows], 'limit':limit, 'offset':offset}

@app.get('/api/search/suggestions')
def search_suggestions(q: str = '', limit: int = 8):
    q=q.strip().lstrip('@')[:80]
    if not q: return {'items':[]}
    result=search(q=q,limit=max(1,min(limit,20)))
    items=result['items']
    if not items and 4<=len(q)<=32 and q.isascii() and q.replace('_','').isalnum():
        from difflib import SequenceMatcher
        with connect() as db:
            candidates=db.execute("SELECT title,username,category FROM resources WHERE status='approved' AND username LIKE ? LIMIT 300",(q[:2]+'%',)).fetchall()
        scored=[(SequenceMatcher(None,q.lower(),r['username'].lower()).ratio(),dict(r)) for r in candidates]
        items=[r for score,r in sorted(scored,key=lambda x:x[0],reverse=True) if score>=0.72][:max(1,min(limit,20))]
    return {'items':[{'title':r['title'],'username':r['username'],'category':r['category']} for r in items]}

@app.get('/api/resources/{resource_id}/related')
def related_resources(resource_id: int, limit: int = 8):
    with connect() as db:
        row=db.execute("SELECT category,language FROM resources WHERE id=? AND status='approved'",(resource_id,)).fetchone()
        if not row: raise HTTPException(404,'资源不存在')
        items=db.execute("""SELECT id,title,username,url,category,language FROM resources
            WHERE status='approved' AND id!=? AND category=?
            ORDER BY CASE WHEN language=? THEN 0 ELSE 1 END,id DESC LIMIT ?""",
            (resource_id,row['category'],row['language'],max(1,min(limit,20)))).fetchall()
    return {'items':[dict(r) for r in items]}

@app.post('/api/resources')
def submit_resource(item: ResourceIn):
    if item.category not in CATEGORIES:
        raise HTTPException(400, '资源分类无效。')
    try:
        url = clean_public_tg_url(item.url)
    except ValueError as e:
        raise HTTPException(400, str(e))
    username = item.username.strip().lstrip('@')
    if not re.fullmatch(r'[A-Za-z0-9_]{4,64}', username):
        raise HTTPException(400, 'Telegram 用户名格式不正确。')
    if username.lower() != url.split('/')[-1]:
        raise HTTPException(400, '用户名与链接不一致。')
    username = username.lower()
    now = datetime.now(timezone.utc).isoformat()
    try:
        with connect() as conn:
            conn.execute("CREATE TABLE IF NOT EXISTS deleted_handles(username TEXT PRIMARY KEY)")
            if conn.execute("SELECT 1 FROM deleted_handles WHERE username=?",(username,)).fetchone():
                raise HTTPException(409,'该资源已被管理员禁止收录。')
            cur = conn.execute('''INSERT INTO resources(title,category,username,url,description,tags,language,status,created_at,updated_at)
                VALUES(?,?,?,?,?,?,?,'pending',?,?)''', (item.title.strip(),item.category,username,url,item.description.strip(),item.tags.strip(),item.language.strip(),now,now))
            rid = cur.lastrowid
    except sqlite3.IntegrityError:
        raise HTTPException(409, '这个 Telegram 链接已经收录或正在审核。')
    return {'ok':True,'id':rid,'message':'提交成功，等待系统核验后展示。'}

@app.get('/api/admin/pending')
def pending(request: Request, limit: int=100, offset: int=0, chinese_only: bool=False):
    require_admin(request)
    with connect() as conn:
        rows = conn.execute("SELECT * FROM resources WHERE status='pending' " + ("AND language='中文' " if chinese_only else "") + "ORDER BY CASE WHEN language='中文' THEN 0 ELSE 1 END, created_at ASC,id ASC LIMIT ? OFFSET ?",(max(1,min(limit,200)),max(0,offset))).fetchall()
    return {'items':[dict(r)|{'review':suggest(r['title'],r['description'] or '',r['username'])} for r in rows]}

class DirectoryImport(BaseModel):
    links: str = Field(min_length=1,max_length=150000)

@app.post('/api/admin/import-directory')
def import_directory(item: DirectoryImport, request: Request):
    require_admin(request)
    from collector_v7 import init,enqueue
    names=sorted(set(re.findall(r'https://t\.me/(?:s/)?([A-Za-z0-9_]{5,32})(?![A-Za-z0-9_])',item.links)))[:1000]
    init()
    with connect() as db:
        before=db.execute("SELECT count(*) FROM discovery_queue").fetchone()[0]
        enqueue(db,names,priority=1)
        added=db.execute("SELECT count(*) FROM discovery_queue").fetchone()[0]-before
    return {'candidates':len(names),'queued':added,'approved':0}

class BatchReview(BaseModel):
    ids: list[int] = Field(min_length=1,max_length=100)

@app.post('/api/admin/batch-review')
def batch_review(item: BatchReview, request: Request):
    require_admin(request)
    approved=[]; skipped=[]
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for rid in set(item.ids):
            row=db.execute("SELECT * FROM resources WHERE id=? AND status='pending'",(rid,)).fetchone()
            if not row:
                skipped.append(rid); continue
            advice=suggest(row['title'],row['description'] or '',row['username'])
            if advice['risk']:
                skipped.append(rid); continue
            db.execute("UPDATE resources SET status='approved',language=CASE WHEN language='不限' THEN ? ELSE language END,updated_at=? WHERE id=?",(advice['language'],datetime.now(timezone.utc).isoformat(),rid))
            approved.append(rid)
    return {'approved':approved,'skipped':skipped}

@app.post('/api/admin/{resource_id}/approve')
def approve(resource_id: int, request: Request):
    require_admin(request)
    with connect() as conn:
        cur = conn.execute("UPDATE resources SET status='approved',updated_at=? WHERE id=? AND status='pending'", (datetime.now(timezone.utc).isoformat(),resource_id))
        if not cur.rowcount: raise HTTPException(404,'未找到待审核资源。')
    return {'ok':True}

@app.delete('/api/admin/{resource_id}')
def delete_resource(resource_id: int, request: Request):
    require_admin(request)
    with connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS deleted_handles(username TEXT PRIMARY KEY)")
        conn.execute("INSERT OR IGNORE INTO deleted_handles SELECT lower(username) FROM resources WHERE id=?",(resource_id,))
        cur = conn.execute('DELETE FROM resources WHERE id=?',(resource_id,))
        if not cur.rowcount: raise HTTPException(404,'未找到资源。')
    return {'ok':True}

@app.get('/api/admin/export.csv')
def export_csv(request: Request):
    require_admin(request)
    with connect() as conn:
        rows = conn.execute('SELECT id,title,category,username,url,description,tags,language,status,created_at FROM resources ORDER BY id').fetchall()
    output = io.StringIO(); writer = csv.writer(output)
    writer.writerow(['id','title','category','username','url','description','tags','language','status','created_at'])
    writer.writerows([tuple(('\'' + v if isinstance(v,str) and v.lstrip().startswith(('=', '+', '-', '@')) else v) for v in r) for r in rows])
    data = '\ufeff' + output.getvalue()
    return StreamingResponse(iter([data]), media_type='text/csv; charset=utf-8', headers={'Content-Disposition':'attachment; filename=tg_finder_resources.csv'})

@app.get('/api/admin/operational-health')
def operational_health(request: Request):
    require_admin(request)
    with connect() as db:
        integrity=db.execute("PRAGMA quick_check(1)").fetchone()[0]
        heartbeat=None
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='collector_heartbeat'").fetchone():
            row=db.execute("SELECT state,checked,budget,updated FROM collector_heartbeat WHERE id=1").fetchone()
            if row:
                heartbeat=dict(row)
                heartbeat['age_seconds']=max(0,int(time.time()-row['updated']))
        stale=bool(heartbeat and heartbeat['state']=='running' and heartbeat['age_seconds']>1800)
        return {'database_ok':integrity=='ok','collector':heartbeat,'collector_stale':stale,'ok':integrity=='ok' and not stale}

@app.get('/health')
def health():
    mount=os.getenv('RAILWAY_VOLUME_MOUNT_PATH')
    persistent=bool(mount and DB_PATH.resolve().is_relative_to(Path(mount).resolve()) and os.path.ismount(mount))
    revision=os.getenv('RAILWAY_GIT_COMMIT_SHA','')
    return {'ok':True,'service':'TG Finder','version':'1.0.0','volume_detected':persistent,
            'revision':revision.lower() if re.fullmatch(r'[0-9a-fA-F]{40}',revision) else None}

# Commercial API routes
from commercial import router as commercial_router
app.include_router(commercial_router)
