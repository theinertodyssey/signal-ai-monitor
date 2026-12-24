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
            body=passages.evidence(body,words)
        except Exception:pass
    return dict(id=t['id'],source=t['source'],title=t['title'][:180],published=t['published'],url=t['url'],kind=t['kind'],text=' '.join(body.split())[:1400])

def batch(c,dated=False):
    eligible=" and published>0" if dated else ""
    rows=c.execute("select * from items where state='review' and kind not in ('discussion','press')"+eligible+" order by (priority>=12 and attempts<3) desc,priority desc,(kind in ('lab','evaluator')) desc,attempts,published desc,seen desc limit 3").fetchall()
    old=c.execute("select * from items where state='review' and kind not in ('discussion','press')"+eligible+" order by (reason='Retry incomplete review' and attempts<=2) desc,attempts,seen,id limit 4").fetchall()
    rows=list({r['id']:r for r in rows+old}.values())[:4]
    retry=next((r for r in rows if r['reason']=='Retry incomplete review' and r['attempts']<=2),None)
    if retry:rows=[retry]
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
    prompt="""You are evaluating a queue of UNRELATED AI news stories. Each keyed assignment is a separate editorial decision. No first story or shared topic exists. Never reject a story for being unrelated to a different assignment. Only compare with published headlines to detect repeated coverage.
Return {"reviews":{"<assignment id>":{"decision":"exclude","why":"specific limitation of this story"}}} with one object for every assignment. Each assignment has a primary source and possibly context. An include requires these additional keys:
impact (integer 4 for material or 5 for exceptional), event (unique actor-object-version slug), headline, who, when, what, new, matters, limits, class, evidence.
Class is unusual, preliminary, announcement, incremental, breakthrough or disputed. Directly documented surprising agent behaviour can qualify on its own. A major capability, safety, scientific, infrastructure or policy change must explain the prior limit and demonstrated difference. Keep demonstrations distinct from deployment and proposed proofs distinct from acceptance. Never claim a proof was accepted. Reject opinions, narrow results, minor gains and unsupported extrapolation. Ask whether benchmark results control for cost, harness and contamination.
Evidence labels: company-reported for a lab, preliminary for preprints, demonstration, disputed or independently verified. For an attributable lab observation, research claim or major launch, assess the impact of what was actually observed, demonstrated or released. Lack of replication limits how confidently to report it and is never by itself a reason to exclude. If evidence suggests substantial impact but is inconclusive, hold for further evidence. Reject small or narrow effects with the concrete reason. Only breakthrough or incremental classifications require replication. To claim independent verification, both sources must contain the exact subject (versioned model), test, protocol and numeric result with units. Include these fields in claim and repeat subject, test and result in what or new.
Use concise English under 24 words per field. Ground every factual statement in its own cited passages. No URLs. No quota."""
    with c:c.executemany('update items set attempts=attempts+1 where id=?',[(i,) for i in groups])
    prompt+=" Required keys in reviews: "+", ".join(str(i) for i in groups)+". Every include needs a full object and evidence objects with integer record_id, integer passage_number and label. Cite only passages directly supporting the claim. Report consequential first-party observations as preliminary or unusual with attribution, without claiming replication. An independent measurement is mandatory for breakthrough status. If previous events cover this episode, mark duplicate unless a materially new finding is documented. For hold/exclude/duplicate give decision and why, set impact to 0, class to unverified, evidence to [], all unused strings including claim fields to empty strings."
    results=a.ask(c,prompt,dict(groups={i:dict(primary=d[0][0],context=d[0][1:]) for i,d in prepared.items()},published_headlines=prior))['reviews']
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
        if intake.crossed(str(item.get('why',''))):continue
        try:
            passages.resolve(item,prepared[i][1])
            state,why=a.gate(c,group[0],item,packets[i])
        except (ValueError,TypeError,KeyError,AttributeError) as exc:
            print("Decision validation",type(exc).__name__,str(exc) if str(exc) in ('Invalid passage','Invalid evidence','Missing rationale','Incomplete analysis','Invalid classification','Empty event key') else 'Malformed fields',flush=True)
            continue
        if state=='excluded' and intake.replication_only(why):
            state='held'
            why='Needs external evidence. '+why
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
