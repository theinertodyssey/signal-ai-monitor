"""Fixed publisher holdout. Never train or select thresholds here."""
from train import *
rows=read('holdout')
assert not {r[2] for r in rows}&{r[2] for r in read('train')}
model=json.loads(Path('classifier.json').read_text())
x=encoder()([r[1] for r in rows])
p=1/(1+np.exp(-(x@model['weights']+model['bias'])))
y=np.array([r[0] for r in rows],bool)
pred=p>=model['threshold']
tp=int(sum(pred&y))
metrics=dict(n=len(rows),tp=tp,fp=int(sum(pred&~y)),fn=int(sum(~pred&y)),tn=int(sum(~pred&~y)),recall=tp/float(sum(y)),precision=tp/max(float(sum(pred)),1))
print(metrics)
Path('evaluation/results.json').write_text(json.dumps(dict(metrics=metrics,errors=[r[1] for i,r in enumerate(rows) if pred[i]!=y[i]]),indent=2))
from ranking import escape
from collect import triage
fresh=read('fresh')
assert not {r[2] for r in fresh}&{r[2] for r in rows+read('train')}
x=encoder()([r[1] for r in fresh])
priority=(x@model['weights']+model['bias']>=0)|np.array([escape(t) or triage(t,'','evaluator')[1]>=12 for _,t,_ in fresh])
y=np.array([bool(r[0]) for r in fresh])
tp=int(sum(priority&y))
result=dict(n=len(y),tp=tp,fp=int(sum(priority&~y)),tn=int(sum(~priority&~y)),fn=int(sum(~priority&y)),precision=tp/max(1,int(sum(priority))),recall=tp/int(sum(y)))
print(result)
Path('evaluation/fresh-results.json').write_text(json.dumps(result,indent=2))
