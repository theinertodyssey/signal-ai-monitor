"""A bounded multi-event investigation. Each record has its own permitted evidence set."""
import concurrent.futures,json,time,re
import analyst as a
import passages,intake
from collect import sources,fetch,page,urlsplit

def document(t):
    body=t['body'] or ''
    u=urlsplit(t['url'])
    target=None
    if u.hostname=='arxiv.org' and re.fullmatch(r'/abs/\d{4}\.\d{4,5}(v\d+)?',u.path):
        target='https://arxiv.org/html/'+u.path[5:]
    elif t['kind'] in ('lab','journal','evaluator') and u.scheme=='https' and u.hostname in {urlsplit(s[2]).hostname for s in sources()}:
        target=t['url']
    if target:
        try:
            words=' '.join(page(fetch(target,timeout=6)).words)
            if u.hostname=='arxiv.org':
                # Select actual result and limitation passages across the paper without joining unrelated spans.
                passages=list(re.finditer(r'(?i)\b(?:we (?:find|show|observe|demonstrate)|our results|limitations include|we caution)\b[^.]{55,280}\.',words))
                if passages:
                    selected=max(passages,key=lambda m:len(a.terms(t['title'])&a.terms(m[0])))
                    body=body[:560]+' […] '+selected[0]
            if len(body)<500:body+=' '+words[:1600]
            match=re.search(r'\b(?:limitations|conclusions|results)\b.{150,480}',words,re.I)
            if match:body=body[:900]+' […] '+match[0]
        except Exception:pass
    return dict(id=t['id'],source=t['source'],title=t['title'][:180],published=t['published'],url=t['url'],kind=t['kind'],text=' '.join(body.split())[:1400])

def batch(c,dated=False):
    eligible=" and published>0" if dated else ""
    rows=c.execute("select * from items where state='review' and kind not in ('discussion','press')"+eligible+" order by (priority>=12 and attempts<3) desc,priority desc,(kind in ('lab','evaluator')) desc,attempts,published desc,seen desc limit 3").fetchall()
    old=c.execute("select * from items where state='review' and kind not in ('discussion','press')"+eligible+" order by (reason='Retry incomplete review' and attempts<=2) desc,attempts,seen,id limit 4").fetchall()
    rows=list({r['id']:r for r in rows+old}.values())[:4]
    if not rows:return 0
    groups={}
    for r in rows:
        linked=[t for t in a.related(c,r) if t['kind'] not in ('press','discussion') and intake.same_subject(t['title'],r['title'])]
        groups[r['id']]=[r]+linked[:1]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        docs={d['id']:d for d in pool.map(document,{t['id']:t for group in groups.values() for t in group}.values())}
    packets={i:{t['id']:dict(docs[t['id']],text=docs[t['id']]['text'][:1400 if t['id']==i else 600]) for t in g} for i,g in groups.items()}
    prior=[json.loads(t[0])['headline'] for t in c.execute("select analysis from items where state='included' order by decided desc limit 18")]
    prepared={i:passages.prepare(docs) for i,docs in packets.items()}
    rubric=a.JUDGE.replace('a short exact quote','a passage number').replace('"verbatim excerpt of 35-220 characters"','passage_number')
    prompt=rubric+""" Apply that rubric separately to EACH group. Return only {"reviews":{"<group id>":{...decision object...}}}. Use only records within that group. Never infer verification from venue. For independent replication quote the evaluator's own measurement. Keep each field under 24 words."""
    with c:c.executemany('update items set attempts=attempts+1 where id=?',[(i,) for i in groups])
    prompt+=" Required keys in reviews: "+", ".join(str(i) for i in groups)+". Every include needs a full object and evidence triples [record_id, integer_passage_number, label]. Cite only passages directly supporting the claim. Report consequential first-party observations as preliminary or unusual with attribution, without claiming replication. An independent measurement is mandatory for breakthrough status. If previous events cover this episode, mark duplicate unless a materially new finding is documented. For hold/exclude/duplicate give only decision and why."
    results=a.ask(c,prompt,dict(groups={i:d[0] for i,d in prepared.items()},previous=prior))['reviews']
    checks={}
    def save(i,state,why,item):
        item['alert']=state=='included' and item.get('alert',False)
        with c:
            c.execute('update items set state=?,reason=?,analysis=?,decided=? where id=?',(state,why,json.dumps(item),int(time.time()),i))
            from feedback import schema
            schema(c)
            c.execute("insert or replace into claim_log values(?,?,?,?,?)",(groups[i][0]['url'],time.time(),state,why,json.dumps(item.get('refs',[]))))
            if item['alert']:a.queue(c,'Exceptional AI development\n'+a.format_item(item))
    for i,group in groups.items():
        item=results.get(str(i))
        if not isinstance(item,dict):continue
        try:
            passages.resolve(item,prepared[i][1])
            state,why=a.gate(c,group[0],item,packets[i])
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            print("Decision validation",type(exc).__name__,flush=True)
            continue
        if state=='included':
            checks[i]=dict(summary={k:item[k] for k in a.fields},refs=item['refs'],context=packets[i][i]['text'][:850])
        else:save(i,state,why,item)
    if checks:
        verdict=a.ask(c,a.CHECK+""" Review EACH candidate separately. Return {"checks":{"<id>":{"publish":true,"reason":"..."}}}. Reject if the same underlying data, common ownership or vendor claims are called independent. Require matching claim and methods for replication. Verify every factual assertion against evidence. Reject duplicate events within batch.""",dict(candidates=checks,previous=prior))['checks']
        for i in checks:
            v=verdict.get(str(i),{})
            if not isinstance(v,dict) or not isinstance(v.get('reason'),str) or not v['reason'].strip():continue
            item=results[str(i)]
            state,why=a.gate(c,groups[i][0],item,packets[i])
            if v.get('publish') is not True:state,why='held',v['reason']
            save(i,state,why,item)
    missing=sum(c.execute("select state from items where id=?",(i,)).fetchone()[0]=='review' for i in groups)
    print('Investigated',len(groups)-missing,'of',len(groups),'sent for second check',len(checks),flush=True)
    if missing:
        with c:
            c.executemany("update items set reason='Retry incomplete review' where id=? and state='review'",[(i,) for i in groups])
        raise ValueError('Incomplete reviews retained')
    return len(groups)
