from fit_signal import ap,read
from signal1 import *
from ranking import encoder,escape
from collect import triage
import sys
def stats(y,pred):
    tp=int(sum(pred&y))
    return dict(tp=tp,fp=int(sum(pred&~y)),fn=int(sum(~pred&y)),tn=int(sum(~pred&~y)),recall=tp/max(1,int(sum(y))),precision=tp/max(1,int(sum(pred))))
def run(root):
    seen=set(json.loads((root/'training-keys.json').read_text()))
    enc=encoder()
    report={}
    for name,rows in [('news',read('v3-holdout')),('research_proxy',json.loads((root/'external.json').read_text()))]:
        assert not seen.intersection(key(t)[:75] for _,t,*_ in rows)
        x=enc([t for _,t,*_ in rows])
        y=np.array([bool(r[0]) for r in rows])
        old,new=scores(x)
        metrics=report[name]={'n':len(y),'positives':int(sum(y))}
        for version,p in [('v2',old),('signal1',new)]:
            metrics[version]=dict(ap=ap(y,p),**stats(y,p>=.5))
            if name=='news':
                protected=np.array([escape(t) or triage(t,'',kind)[1]>=12 for _,t,_,kind in rows])
                metrics[version]['protected']=stats(y,(p>=.5)|protected)
    n=report['news']
    active=n['signal1']['ap']>n['v2']['ap'] and all(n['signal1']['protected'][k]>=n['v2']['protected'][k] for k in ('precision','recall'))
    report['mode']='active' if active else 'shadow'
    Path('evaluation/v3-results.json').write_text(json.dumps(report,indent=2))
    print(report,flush=True)
if __name__=='__main__':run(Path(sys.argv[1]))
