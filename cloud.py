"""Production state. Keep the raw candidate database private and separate from the published projection."""
import gzip,os,time,json,sqlite3
os.environ['DATABASE']=':memory:'
os.environ['CALL_LIMIT']='80'
os.environ['BATCH_SIZE']='14'
if os.getenv('GROQ_API_KEY'):
    os.environ.update(OPENAI_API_KEY=os.environ['GROQ_API_KEY'],ANALYST_URL='https://api.groq.com/openai/v1/chat/completions',MODEL='openai/gpt-oss-120b')
else:
    os.environ.update(ANALYST_URL='https://ai-gateway.vercel.sh/v1/chat/completions',MODEL='nvidia/nemotron-3.5-lightning-free')
from vercel.blob.sync import get_blob,put_blob
from vercel.blob import BlobNotFoundError
from history import backfill
import analyst as a
import collect

def load(name):
    c=collect.db()
    try:
        raw=get_blob(name+'.gz',access='private').body
        c.deserialize(gzip.decompress(raw))
    except BlobNotFoundError:pass
    with c:backfill(c)
    return c

def save(c,name):
    c.commit()
    put_blob(name+'.gz',gzip.compress(c.serialize(),compresslevel=3),access='private',allow_overwrite=True,cache_control_max_age=60,content_type='application/octet-stream')

def run():
    start=time.time()
    c=load('monitor')
    collect.scan(c)
    with c:
        c.execute("delete from items where state!='included' and seen<?",(start-86400*10,))
        c.execute("delete from calls where at<?",(start-86400*7,))
        c.execute("update items set state='excluded',reason='Low relevance for frontier review' where state='pending' and priority<3 and kind='preprint'")
    import ranking
    try:
        print('MiniLM candidates ranked',ranking.rank(c),flush=True)
    except Exception as e:
        print('Ranking failure',type(e).__name__,flush=True)
    if not os.getenv('GROQ_API_KEY'):
        from vercel.oidc import get_vercel_oidc_token_sync
        a.KEY=get_vercel_oidc_token_sync()
    error=''
    base=c.execute("select count(*) from items where state='included'").fetchone()[0]
    before=c.execute('select count(*) from calls').fetchone()[0]
    try:
        a.screen(c)
        if time.time()-start<90:a.review(c)
        print('Completed analysis calls',c.execute('select count(*) from calls').fetchone()[0]-before,flush=True)
    except Exception as e:
        error=type(e).__name__+' '+str(getattr(e,'code',''))
    with c:
        c.execute("create table if not exists runs(at,model,error)")
        c.execute("insert into runs values(?,?,?)",(start,a.MODEL,error))
    if not error and time.time()-start<155:a.schedule(c)
    print('Review counts',dict(c.execute("select state,count(*) from items group by state")),flush=True)
    print('Net publications',c.execute("select count(*) from items where state='included'").fetchone()[0]-base,flush=True)
    print('Cloud scan',status(c),flush=True)
    for _ in range(6):
        if not c.execute('select 1 from outbox').fetchone():break
        a.deliver(c)
        time.sleep(1)
    save(c,'monitor')
    pub=collect.db()
    with pub:
        for row in c.execute("select * from items where state='included'"):
            pub.execute('insert into items values('+','.join('?' for _ in row)+')',tuple(row))
    pub.execute('create table coverage(checked,error)')
    pub.execute('insert into coverage values(?,?)',(start,bool(error)))
    save(pub,'published')
    return status(c)

def status(c):
    try:run=c.execute('select * from runs order by at desc limit 1').fetchone()
    except sqlite3.OperationalError:run=None
    ok=c.execute("select count(*) from health where error=''").fetchone()[0]
    pending=c.execute("select count(*) from items where state in ('pending','review')").fetchone()[0]
    held=c.execute("select count(*) from items where state='held'").fetchone()[0]
    published=c.execute("select count(*) from items where state='included'").fetchone()[0]
    last=time.strftime('%Y-%m-%d %H:%M UTC',time.gmtime(run['at'])) if run else 'no completed scan'
    analyst=(run['error'] or 'no error on last scan') if run else 'waiting'
    ranked=c.execute("select count(*) from items where reason like 'Semantic review%'").fetchone()[0]
    if run and run['error']=='HTTPError 429':analyst='Free quota reached. Retrying next scan.'
    if run and run['error']=='HTTPError 403':analyst='Provider denied access. Publication paused.'
    return f'MiniLM · {ranked} ranked in queue\nLast scan · {last}\nFeeds responding · {ok}/{len(collect.sources())}\nPublished · {published}\nAwaiting review · {pending}\nHeld · {held}\nCloud model · {a.MODEL}\nReview · {analyst}'
