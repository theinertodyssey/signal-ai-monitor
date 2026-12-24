"""Train a regularized binary relevance model on frozen MiniLM embeddings."""
import numpy as np,json,sys
from ranking import encoder
from pathlib import Path
def read(name):return json.loads(Path('evaluation/'+name+'.json').read_text())
def fit():
    rows=read('train')
    x=encoder()([r[1] for r in rows])
    y=np.array([r[0] for r in rows])
    weights=np.where(y==1,.5/y.mean(),.5/(1-y.mean()))
    w=np.zeros(x.shape[1]);b=0.
    for _ in range(500):
        err=(1/(1+np.exp(-(x@w+b)))-y)*weights
        w-=4*(x.T@err/len(y)+.003*w)
        b-=float(err.mean())*2
    Path('classifier.json').write_text(json.dumps(dict(weights=w.tolist(),bias=b,threshold=.5,examples=len(rows))))
    print('trained',len(rows),'positives',sum(y))
if __name__=='__main__':fit()
