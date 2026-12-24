import json
from collect import clean,stamp

def entries(name,b):
    data=json.loads(b)
    if name=='HF trending':
        for r in data:yield 'https://huggingface.co/'+r['id'],r['id'],'',stamp(r['createdAt'])
    elif name=='HF papers':
        for r in data:
            p=r['paper']
            yield 'https://arxiv.org/abs/'+p['id'],p['title'],p.get('summary',''),stamp(p['publishedAt'])
    elif name=='Federal Register':
        for r in data['results']:yield r['html_url'],r['title'],r.get('abstract') or '',stamp(r['publication_date'])
    elif name=='OpenAlex':
        for r in data['results']:yield r.get('doi') or r['id'],r.get('title'),' '.join(r.get('keywords') and [k['display_name'] for k in r['keywords']] or []),stamp(r.get('publication_date') or '')
    else:
        for r in data['message']['items']:
            date=r.get('published',{}).get('date-parts',[[]])[0]
            if len(date)==3 and r.get('title'):yield r['URL'],clean(r['title'][0]),clean(r.get('abstract','')),stamp('%04d-%02d-%02d'%tuple(date))
