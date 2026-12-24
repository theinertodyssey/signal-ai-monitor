"""External selection proxy. Keep only ids, titles and conference presentation categories."""
from pathlib import Path
import json
from urllib.request import urlopen
def download(path):
    url='https://iclr.cc/static/virtual/data/iclr-2025-orals-posters.json'
    data=json.loads(urlopen(url,timeout=75).read(80000000))
    print(list(data)[:5] if type(data)==dict else list(data[0]),flush=True)
    rows=data.get('results',[]) if isinstance(data,dict) else data
    print(len(rows),list(rows[0]),flush=True)
    path.write_text(json.dumps([{k:v for k,v in x.items() if k in ('id','name','title','event_type','type','session','presentation_type','track','decision','virtualsite_url','eventtype','session_name','presentation','format','category')} for x in rows]))


def evaluate(path):
    from signal1 import key,scores
    from ranking import encoder
    from fit_signal import ap
    from compare import stats
    import numpy as np
    seen=set(json.loads((path.parent/'training-keys.json').read_text()))
    examples={}
    for x in json.loads(path.read_text()):
        t=x['name']
        k=key(t)[:75]
        if k in seen or not k or x['decision'] not in ('Accept (Poster)','Accept (Oral)','Accept (Spotlight)'):continue
        examples[k]=(t,examples.get(k,(None,False))[1] or x['decision']!='Accept (Poster)')
    titles,y=zip(*examples.values())
    y=np.array(y)
    result=dict(source='https://iclr.cc/static/virtual/data/iclr-2025-orals-posters.json',n=len(y),positive=int(sum(y)))
    for name,p in zip(('v2','signal1'),scores(encoder()(titles))):
        result[name]=dict(ap=ap(y,p),**stats(y,p>=.5))
    Path('evaluation/venue-results.json').write_text(json.dumps(result,indent=2))
    print(result)
if __name__=='__main__':
    import sys
    path=Path(sys.argv[1])/'iclr.json'
    if not path.exists():download(path)
    evaluate(path)
