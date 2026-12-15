"""Run locally or in CI, never against production. python benchmark.py --rows 1000000"""
import argparse, tempfile, time, os, statistics
from pathlib import Path

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rows',type=int,default=1000000,choices=range(1,1000001),metavar='1..1000000')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['DATABASE_PATH']=str(Path(tmp)/'synthetic.db')
        import app
        start=time.perf_counter()
        with app.connect() as db:
            for begin in range(0,args.rows,10000):
                db.executemany("INSERT INTO resources(title,category,username,url,description,status,created_at,updated_at) VALUES(?,?,?,?,?,'approved','2026','2026')",((f'Synthetic resource {i}', '频道',f'test_{i}',f'https://t.me/test_{i}', '科技新闻' if i%1000==0 else 'Synthetic benchmark') for i in range(begin,min(begin+10000,args.rows))))
        print('rows',args.rows,'insert_seconds',round(time.perf_counter()-start,3),'bytes',app.DB_PATH.stat().st_size)
        for q in ['科技新闻','test_12345','Synthetic','absent']:
            times=[]
            for _ in range(5):
                start=time.perf_counter()
                result=app.search(q=q,limit=5)
                times.append(time.perf_counter()-start)
            print(q,'matches',result['total'],'median_ms',round(statistics.median(times)*1000,2))
if __name__=='__main__':
    main()
