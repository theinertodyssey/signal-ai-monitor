"""Event matching and recency checks shared by intake and review."""
import re,time,datetime,concurrent.futures
import collect

stop=set('and how who does what when will would has have this that from with about over their them they using model models large language agents agent open research first frontier news new says after than into more could post read study shows finds results'.split())
def words(title):
    return set(re.findall(r'[a-z0-9]+(?:[.-][a-z0-9]+)*',title.casefold().replace('‑','-')))-stop
def same_subject(a,b):
    x,y=words(a),words(b)
    common={w for w in x&y if len(w)>=4 and not w.isdigit()}
    if len(common)<2:return False
    versions=lambda s:set(re.findall(r'\b\d+\.\d+\b',s))
    if versions(a) and versions(b) and versions(a).isdisjoint(versions(b)):return False
    return len(common)>=3 or len(common)>=.38*min(len(x),len(y))

def article_date(url):
    u=collect.urlsplit(url)
    if u.scheme!='https' or u.hostname not in {collect.urlsplit(s[2]).hostname for s in collect.sources()}:return 0
    try:
        page=collect.page(collect.fetch(url,timeout=5))
        if page.date:return page.date
        text=' '.join(' '.join(page.words).split())[:650]
        date=re.search(r'(?:Published |— |\| |^)([A-Z][a-z]{2,8} \d{1,2}, \d{4})\b',text)
        if date:
            for fmt in ('%b %d, %Y','%B %d, %Y'):
                try:return int(datetime.datetime.strptime(date[1],fmt).replace(tzinfo=datetime.timezone.utc).timestamp())
                except ValueError:pass
    except Exception:pass
    return 0

def maintain(c):
    now=int(time.time())
    print("Recovered cross-event decisions",recover(c),flush=True)
    c.execute('create table if not exists date_checks(url primary key,checked)')
    c.execute("delete from date_checks where checked<?",(now-86400,))
    c.execute("update items set state='archive',reason='Outside current reporting window' where state in ('pending','review') and published>0 and published<?",(now-604800,))
    # Repair previous weak routes without erasing a past editorial decision.
    c.execute("""update items set state=case when decided>0 then 'held' else 'pending' end,
        priority=4,reason='Needs a specific subject match',attempts=0
        where reason='Related primary source for a discovery lead' and state='review'""")
    c.execute("""update items set state='review',reason='Retry with numbered source passages',priority=max(16,priority),attempts=0
        where state='held' and reason='Evidence excerpt failed validation' and kind in ('lab','evaluator','journal')
        and attempts<2 and published>=?""",(now-604800,))
    rows=c.execute("""select id,url from items where state in ('pending','review','held') and kind in ('lab','evaluator','journal')
        and not coalesce(published,0) and url not in (select url from date_checks)
        order by priority desc,seen desc limit 16""").fetchall()
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        for r,pub in zip(rows,pool.map(article_date,[r['url'] for r in rows])):
            c.execute('insert or replace into date_checks values(?,?)',(r['url'],now))
            if not pub:
                c.execute("update items set state='held',reason='Publication date unresolved' where id=? and state in ('pending','review')",(r['id'],))
                continue
            c.execute("update items set state='pending',reason='Original date recovered' where id=? and reason='Publication date unresolved'",(r['id'],))
            c.execute('update items set published=? where id=?',(pub,r['id']))
            if pub<now-604800 or pub>now+3600:
                c.execute("update items set state='archive',reason='Original publication outside reporting window' where id=?",(r['id'],))
    return len(rows)

def crossed(reason):
    return bool(re.search(r'\bunrelated to (?!ai\b|artificial intelligence\b)|\b(?:not|isn.t) (?:about |part of )?(?:the )?(?:first|primary|main|target|same|other) (?:event|story|record|article|group|topic)|\b(?:different|separate) (?:event|story) (?:than|from)|\bnot (?:related|relevant) to (?:the )?(?:first|main|other|primary)',reason,re.I))

def recover(c):
    bad=[(i,) for i,s in c.execute("""select id,reason from items where state in ('excluded','held','duplicate') and decided>0 and kind not in ('discussion','press')""") if crossed(s or '')]
    c.executemany("update items set state='review',reason='Reassess independently after batch mismatch',priority=max(priority,15),attempts=0 where id=?",bad)
    thin=[(i,) for i,s in c.execute("""select id,reason from items where state='excluded' and kind in ('lab','evaluator','preprint','journal') and decided>0 and published>=unixepoch()-604800 and attempts<3""") if replication_only(s or '')]
    c.executemany("update items set state='review',reason='Recheck material impact using article results',priority=max(16,priority) where id=?",thin)
    return len(bad)+len(thin)

def replication_only(reason):
    text=reason.lower()
    if re.search(r'narrow|routine|minor|incremental|marginal|small gain|out of scope|one benchmark|no material|no clear|no quantitative|and quantitative|limited to (?:one|a single)',text):return False
    return bool(re.search(r'(?:lack(?:s|ing)?|without|no|missing|requires?) (?:an? )?(?:independent|external) (?:replication|verification|confirmation|corroboration|validation)',text))
