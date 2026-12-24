"""Collect public title metadata only. No full text, accounts, or runtime state."""
import json,time,sys
from pathlib import Path
from urllib.parse import quote
from collect import fetch,parse,clean
root=Path(sys.argv[1])
root.mkdir(exist_ok=True,parents=True)
def collect(name,url,kind):
    path=root/(name+'.json')
    if path.exists():return
    try:
        b=fetch(url,timeout=25)
        if kind=='arxiv':titles=[t for _,t,*_ in parse(url,b)]
        elif kind=='cross':titles=[clean(x['title'][0]) for x in json.loads(b)['message']['items'] if x.get('title')]
        else:titles=[x['title'] for x in json.loads(b)['data'] if x.get('title')]
        path.write_text(json.dumps(titles))
        print(name,len(titles),flush=True)
    except Exception as e:print(name,str(e)[:70],flush=True)
topics=['AI agents','AI safety','large language models','artificial intelligence','AI alignment','machine learning','scientific discovery','AI benchmark','foundation models','AI governance','AI hardware','autonomous agents','artificial general intelligence','open weight models','language model reasoning','frontier AI']
for i,q in enumerate(topics):
    collect('s'+str(i),'https://api.semanticscholar.org/graph/v1/paper/search/bulk?query='+quote(q)+'&fields=title','s')
    collect('c'+str(i),'https://api.crossref.org/works?query.title='+quote(q)+'&rows=1000&select=title,DOI','cross')
    if i<8:collect('a'+str(i),'https://export.arxiv.org/api/query?search_query=cat:cs.'+['AI','CL','LG','CV','MA','RO','HC','CY'][i]+'&max_results=1000','arxiv')
    time.sleep(3)
