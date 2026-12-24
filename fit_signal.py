"""Fit two classifiers. Select by validation AP before reading evaluation labels."""
from signal1 import *
from train import read,encoder
import hashlib,sys
from pathlib import Path
impact=re.compile(r'\b(solves?|solved|discovery of|discovering new|proves?|proving|open problems?|conjecture|milestone|superhuman|breakthrough|world record|gold medal|first ever|olympiad|emergent behavio\w*|unexpected behavio\w*|spontaneous\w*|self.replication|self.preservation|deception|deceptive|scheming|sandbagging|misalignment|sabotage|reward hacking|loss of control|rogue|model collapse|autonomous replication|contamination|benchmark saturation|jailbreaks at scale|frontier models?|new state of the art|open.weight|export controls?|constituti\w+ AI|reasoning models?|agentic misalignment|AI act|multi.agent collusion|self.improving|artificial general intelligence|human.level|long.horizon autonomy|safety failures?)\b|(?:gpt|claude|gemini|grok|o[134]|deepseek|llama)[ .-]?\d|\$\d+\s*(?:billion|b\b)',re.I)
noise=re.compile('review of|systematic review|case study|commentary|webinar|introduction to|how to|guide to|podcast|perspective on|opinion|editorial|partner|workshop|tips|recap|customer|course|tutorial|survey of|applications of|potential of|for beginners|interview',re.I)
def ap(y,p):
    z=y[np.argsort(-p)]
    return float((z*z.cumsum()/np.arange(1,len(z)+1)).sum()/max(1,z.sum()))
def fit(x,y,w,hidden):
    rng=np.random.default_rng(7)
    w=w/np.where(y,w[y==1].sum(),w[y==0].sum())*.5
    m=dict(weights=np.zeros(hidden or x.shape[1]),bias=0.)
    if hidden:m.update(hidden=rng.normal(0,.15,(x.shape[1],hidden)),offset=np.zeros(hidden))
    for _ in range(95):
        h=np.tanh(x@m['hidden']+m['offset']) if hidden else x
        err=(sigmoid(h@m['weights']+m['bias'])-y)*w
        if hidden:
            delta=err[:,None]*m['weights']*(1-h*h)
            m['hidden']-=2*(x.T@delta+.001*m['hidden'])
            m['offset']-=.25*delta.sum(0)
        m['weights']-=5*(h.T@err+.002*m['weights'])
        m['bias']-=err.sum()
    return {k:np.asarray(v).round(7).tolist() for k,v in m.items()}
def main(root):
    impact_rows=[]
    for f in sorted((root/'impact').glob('*.json')):
        batch=[t for t in json.loads(f.read_text()) if t.get('title')]
        top=np.percentile([r['cited_by_count'] for r in batch],90)
        impact_rows.extend([[int(r['cited_by_count']>=top),r['title'],r['id']] for r in batch])
    unique={key(t):[y,t,url] for y,t,url in impact_rows}
    blocked={key(t)[:75] for rows in (read('holdout'),read('fresh'),read('v3-holdout'),unique.values()) for _,t,*_ in rows}
    seed=read('train')
    unique={k:r for k,r in unique.items() if k[:75] not in {key(t)[:75] for _,t,_ in seed}}
    enc=encoder()
    xs=list(enc([t for _,t,_ in seed]));ys=[y for y,*_ in seed];ws=[16.]*len(seed)
    seen={key(t)[:75] for _,t,_ in seed}
    assert not seen.intersection({key(t)[:75] for _,t,*_ in read('v3-holdout')})
    manifest=json.loads(Path('evaluation/corpus.json').read_text())
    for filename,digest in sorted(manifest.items()):
        f=root/'cache3'/filename
        if hashlib.sha256(f.read_bytes()).hexdigest()!=digest:raise ValueError('Changed training input '+filename)
        data=np.load(f)
        for t,x in zip(data['t'],data['x']):
            k=key(t)[:75]
            if k in blocked or k in seen:continue
            seen.add(k)
            pos=bool(impact.search(t) and not noise.search(t))
            xs.append(x);ys.append(int(pos));ws.append(2. if pos or noise.search(t) else (.5 if f.stem=='lab' else .1))
    x,y,w=np.array(xs,dtype='float32'),np.array(ys),np.array(ws)
    valid=np.random.default_rng(312).random(len(y))<.1
    valid[:len(seed)]=False
    results={}
    for h in [0,24]:
        m=fit(x[~valid],y[~valid],w[~valid],h)
        results[h]=ap(y[valid],predict(x[valid],m))
    best=max(results,key=results.get)
    print('validation',results,'selected hidden width',best,flush=True)
    m=fit(x,y,w,best)
    m.update(examples=len(y),positive=int(y.sum()),seed=len(seed),threshold=.5,validation=results)
    print(len(y),sum(ys),len(unique))
    Path('signal-1.json').write_text(json.dumps(m))
    (root/'external.json').write_text(json.dumps(list(unique.values())))
    (root/'training-keys.json').write_text(json.dumps(sorted(seen)))
if __name__=='__main__':main(Path(sys.argv[1]))
