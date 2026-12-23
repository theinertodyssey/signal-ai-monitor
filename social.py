"""Extract outbound discussion links and surrounding editorial context from a public RSS digest."""
from html.parser import HTMLParser
from urllib.parse import urlsplit
import re

class DiscussionLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows=[]
        self.reset_block()
    def reset_block(self):
        self.words=[]
        self.links=[]
        self.current=None
    def flush(self):
        context=' '.join(' '.join(self.words).split())
        for url,platform,author,parts in self.links:
            label=' '.join(' '.join(parts).split())
            pos=context.find(label)
            start=max(context.rfind('. ',0,pos)+2 if '. ' in context[:pos] else 0,0)
            if pos-start>240:start=context.find(' ',pos-160,pos)+1
            excerpt=('… ' if start else '')+context[start:start+540]+('…' if len(context)>start+540 else '')
            if len(label)<45:label=excerpt[:160].rsplit(' ',1)[0]+'…' if len(excerpt)>160 else excerpt
            if label:self.rows.append((url,platform,author,label,excerpt))
        self.reset_block()
    def handle_starttag(self,t,attrs):
        if t in ('p','li','h2','h3','h4'):self.flush()
        if t!='a':return
        u=urlsplit(dict(attrs).get('href') or '')
        if u.scheme!='https':return
        if u.hostname in ('www.reddit.com','reddit.com','old.reddit.com'):
            m=re.match(r'/r/(\w+)/comments/(\w+)',u.path)
            if not m:return
            item=('https://www.reddit.com/r/'+m[1]+'/comments/'+m[2]+'/','Reddit','r/'+m[1],[])
        elif u.hostname in ('x.com','twitter.com','www.x.com'):
            m=re.match(r'/(\w+)/status/(\d+)',u.path)
            if not m:return
            item=('https://x.com/'+m[1]+'/status/'+m[2],'X','@'+m[1],[])
        else:return
        self.links.append(item)
        self.current=item[-1]
    def handle_data(self,s):
        self.words.append(s)
        if self.current is not None:self.current.append(s)
    def handle_endtag(self,t):
        if t=='a':self.current=None
        if t in ('p','li','h2','h3','h4'):self.flush()
