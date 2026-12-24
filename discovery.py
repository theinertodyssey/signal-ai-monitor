"""Bounded follow-up searches using public headline terms, never feedback or account data."""
import time,json,re,concurrent.futures
from urllib.parse import urlencode
from collect import fetch,parse,triage,canonical

def query(title):
    skip=set('which where when these those would could should their about after under before first using from with have into will more shows reports today model models research news study artificial intelligence'.split())
    words=[s for s in re.findall(r'[A-Za-z0-9][A-Za-z0-9.-]{2,25}',title) if s.lower() not in skip]
    return ' '.join(dict.fromkeys(words[:6]))
def find(q):
    url='https://news.google.com/rss/search?'+urlencode(dict(q=q+' when:7d',hl='en-US',gl='US',ceid='US:en'))
    try:return list(parse(url,fetch(url,timeout=6)))[:5]
    except Exception:return None
def discover(c):
    c.execute('create table if not exists searches(q primary key,at,count)')
    c.execute('delete from searches where at<unixepoch()-604800')
    qs=[]
    for row in c.execute("""select title from items where state in ('held','review','pending') and priority>=12
        and source not in ('Targeted search','Reddit','X') and seen>unixepoch()-604800 order by priority desc,seen desc limit 80"""):
        q=query(row[0])
        if len(q)>8 and q not in qs and not c.execute('select 1 from searches where q=?',(q,)).fetchone():qs.append(q)
        if len(qs)>=2:break
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        for q,rows in zip(qs,pool.map(find,qs)):
            c.execute('insert into searches values(?,unixepoch(),?)',(q,-1 if rows is None else len(rows)))
            for link,title,body,pub in rows or []:
                if not canonical(link) or not title or not time.time()-604800<pub<=time.time()+3600:continue
                topic,p,reason=triage(title,body,'discussion')
                if p:c.execute("""insert or ignore into items(url,title,body,source,kind,published,seen,topic,priority,state,reason)
                 values(?,?,?,'Targeted search','discussion',?,unixepoch(),?,?,'pending',?)""",(link,title[:350],body[:1000],pub,topic,p,reason))
    return len(qs)

def primary(c):
    """Look up one unresolved headline against arXiv. Require overlap beyond general AI terms."""
    from analyst import terms
    from urllib.parse import urlsplit
    for r in c.execute("""select id,title from items where state='held' and reason='No matching primary source yet'
            and seen>unixepoch()-604800 order by priority desc,seen desc limit 40"""):
        q=query(r['title'])
        key='arxiv '+q
        if len(q)<12 or c.execute('select 1 from searches where q=?',(key,)).fetchone():continue
        words=terms(q)
        if len(words)<3:continue
        url='https://export.arxiv.org/api/query?'+urlencode(dict(search_query=' AND '.join('all:'+w for w in sorted(words,key=lambda w:(-len(w),w))[:3]),max_results=4))
        try:rows=list(parse(url,fetch(url,timeout=6)))
        except Exception:
            c.execute('insert into searches values(?,unixepoch(),-1)',(key,))
            return
        c.execute('insert into searches values(?,unixepoch(),?)',(key,len(rows)))
        for link,title,body,pub in rows:
            if urlsplit(link).hostname!='arxiv.org' or not time.time()-2592000<pub<=time.time() or len(words&terms(title))<3:continue
            topic,p,reason=triage(title,body,'preprint')
            c.execute("""insert or ignore into items(url,title,body,source,kind,published,seen,topic,priority,state,reason)
              values(?,?,?,'arXiv lookup','preprint',?,unixepoch(),?,10,'pending','Possible original research behind a lead')""",(link.replace('http://','https://'),title[:350],body[:6000],pub,topic))
        break
