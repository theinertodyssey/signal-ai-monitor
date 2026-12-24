"""Treat domain ownership as necessary but insufficient evidence of independence."""
import re
from urllib.parse import urlsplit
owners={'deepmind.google':'Google','ai.google':'Google','research.google':'Google','openai.com':'OpenAI','anthropic.com':'Anthropic','meta.com':'Meta','mistral.ai':'Mistral','x.ai':'xAI','microsoft.com':'Microsoft','metr.org':'METR','aisi.gov.uk':'UK AISI','arcprize.org':'ARC Prize','apolloresearch.ai':'Apollo','redwoodresearch.org':'Redwood','artificialanalysis.ai':'Artificial Analysis','claymath.org':'CMI'}
def owner(url):
    h=urlsplit(url).hostname or ''
    return next((org for domain,org in owners.items() if h==domain or h.endswith('.'+domain)),None)

def corroborated(refs):
    for x in refs:
        if x['label']!='independently verified':continue
        if not owner(x['url']) or x['kind']!='evaluator':return False
        if not re.search(r'\bwe (?:independently )?(?:tested|measured|evaluated|reproduced|replicated|ran|verified)\b',x['quote'],re.I):return False
        if not any(owner(y['url']) and owner(y['url'])!=owner(x['url']) and y['source']!=x['source']
            and y['label'] in ('company-reported','preliminary','demonstration','peer-reviewed')
            and y['quote'].casefold()!=x['quote'].casefold() for y in refs):return False
    return any(x['label']=='independently verified' for x in refs)

def matched(refs,claim):
    """Fail closed. One quantified result with matching subject, test and protocol."""
    if not isinstance(claim,dict) or not corroborated(refs):return False
    keys=('subject','test','protocol','result')
    if any(not isinstance(claim.get(k),str) for k in keys):return False
    parts=[claim[k].strip().casefold() for k in keys]
    if len(set(parts))!=4 or min(map(len,parts[:3]))<4 or not re.search(r'\d',parts[0]):return False
    if not re.fullmatch(r'\d+(?:\.\d+)?(?:%| points| hours| tasks| seconds)',parts[3]):return False
    def supports(r):
        quote=r['quote'].casefold()
        if re.search(r'\b(not|never|failed|unable|couldn.t|according to|vendor.reported|provided by|jointly|funded by|didn.t|without reproducing)\b',quote):return False
        return all(re.search(r'(?<!\w)'+re.escape(v)+r'(?!\w)',quote) for v in parts)
    checks=[r for r in refs if r['label']=='independently verified']
    return all(supports(x) and any(y['label'] in ('company-reported','preliminary','demonstration','peer-reviewed') and owner(y['url']) and owner(y['url'])!=owner(x['url']) and supports(y) for y in refs) for x in checks)
