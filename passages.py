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
    for i,n,label in item['evidence']:
        i=int(i)
        if isinstance(n,str) and n.isdecimal():n=int(n)
        if type(n)==int:
            if i not in table or not 1<=n<=len(table[i]):raise ValueError('Invalid passage')
            n=table[i][n-1]
        if not isinstance(n,str):raise ValueError('Invalid evidence')
        refs.append([i,n,label])
    item['evidence']=refs
