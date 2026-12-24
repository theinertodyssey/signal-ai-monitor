"""A citation is a pointer into one source, never free-form generated prose."""
import re
def spans(body):
    out=[]
    for block in body.split('[…]'):
        for sentence in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9“])',block.strip()):
            while len(sentence)>220:
                end=sentence.rfind(' ',100,211)
                if end<0:end=210
                out.append(sentence[:end])
                sentence=sentence[end:].strip()
            if len(sentence)>=35:out.append(sentence)
    return out

def prepare(docs):
    table={}
    data=[]
    for i,d in docs.items():
        table[i]=spans(d['text'])
        data.append({**{k:v for k,v in d.items() if k not in ('text','url')},'passages':dict(enumerate(table[i],1))})
    return data,table

def resolve(item,table):
    if item.get('decision')!='include':return
    refs=[]
    for entry in item['evidence']:
        if isinstance(entry,dict):i,n,label=entry['record_id'],entry['passage_number'],entry['label']
        else:i,n,label=entry
        i=int(i)
        if isinstance(n,str) and n.isdecimal():n=int(n)
        if type(n)==int:
            if i not in table or not 1<=n<=len(table[i]):raise ValueError('Invalid passage')
            n=table[i][n-1]
        if not isinstance(n,str):raise ValueError('Invalid evidence')
        refs.append([i,n,label])
    item['evidence']=refs

def evidence(summary,article):
    """Keep the opening context, measured observations and explicit caveats separate."""
    summary=' '.join(summary.split())
    article=' '.join(article.split())
    if not article:return summary[:1400]
    intro=summary[:350] if summary and not article.startswith(summary[:180]) else ''
    start=article[:max(480,850-len(intro))]
    chunks=[s for s in spans(article[:90000]) if s not in start and s not in intro]
    def value(s):
        score=3*bool(re.search(r'\d+(?:\.\d+)?(?:%| times| out of| hours| days|x\b| tasks| trials)',s,re.I))
        score+=2*bool(re.search(r'\b(?:found|achieved|measured|observed|compared|demonstrated|reduced|improved|increased|solved|discovered|unexpectedly)\b',s,re.I))
        return score
    limits=next((s for s in chunks if re.search(r'\b(?:limitation|limitations|however|not yet|cannot|did not|only tested|uncertain|remains unclear|does not|early assessment)\b',s,re.I)),None)
    chosen=[s for s in sorted(chunks,key=value,reverse=True) if value(s) and s!=limits][:2]
    if limits:chosen.append(limits)
    if not chosen:start=article[:1380-len(intro)]
    return ' […] '.join(x for x in [intro,start,*chosen] if x)[:1400]
