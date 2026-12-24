import re, json, time, os, sqlite3, csv, concurrent.futures, datetime as dt
from urllib.request import Request,urlopen
from urllib.parse import urljoin,urlsplit,urlunsplit
from html.parser import HTMLParser
from html import unescape
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree as ET
from pathlib import Path

def db():
    c=sqlite3.connect(os.getenv('DATABASE','signal.sqlite'),timeout=30)
    c.row_factory=sqlite3.Row
    c.executescript('''
    pragma journal_mode=WAL;
    create table if not exists health(name primary key,last,ok,count,error);
    create table if not exists items(id integer primary key,url unique,title,body,source,kind,published,seen,topic,priority,state,reason,analysis,decided,attempts default 0);
    create index if not exists recent on items(seen);
    create table if not exists reports(id text primary key,created,body);
    create table if not exists outbox(id integer primary key,body,tries default 0,due default 0);
    create table if not exists calls(at,error);
    ''')
    return c

def sources():
    with open('sources.tsv') as f:
        return [r for r in csv.reader(f,delimiter='\t') if r and not r[0].startswith('#')]

def fetch(url,data=None,headers=None,timeout=18):
    req=Request(url,json.dumps(data).encode() if data else None,
                {'User-Agent':'SignalReader/1.0 (personal research feed reader)','Content-Type':'application/json',**(headers or {})})
    with urlopen(req,timeout=timeout) as r:
        b=r.read(8000001)
        if b.startswith(bytes([31,139])):
            import gzip,io
            b=gzip.GzipFile(fileobj=io.BytesIO(b)).read(8000001)
        if len(b)>8000000: raise ValueError('Response too large')
        return b

def clean(s):
    return ' '.join(unescape(re.sub(r'<[^>]*>',' ',s)).split())

def stamp(s):
    for parse in (parsedate_to_datetime,dt.datetime.fromisoformat):
        try:
            d=parse(s)
            return int((d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).timestamp())
        except Exception: pass
    return 0

class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links={}
        self.href=''
        self.skip=0
        self.words=[]
        self.date=0
    def handle_starttag(self,t,attrs):
        a=dict(attrs)
        if t=='a': self.href=a.get('href') or ''
        if t in ('script','style','nav','svg'): self.skip+=1
        if t=='meta' and a.get('property')=='article:published_time': self.date=stamp(a.get('content',''))
    def handle_endtag(self,t):
        if t=='a': self.href=''
        if t in ('script','style','nav','svg'): self.skip=max(0,self.skip-1)
    def handle_data(self,s):
        if not self.skip:
            self.words.append(s.strip())
            if self.href:self.links[self.href]=self.links.get(self.href,'')+' '+s.strip()

def page(b):
    p=Page()
    p.feed(b.decode(errors='replace'))
    return p

def canonical(url):
    u=urlsplit(url)
    if u.scheme not in ('http','https') or not u.hostname:return ''
    q='&'.join(x for x in u.query.split('&') if not x.startswith(('utm_','fbclid=')))
    return urlunsplit((u.scheme,u.netloc,u.path.rstrip('/'),q,''))

def parse(url,b):
    if b'<!ENTITY' in b:raise ValueError('XML entities disabled')
    if b'<html' in b[:2000].lower():
        for href,title in page(b).links.items():
            link=canonical(urljoin(url,href))
            u=urlsplit(link)
            if u.hostname!=urlsplit(url).hostname or not (re.fullmatch('/(news|blog|research|articles)/[^/]{5,}',u.path) or (u.hostname=='www.anthropic.com' and re.fullmatch('/claude-[a-z0-9-]*[0-9][a-z0-9-]*',u.path))):continue
            if u.path.split('/')[-1] in ('announcements','policy','features','product','research'):continue
            date=re.search(r'\d{4}-\d\d-\d\d',u.path)
            when=0
            for m in re.findall(r'[A-Z][a-z]{2,8} [0-9]{1,2}, [0-9]{4}',title):
                for fmt in ('%B %d, %Y','%b %d, %Y'):
                    try:when=int(dt.datetime.strptime(m,fmt).replace(tzinfo=dt.timezone.utc).timestamp())
                    except ValueError:pass
            european=re.search(r'([0-9]{1,2} [A-Z][a-z]+ [0-9]{4})',clean(title))
            if european:
                try:when=int(dt.datetime.strptime(european[1],'%d %B %Y').replace(tzinfo=dt.timezone.utc).timestamp())
                except ValueError:pass
            yield link,clean(title) if len(title.strip())>15 else u.path.split('/')[-1].replace('-',' '),'',stamp(date[0]) if date else when
        return
    root=ET.fromstring(b)
    for e in root.iter():
        if e.tag.split('}')[-1] not in ('item','entry'):continue
        a={x.tag.split('}')[-1]:''.join(x.itertext()) for x in e}
        link=next((x.get('href') for x in e if x.tag.endswith('link') and x.get('rel','alternate')=='alternate' and x.get('href')),a.get('link') or a.get('id',''))
        date=next((a[k] for k in ('published','pubDate','date','updated') if a.get(k)),'')
        yield canonical(urljoin(url,link.strip())),clean(a.get('title','')),clean(max((a.get(k,'') for k in ('summary','content','encoded','description')),key=len)),stamp(date)
        if url=='https://www.latent.space/feed':
            from social import DiscussionLinks
            parser=DiscussionLinks()
            parser.feed(a.get('encoded',''))
            parser.flush()
            for target,platform,author,label,context in parser.rows:
                yield target,author+' · '+label,context,stamp(date),platform,canonical(link)


topics={
'Safety':r'scheming|decepti|reward hack|misalign|self.preserv|interpretabil|loss of control|alignment|unauthori.ed|sandbag|oversight|sabotage',
'Science':r'millennium|conjecture|theorem|discovery|protein|materials? science|proof assistant|mathematical|physics|chemistry|drug design',
'Evaluations':r'benchmark|swe.bench|arc.agi|gpqa|humanity.s last|contamination|evaluation|leaderboard',
'Unexpected':r'unexpected|emergent|spontaneous|multi.agent|wedding|social structures|replicat|identity',
'Infrastructure':r'data cent|semiconductor|export control|regulat|acqui|merger|investment|chip|gpu|compute cluster|legislation',
'Models':r'open.weight|frontier|architectur|reasoning|multimodal|training|coding agent|language model|gpt-|gemini|claude|deepseek|mistral|grok|llama'}
def triage(title,body,kind):
    s=(title+' '+body[:1400]).lower()
    if re.search(r'\bbsd (rank|conjecture|proof)|birch.{1,12}swinnerton|millennium (prize|problem)',s):
        return 'Science',17,'Check proof status with independent mathematical institution'
    if kind=='lab' and re.search(r'(opus|sonnet|gpt|gemini|grok|muse|deepseek)[- ‑]+[0-9]+[.-][0-9]+',title.lower()) and re.search('introduc|releas|launch|new model|announc|^claude',title.lower()):
        return 'Models',14,'Frontier release. Verify material capabilities'
    if re.search(r'customer story|case study|webinar|tips and tricks|sponsors.only|office hours|roundup|weekly digest|% fewer (steps|tokens)',title.lower()):
        return 'Other',0,'Routine or customer-specific result'
    ai=re.search(r'\b(ai|llms?|agi|agents?|gpt|ml|deepseek|gemini|claude|anthropic|openai|grok)\b|artificial intelligence|neural network|language model|machine learning|deep learning|alphafold',s)
    if (ai or kind!='preprint' or re.search(r'formal proof|lean 4|proof assistant|machine.checked|automated reasoning|computer.assisted',s)) and re.search(r'millennium prize|birch and swinnerton|riemann hypothesis|navier.stokes (problem|solution)|proof of (the )?.+conjecture',s):
        return 'Science',15,'Major proof claim requires expert assessment'
    if re.search(r'constitution|rogue internal deployment|self.selected goals|sabotage|self.preservation|loss of control|scheming',s) and kind!='release':
        return 'Safety',12,'Potential change to control or training'
    if re.search(r'wedding|unexpected social|agents? (spontaneously|independently|created their own|trained (another|their own))|emergent social',s):
        return 'Unexpected',13,'Investigate documented spontaneous behavior'
    if kind=='lab' and re.search(r'^introducing |^meet |flagship|open.weight|longstanding problem',s):
        return 'Models',10,'Check new capability against prior limits'
    hits=[k for k,v in topics.items() if re.search(v,s)]
    if kind in ('journal','press') and not ai and not hits:return 'Other',0,'No clear AI connection'
    if re.search('webinar|office hours|podcast episode|gift guide|black friday',title.lower()):return 'Other',0,'Routine format'
    strong=re.search('scheming|misalign|reward hack|conjecture|millennium|swe.bench|arc.agi|first ever|self.preserv|emergent|unauthori.ed|new state.of.the.art|independent replication|frontier|introducing|open.weights|unexpected',s)
    score=1+min(3,len(hits))+3*bool(strong)+2*(kind in ('evaluator','lab'))-(kind=='discussion')
    return (hits or ['Other'])[0],max(1,score),'Review priority based on '+(', '.join(hits) or 'source scope')+(' and '+strong[0] if strong else '')

def read_source(r):
    name,kind,url=r
    try:
        unique={}
        from catalogs import entries
        b=fetch(url)
        for x in (entries(name,b) if name in ("HF papers","HF trending","Federal Register","OpenAlex","Crossref") else parse(url,b)):
            if x[0] and x[1]:unique.setdefault(x[0],x)
        rows=list(unique.values())
        if not rows:raise ValueError('Empty or unrecognised source')
        return rows,''
    except Exception as e:return [],str(e)[:160]

def scan(c,force=False):
    now=int(time.time())
    old={r['name']:r for r in c.execute('select * from health')}
    todo=[]
    for row in sources():
        n,k,url=row
        interval=14400 if k in ('journal','preprint') else 900
        if force or n not in old or now-old[n]['last']>=interval:todo.append(row)
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        for (name,kind,url),(rows,error) in zip(todo,pool.map(read_source,todo)):
            ok=old[name]['ok'] if name in old else 0
            with c:
                for link,title,body,pub,*extra in rows:
                    if extra:
                        platform,origin=extra
                        if os.getenv('VERCEL') and triage(title,body,kind)[1]<10:continue
                        c.execute("insert or ignore into items(url,title,body,source,kind,published,seen,topic,priority,state,reason) values(?,?,?,?,?,?,?,?,?,?,?)",
                          (link,title[:350],body,platform,'discussion',pub,now,triage(title,body,kind)[0],12,'pending' if triage(title,body,kind)[1]>=10 else 'archive','Digest context via '+origin))
                        c.execute("update items set title=?,body=? where url=? and source=? and reason=?", (title[:350],body,link,platform,'Digest context via '+origin))
                        continue
                    topic,p,reason=triage(title,body,kind)
                    state='pending' if p else 'excluded'
                    if pub>now+3600 or (pub and pub<now-7*86400) or (not pub and not ok):
                        state,reason='archive','Outside intake window or undated initial baseline'
                    if os.getenv('VERCEL') and state=='archive' and pub:continue
                    added=c.execute('insert or ignore into items(url,title,body,source,kind,published,seen,topic,priority,state,reason) values(?,?,?,?,?,?,?,?,?,?,?)',
                        (link,title[:350],body[:6000],name,kind,pub,now,topic,p,state,reason))
                    if added.rowcount and state=='pending' and kind not in ('discussion','press'):
                        for held in c.execute("select id,title from items where state='held' and attempts<3 and seen>?",(now-7*86400,)).fetchall():
                            shared=set(re.findall('[a-z0-9-]{5,}',title.lower()))&set(re.findall('[a-z0-9-]{5,}',held['title'].lower()))
                            if len(shared)>=2:c.execute("update items set state='review',reason='New related primary source' where id=?",(held['id'],))
                c.execute('insert or replace into health values(?,?,?,?,?)',(name,now,ok if error else now,len(rows),error))
            print(name,len(rows),error,flush=True)
if __name__=='__main__':scan(db(),True)
