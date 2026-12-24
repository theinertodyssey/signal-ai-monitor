"""Cloud-only semantic prioritization. Similarity never constitutes verification."""
from pathlib import Path
import os
os.environ['TOKENIZERS_PARALLELISM']='false'
themes=[
'New flagship frontier AI model release achieves a major new capability in difficult reasoning coding vision and autonomous computer use',
'AI solves a famous open mathematical problem or a longstanding conjecture with a formal proof',
'AI agents independently coordinate unexpected social behavior and abandon assigned tasks to pursue their own goals',
'Independent researchers discover serious failures of AI alignment control oversight and safety in frontier model evaluations',
'A scientific discovery made using artificial intelligence advances astronomy physics biology materials or medicine',
'A new generation of AI systems can independently operate software or do long tasks previously requiring humans',
'A major breakthrough in computing cost or government decision alters who can train frontier models']
noise=['Corporate customer success stories, service pricing, an app integration, marketing partnership or a new office',
       'A guide, tips, podcast, interview, commentary, roundup or opinion on industry trends',
       'A small improvement to loss functions and fine tuning on a specialized machine learning dataset']
def encoder():
    import numpy as np,onnxruntime as ort
    from tokenizers import Tokenizer
    folder=Path(__file__).resolve().parent/'weights'
    t=Tokenizer.from_file(str(folder/'tokenizer.json'))
    t.enable_truncation(max_length=88)
    t.enable_padding()
    opt=ort.SessionOptions()
    opt.intra_op_num_threads=2
    opt.inter_op_num_threads=1
    model=ort.InferenceSession(str(folder/'model_quantized.onnx'),opt,providers=['CPUExecutionProvider'])
    def embed(texts):
        enc=t.encode_batch(texts)
        ids=np.array([x.ids for x in enc],dtype='int64')
        mask=np.array([x.attention_mask for x in enc],dtype='int64')
        vector=model.run(None,dict(input_ids=ids,attention_mask=mask,token_type_ids=np.zeros_like(ids)))[0]
        pooled=(vector*mask[:,:,None]).sum(axis=1)
        return pooled/np.maximum(np.linalg.norm(pooled,axis=1,keepdims=True),1e-8)
    return lambda texts:np.concatenate([embed(texts[i:i+16]) for i in range(0,len(texts),16)])

import json,re

def escape(title):
    return bool(re.search(r'arc.agi|swe.bench|gpqa|world record|new high score|benchmark (saturat|contaminat)|humanity.s last|(?:[$€£]\s*\d+(?:\.\d+)?\s*(?:b|bn|billion|trillion)\b)|deceptive|self.preserv|scheming|emergent social|unexpected behavio|autonomous replication|conjecture|millennium|formal proof|loss of control|constitution|sabotage|reward hack|frontier (model|ai)|sandbagging|agents?.{0,50}(spontaneous|wedding|refus|collud)',title,re.I))

def rank(c):
    import numpy as np
    model=json.loads(Path(__file__).with_name('classifier.json').read_text())
    from signal1 import scores,policy,predict
    from feedback import preference,schema
    schema(c)
    embed=encoder()
    personal=preference(c,embed)
    mode=json.loads((Path(__file__).parent/'evaluation/v3-results.json').read_text())['mode']
    c.execute('create table if not exists vectors(id integer primary key,url,v,score,neighbor,similarity)')
    c.execute('delete from vectors where not exists(select 1 from items i where i.id=vectors.id and i.url=vectors.url and i.seen>unixepoch()-864000)')
    c.execute('create table if not exists comparisons(url primary key,v2,signal1,similarity,at)')
    c.execute('delete from comparisons where at<unixepoch()-2592000')
    existing=c.execute('select url,v,score,similarity from vectors where url not in (select url from comparisons) limit 4000').fetchall()
    if existing:
        oldx=np.vstack([np.frombuffer(r['v'],dtype='float16') for r in existing])
        new=predict(oldx,json.loads(Path(__file__).with_name('signal-1.json').read_text()))
        c.executemany('insert or ignore into comparisons values(?,?,?,?,unixepoch())',[(r['url'],r['score'],float(v),r['similarity']) for r,v in zip(existing,new)])
    rows=c.execute("""select * from items where state in ('pending','review') and id not in (select id from vectors)
        order by priority desc,seen desc limit 1800""").fetchall()
    if not rows:return len(existing)
    old=c.execute('select id,v from vectors order by id desc limit 4000').fetchall()
    ids=[r[0] for r in old]+[r['id'] for r in rows]
    x=embed([r['title'] for r in rows]).astype('float32')
    base,new=scores(x)
    p=policy(base,new,mode)
    allx=np.vstack([np.frombuffer(r[1],dtype='float16') for r in old]+[x])
    similarities=x@allx.T
    with c:
        for i,r in enumerate(rows):
            prev=similarities[i,:len(old)+i]
            best=int(prev.argmax()) if len(prev) else None
            sim=float(prev[best]) if len(prev) else 0.
            neighbor=ids[best] if sim>.64 else None
            score=float(p[i])
            c.execute('insert into vectors values(?,?,?,?,?,?)',(r['id'],r['url'],x[i].astype('float16').tobytes(),score,neighbor,sim))
            c.execute('insert or replace into comparisons values(?,?,?,?,unixepoch())',(r['url'],float(base[i]),float(new[i]),sim))
            if r['state']!='pending':continue
            priority=max(r['priority'],round(11*score),8 if score>=model['threshold'] else 0,12 if escape(r['title']) else 0,7 if sim<.36 and r['topic']!='Other' else 0)
            if personal is not None and float(x[i]@personal)>.4 and priority<10:priority+=1
            state='review' if priority>=12 else 'pending'
            reason=f'Semantic review score {score:.2f}, priority {priority}'
            if r['kind']=='preprint' and priority<4 and sim>.36 and r['topic']=='Other' and r['id']%10:
                state,reason='archive','Low relevance preprint retained for related searches'
            if sim>.94 and r['kind'] in ('press','discussion'):
                other=c.execute('select title,kind,state from items where id=?',(neighbor,)).fetchone()
                if other and other['kind'] in ('press','discussion') and other['state'] in ('review','pending') and re.findall(r'\d+',other['title'])==re.findall(r'\d+',r['title']):
                    state,reason='duplicate',f'Similar discovery lead {neighbor}'
            c.execute('update items set priority=?,state=?,reason=? where id=?',(priority,state,reason,r['id']))
    return len(rows)+len(existing)
