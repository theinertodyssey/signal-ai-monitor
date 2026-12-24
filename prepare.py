import json,sys,time,hashlib
from pathlib import Path
import numpy as np
from ranking import encoder
from signal1 import key
from collect import db
root=Path(sys.argv[1])
cache=root.parent/'cache3'
cache.mkdir(exist_ok=True)
def dump(name,rows): (root/name).write_text(json.dumps(rows))
dump('lab.json',[t for t, in db().execute("select title from items where source in ('OpenAI','DeepMind','Google AI','Mistral','Microsoft Research','Hugging Face','TechCrunch','Ars Technica','Science','Nature','Google News','Policy leads','Science leads','Anthropic','Meta','ARC blog','METR')")])
encode=encoder()
for _ in range(int(sys.argv[2]) if len(sys.argv)>2 else 1):
    for f in sorted(root.glob('*.json')):
        dest=cache/(f.stem+'.npz')
        if dest.exists() and dest.stat().st_mtime>=f.stat().st_mtime:continue
        titles=list(dict.fromkeys(' '.join(t.split())[:240] for t in json.loads(f.read_text()) if t and len(key(t))>=12))
        if titles:
            np.savez(dest,t=titles,x=encode(titles).astype('float32'))
            print(f.name,len(titles),flush=True)
    if len(sys.argv)>2:time.sleep(5)
