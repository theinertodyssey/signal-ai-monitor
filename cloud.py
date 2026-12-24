"""Production state. Keep the raw candidate database private and separate from the published projection."""
import gzip,os,time,json,sqlite3
os.environ['DATABASE']=':memory:'
os.environ['CALL_LIMIT']='80'
os.environ['BATCH_SIZE']='14'
if os.getenv('GROQ_API_KEY'):
    os.environ.update(OPENAI_API_KEY=os.environ['GROQ_API_KEY'],ANALYST_URL='https://api.groq.com/openai/v1/chat/completions',MODEL='openai/gpt-oss-120b')
else:
    os.environ.update(ANALYST_URL='https://api.groq.com/openai/v1/chat/completions',OPENAI_API_KEY='')
from vercel.blob.sync import get_blob,put_blob
from vercel.blob import BlobNotFoundError
from history import backfill
import analyst as a
import collect,editorial,investigation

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
        c.execute("delete from items where state in ('excluded','duplicate','archive') and published>0 and seen<?",(start-86400*10,))
        c.execute("delete from calls where at<?",(start-86400*7,))
        c.execute("update items set state='pending',attempts=0 where reason='Low relevance for frontier review' and priority>=2")
    import intake
    with c:intake.maintain(c)
    editorial.consolidate(c)
    errors=[]
    import ranking,feedback,discovery
    try:
        with c:
            print("Follow-up searches",discovery.discover(c),flush=True)
            discovery.primary(c)
    except Exception as e:errors.append('Discovery '+type(e).__name__)
    feedback.schema(c)
    try:
        with c:
            feedback.ingest(c)
            feedback.follow(c)
    except Exception as e:
        errors.append('Feedback sync '+type(e).__name__)

    try:
        print('Signal-1 candidates compared',ranking.rank(c),flush=True)
    except Exception as e:
        errors.append('Ranking unavailable')
        print('Ranking failure',type(e).__name__,flush=True)
    base=c.execute("select count(*) from items where state='included'").fetchone()[0]
    before=c.execute('select count(*) from calls').fetchone()[0]
    for stage,action in [('screen',lambda:editorial.screen(c,a.ask)),('route',lambda:editorial.route(c,a.related)),('review',lambda:investigation.batch(c,dated=True))]:
        if not os.getenv('GROQ_API_KEY'):
            errors.append('Free model unavailable')
            break
        if time.time()-start>155:
            errors.append('Run time limit')
            break
        try:
            action()
        except Exception as e:
            errors.append(stage+' '+type(e).__name__+' '+str(getattr(e,'code','')))
            if getattr(e,'code',0) in (401,403):break
    # Spend spare capacity on a second batch only with enough headroom for normal hourly work.
    used=c.execute('select count(*) from calls where at>?',(time.time()-86400,)).fetchone()[0]
    c.execute('create table if not exists extra_batches(at integer)')
    c.execute('delete from extra_batches where at<unixepoch()-86400')
    spare=c.execute('select count(*) from extra_batches').fetchone()[0]<3
    if spare and used<76 and time.time()-start<65 and (not errors or errors==['review ValueError ']) and c.execute("select 1 from items where state='review' and kind not in ('press','discussion') limit 1").fetchone():
        try:
            c.execute('insert into extra_batches values(unixepoch())')
            investigation.batch(c,dated=True)
            if errors and not c.execute("select 1 from items where state='review' and reason='Retry incomplete review'").fetchone():errors.clear()
        except Exception as e:errors.append('Extra batch '+type(e).__name__)
    error=', '.join(errors)
    print('Completed analysis calls',c.execute("select count(*) from calls").fetchone()[0]-before,flush=True)
    with c:
        c.execute("create table if not exists runs(at,model,error)")
        c.execute("insert into runs values(?,?,?)",(start,a.MODEL,error))
    a.schedule(c,allow_synthesis=not error and time.time()-start<145)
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
    pub.execute('create table coverage(checked,error,waiting,held,failed)')
    pub.execute("insert into coverage select ?,?,?,?,?",(start,bool(error),c.execute("select count(*) from items where state in ('review','pending')").fetchone()[0],c.execute("select count(*) from items where state='held'").fetchone()[0],c.execute("select count(*) from health where error!=''").fetchone()[0]))
    pub.execute("create table watch(title,source,url,observed)")
    for r in c.execute("select * from items where state='held' and reason in ('Independent corroboration missing','Article-level peer review evidence missing','Incremental results require corroboration') and seen>? order by seen desc",(start-604800,)):
        item=json.loads(r['analysis'] or '{}')
        if item.get('impact')==5 and r['kind'] in ('lab','evaluator','journal','preprint') and any(x['id']==r['id'] and x['label']!='unverified' for x in item.get('refs',[])) and r['url'].startswith('https://'):
            pub.execute("insert into watch values(?,?,?,?)",(r['title'],r['source'],r['url'],r['published'] or r['seen']))
    pub.execute('create table pipeline(screening,investigating,oldest,feeds,automatic)')
    pub.execute('insert into pipeline values(?,?,?,?,?)',(*c.execute("select count(*) filter(where state='pending'),count(*) filter(where state='review'),min(seen) from items where state in ('pending','review')").fetchone(),c.execute("select count(*) from health where error=''").fetchone()[0],c.execute("select count(*) from items where state='included' and json_extract(analysis,'$.why')!=?",('Selected for the historical timeline after source review.',)).fetchone()[0]))
    if c.execute("select 1 from sqlite_master where name='comparisons'").fetchone():
        pub.execute('create table comparison(total,disagree)')
        pub.execute('insert into comparison values(?,?)',tuple(c.execute('select count(*),coalesce(sum((v2>=0.5)!=(signal1>=0.5)),0) from comparisons').fetchone()))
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
    if run and 'HTTPError 429' in run['error']:analyst='Free quota reached. Retrying next scan.'
    if run and 'HTTPError 403' in run['error']:analyst='Provider denied access. Publication paused.'
    auto=c.execute("select count(*) from items where state='included' and json_extract(analysis,'$.why')!=?",('Selected for the historical timeline after source review.',)).fetchone()[0]
    failed=', '.join(r[0] for r in c.execute("select name from health where error!=''"))
    return f'Signal · automatic review\nAutomatic publications · {auto}\nHistorical entries · {published-auto}\nFeeds unavailable · {failed or "none"}\nMiniLM · {ranked} ranked in queue\nLast scan · {last}\nFeeds responding · {ok}/{len(collect.sources())}\nPublished · {published}\nAwaiting review · {pending}\nHeld · {held}\nCloud model · {a.MODEL}\nReview · {analyst}'
