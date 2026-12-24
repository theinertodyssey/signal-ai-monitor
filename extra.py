import sys,runpy,time
from pathlib import Path
import json
from collect import fetch,parse
root=Path(sys.argv[1])
for cat in ['IR','NE','SD','SE','SI','CG','DB','MM','DL','GL','PF']:
    dest=root/('archive'+cat+'.json')
    if dest.exists():continue
    url='https://export.arxiv.org/api/query?search_query=cat:cs.'+cat+'&max_results=1000'
    try:
        titles=[t for _,t,*_ in parse(url,fetch(url,timeout=15))]
        dest.write_text(json.dumps(titles))
        print(cat,len(titles),flush=True)
    except Exception as e:print(str(e),flush=True)
    time.sleep(6)
