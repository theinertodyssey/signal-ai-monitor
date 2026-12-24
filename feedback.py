"""Owner feedback is append-only. The scheduled worker is the only monitor writer."""
import re,time,json
actions={'important':'Important','skip':'Insignificant','more':'More like this','routine':'Too routine','misleading':'Misleading','investigate':'Investigate further','track':'Track developments','untrack':'Stop tracking'}
def schema(c):
    c.execute('create table if not exists reactions(message integer primary key, action, url, title, at)')
    c.execute('create table if not exists claim_log(url,at,state,summary,refs,primary key(url,at))')
def answer(c,text,message):
    words=text.strip().lower().split()
    if not words:return
    cmd=words[0].split('@')[0].lstrip('/')
    if cmd=='start' and len(words)==2 and words[1].startswith('feedback_'):
        words=['feedback',words[1][9:]]
        cmd='feedback'
    if cmd not in actions and cmd!='feedback':return
    if len(words)!=2 or not re.fullmatch(r'\d{1,12}',words[1]):return 'Use /feedback followed by the event number from /latest.'
    i=int(words[1])
    row=c.execute("select * from items where id=? and state in ('included','held','review','pending')",(i,)).fetchone()
    if not row:return 'Event unavailable.'
    if cmd=='feedback':
        return row['title'][:160]+'\n\n'+'\n'.join(f'/{k}_{i} · {label}' for k,label in actions.items())
    from vercel.blob.sync import put_blob
    data=[int(message),cmd,row['url'],row['title'],int(time.time())]
    put_blob('votes/'+str(int(message))+'.json',json.dumps(data).encode(),access='private',allow_overwrite=True)
    return actions[cmd]+' saved privately. The worker imports feedback every six hours. Investigation requires new evidence.'
def ingest(c):
    from vercel.blob.sync import query_blobs,get_blob
    schema(c)
    c.execute('create table if not exists inbox_sync(at)')
    if c.execute('select 1 from inbox_sync where at>unixepoch()-21600').fetchone():return
    count=0
    for blob in query_blobs(prefix='votes/'):
        m=re.fullmatch(r'votes/(\d+).json',blob.pathname)
        if not m or c.execute('select 1 from reactions where message=?',(int(m[1]),)).fetchone():continue
        data=json.loads(get_blob(blob.pathname,access='private').body)
        if data[1] not in actions:continue
        c.execute('insert or ignore into reactions values(?,?,?,?,?)',data)
        if data[1]=='investigate':
            c.execute("update items set priority=18,state='review',attempts=0 where url=? and state in ('pending','held')",(data[2],))
        count+=1
        if count>=20:return
    c.execute('delete from inbox_sync')
    c.execute('insert into inbox_sync values(unixepoch())')
def preference(c,embed):
    """Private centroid fit. Only boost similar items, never veto a development."""
    import numpy as np
    labels={}
    for title,action in c.execute('select title,action from reactions order by at,message'):
        if action in ('important','more','skip','routine'):labels[title]=1 if action in ('important','more') else -1
    if len(labels)<4:return None
    titles=list(labels)[-128:]
    vec=np.array([labels[t] for t in titles])@embed(titles)
    return vec/max(1e-9,np.linalg.norm(vec))
def follow(c):
    from analyst import terms
    tracked={}
    for url,t,act in c.execute("select url,title,action from reactions where action in ('track','untrack','investigate') order by at,message"):
        tracked[url]=terms(t) if act!='untrack' else set()
    for url,words in tracked.items():
        if not words:continue
        for i,t in c.execute("select id,title from items where url!=? and state='pending' and seen>unixepoch()-604800",(url,)).fetchall():
            common=terms(t)&words
            if len(common)>=2 and len(common)>=.4*len(words):
                c.execute("update items set priority=max(priority,13),reason='Possible follow-up to tracked event' where id=?",(i,))
