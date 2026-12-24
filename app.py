import pairing_web
from analyst import *
import threading,sys
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.parse import parse_qs
from html import escape

def date(t):
    return dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime('%d %b %Y · %H:%M') if t else 'Undated'

def esc(s):return escape(str(s))
def link(url,label):
    return f'<a target="_blank" rel="noopener noreferrer" href="{esc(url)}">{esc(label)} ↗</a>'

def render(c,args,public=False):
    raw=args.get('view',['News'])[0]
    view={'Intelligence':'News','Inbox':'News','Decisions':'Archive'}.get(raw,raw)
    helptext={'News':'Consequential developments and documented surprises from the past seven days.',
              'Archive':'Significant events by publication date. Select a day or search across the timeline.',
              'Reports':'Daily and weekly analysis, newest first.',
              'Sources':'Research, evaluation and discovery feeds. Discussion feeds provide leads only.'}
    if public:
        helptext={k:helptext[k] for k in ('News','Archive')}
    helptext.update(Watchlist='Exceptional claims awaiting stronger evidence. Source headlines are unconfirmed and excluded from briefings.',System='Hourly scans · UTC. Leads are checked automatically. No action is required.')
    if view not in helptext:view='News'
    day=args.get('day',[''])[0] if view=='Archive' else ''
    if day:dt.date.fromisoformat(day)
    query=args.get('q',[''])[0][:200]
    topic=args.get('topic',[''])[0]
    offset=max(0,int(args.get('offset',['0'])[0]))
    pages=list(helptext)
    nav=''.join(f'<a class="{"on" if view==v else ""}" href="?view={v}">{("Intelligence" if v=="News" else v)}</a>' for v in pages)
    if not public:nav+='<a href="/telegram">Telegram</a>'
    stats=dict(c.execute('select state,count(*) from items group by state'))
    health={r['name']:r for r in c.execute('select * from health')}
    count=sum(1 for n,k,u in sources() if n in health and not health[n]['error'])
    pending=stats.get('pending',0)+stats.get('review',0)
    calls=c.execute('select count(*) from calls where at>?',(time.time()-86400,)).fetchone()[0]
    last=c.execute('select error from calls order by rowid desc limit 1').fetchone()
    delivery=c.execute('select count(*),max(tries) from outbox').fetchone()
    status=f'{esc(MODEL)} · {calls} calls in 24h' if enabled() else 'Analyst offline · configure a model'
    if last and last[0]:status+=' · '+esc(last[0])
    status+=f' &nbsp; / &nbsp; Telegram '+(f'connected · {delivery[0]} queued · {delivery[1] or 0} retries' if telegram() else ('waiting for Start' if pairing_web.pending else 'offline'))
    body=''
    tables={r[0] for r in c.execute("select name from sqlite_master where type='table'")}
    if view=='System':
        body='<p>Waiting for the first v3 scan.</p>'
        if 'pipeline' in tables:
            screen,review,oldest,feeds,automatic=c.execute('select * from pipeline').fetchone()
            body=f'<article><small>Discovery</small><h3>{feeds} of {len(sources())} sources responding</h3>Reddit and X links come from a digest. No direct account access.</article><article><small>Review queue</small><h3>{screen} leads to screen · {review} investigations</h3>Oldest queued lead · {date(oldest) if oldest else "none"}<p>MiniLM ranks headlines. Signal-1 runs in shadow mode. GPT-OSS screens and investigates. Qwen checks proposed stories against the evidence.</p></article><article><small>Published</small><h3>{automatic} automated · {stats.get("included",0)-automatic} historical</h3></article>'
        if 'comparison' in tables:
            n,d=c.execute('select * from comparison').fetchone()
            body+=f'<article><small>Signal-1 · live comparison</small><h3>{n:,} leads scored · {d:,} disagreements</h3>Over the past 30 days. V2 still sets the order. These counts compare classifiers, not publication decisions.</article>'
    elif view=='Watchlist':
        if 'watch' in tables:
            for title,source,url,when in c.execute('select * from watch order by observed desc'):
                body+=f'<article><small>{esc(source)} · {date(when)} · Unconfirmed</small><h3><a href="{esc(url)}">{esc(title)}</a></h3>Independent confirmation or article-level review evidence is missing.</article>'
        if not body:body='<p>No qualifying unresolved claims in the last seven days.</p>' if 'watch' in tables else '<p>Watchlist unavailable.</p>'
    elif view=='Sources':
        for n,k,url in sources():
            h=health.get(n)
            body+=f'<article><small>{esc(k)}</small><h3>{link(url,n)}</h3>'+('Awaiting scan' if not h else esc(h['error'] or str(h['count'])+' entries')+' · Last success '+date(h['ok']))+'</article>'
    elif view=='Reports':
        for x in c.execute("select * from reports where instr(lower(body),lower(?)) order by created desc limit 30 offset ?",(query,offset)):
            body+=f'<article class="report"><small>{date(x["created"])} UTC</small><br>'+esc(x['body'])+'</article>'
    else:
        rows=c.execute("""select * from items where state='included'
        and coalesce(nullif(published,0),seen)>=?
        and (?='' or date(coalesce(nullif(published,0),seen),'unixepoch')=?)
        and (?='' or topic=?) and instr(lower(title||' '||source||' '||analysis),lower(?))
        order by coalesce(nullif(published,0),seen) desc,id desc limit 30 offset ?""",
        (time.time()-604800 if view=='News' else 0,day,day,topic,topic,query,offset)).fetchall()
        previous=None
        for x in rows:
            a=json.loads(x['analysis'])
            stamp=dt.datetime.fromtimestamp(x['published'] or x['seen'],dt.timezone.utc)
            if previous!=stamp.date():
                previous=stamp.date()
                body+=f'<h2>{stamp.strftime("%A, %d %B %Y")}</h2>'
            clock=('Date only' if a.get('date_only') else stamp.strftime('%H:%M UTC'))
            if not x['published']:clock='Collected '+clock
            origin='Historical review' if a.get('why')=='Selected for the historical timeline after source review.' else 'Automated review'
            body+=f"""<article><small>{origin} · {clock} · {esc(x['topic'])} · {esc(a['class'])}</small>
            <h3>{link(x['url'],a['headline'])}</h3><p>{esc(a['what'])}</p>
            <p class=why><b>Why it matters</b> {esc(a['matters'])}</p>
            <p><b>Limits</b> {esc(a['limits'])}</p>
            <details><summary>Evidence and context · {esc(x['source'])}</summary>
            <p>{esc(a['new'])}</p><p>{esc(x['reason']) if x['reason']!=a['new'] else ''}</p>"""
            for ref in a['refs']:
                body+='<blockquote>'+link(ref['url'],ref['source'])+' · '+esc(ref['label'])
                if ref.get('quote'):body+='<br>“'+esc(ref['quote'])+'”'
                body+='</blockquote>'
            body+='</details>'
            if public:body+=f'<p><a href="https://t.me/PriyanshuSignalBot?start=feedback_{int(x["id"])}">Rate or track via bot · owner only ↗</a></p>'
            body+='</article>'
    if not body:body='<article>No published events match this period or search.</article>'
    opts=''.join(f'<option {"selected" if topic==t else ""}>{t}</option>' for t in list(topics)+['Other'])
    from urllib.parse import urlencode
    filters=f'<input type=date aria-label="Archive date" name=day value="{esc(day)}">' if view=='Archive' else ''
    pager=' '.join('<a href="?'+esc(urlencode(dict(view=view,q=query,topic=topic,day=day,offset=i)))+'">'+label+'</a>' for i,label in [(offset-30,'← Previous'),(offset+30,'Next →')] if i>=0 and (i<offset or body.count('<article')==30))
    return f"""<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Signal · AI intelligence</title>
    <style>*{{box-sizing:border-box}}body{{margin:auto;background:#f4f5f1;color:#172e2b;font:16px/1.6 system-ui;max-width:1000px;padding:3vw 4vw 10vh}}header,nav,form,.metrics{{display:flex;gap:16px;align-items:center;flex-wrap:wrap}}header{{justify-content:space-between}}small,header,.metrics{{font:12px monospace;letter-spacing:1px;text-transform:uppercase;color:#38655f}}strong{{font: bold 26px system-ui;color:#163a33}}nav{{border-bottom:1px solid #b6c3bb;margin:25px 0}}nav a{{padding:10px 0}}.on{{border-bottom:3px solid #128365}}a{{color:#116450;text-decoration:none}}a:hover{{text-decoration:underline}}h2{{margin:32px 0 8px;padding-top:12px;border-top:1px solid #bccdc3;font-size:19px}}h1,h3{{font:normal 46px/1.15 Georgia;margin:24px 0}}h3{{font-size:26px;margin:12px 0}}h3 a{{color:inherit}}article{{background:white;margin:15px 0;padding:26px;border:1px solid #dce3dc;border-radius:9px;overflow-wrap:anywhere}}.report{{white-space:pre-wrap}}input,select,button{{border:1px solid #c5d0c9;border-radius:5px;padding:12px;font:inherit;max-width:100%}}input{{flex:1}}button{{background:#154c40;color:white;cursor:pointer}}.why,blockquote{{padding:12px 16px;background:#eff5f1;border-left:3px solid #5e9982;margin:16px 0}}summary{{cursor:pointer}}details,.status{{font-size:14px;color:#536661}}.filters{{display:flex;flex-wrap:wrap;gap:8px;margin:18px 0}}.filters a{{padding:6px 14px;background:#e4ebe6;border-radius:20px}}.filters .active{{color:white;background:#154c40}}h1{{margin-bottom:6px}}nav{{gap:20px}}.status{{margin-top:8px}}article small{{line-height:1.8}}</style>
    <header><strong>◒ Signal <small>v3</small></strong> AI intelligence &nbsp; / &nbsp; UTC</header><nav>{nav}</nav>
    {f'<div class=metrics>{count}/{len(sources())} sources responding &nbsp; · &nbsp; {pending} awaiting review &nbsp; · &nbsp; {stats.get("included",0)} published</div><div class=status>{status}</div>' if view=='Sources' else ''}<h1>{'Intelligence' if view=='News' else esc(view)}</h1><p>{helptext[view]}</p>
    {'' if view in ('Sources','Watchlist','System') else f'<form>{filters}<input type=hidden name=view value="{esc(view)}"><input name=q placeholder="Search events" value="{esc(query)}">'+('' if view=='Reports' else f'<select name=topic><option value="">All topics</option>{opts}</select>')+'<button>Search</button></form>'}
    {body}{pager if view!='Sources' else ''}</html>"""

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path=="/telegram":return pairing_web.serve(self,telegram)
        self.send_error(404)
    def do_GET(self):
        if self.path=="/telegram":return pairing_web.serve(self,telegram)
        if urlsplit(self.path).path!='/':return self.send_error(404)
        c=db()
        try:b=render(c,parse_qs(urlsplit(self.path).query)).encode()
        except ValueError:return self.send_error(400)
        finally:c.close()
        self.send_response(200)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)

def worker(fn,delay):
    c=db()
    while True:
        try:fn(c)
        except Exception as e:print(fn.__name__,type(e).__name__,str(getattr(e,'code','')),flush=True);time.sleep(60)
        time.sleep(delay)

def analyze(c):
    if enabled():
        try:screen(c)
        except (ValueError,TypeError,KeyError):
            print('Invalid screening response. Batch deferred.',flush=True)
            time.sleep(10)
        for _ in range(3):
            if not review(c):break

if __name__=='__main__':
    os.chdir(Path(__file__).resolve().parent)
    from history import backfill
    with db() as archive:backfill(archive)
    server=ThreadingHTTPServer(('127.0.0.1',int(os.getenv('PORT','8787'))),Handler)
    if '--dashboard-only' not in sys.argv:
        for fn,delay in [(scan,60),(analyze,5),(schedule,30),(deliver,2)]:
            threading.Thread(target=worker,args=(fn,delay),daemon=True).start()
    server.serve_forever()
