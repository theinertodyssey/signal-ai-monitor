import os, json, time, datetime
from collect import fetch
commands={'start':'Open the menu','latest':'Latest significant developments','today':'Today in UTC','week':'Past seven days','search':'Search the archive, e.g. /search BSD','day':'Find a date, e.g. /day 2026-12-21','read':'Full assessment and sources, e.g. /read 1','safety':'Safety and unexpected behavior','science':'Scientific and mathematical developments','status':'Feed health, model errors and backlog','website':'Open the dashboard','help':'How to use Signal'}
def api(method,**data):
    result=json.loads(fetch('https://api.telegram.org/bot'+os.environ['TELEGRAM_TOKEN']+'/'+method,data))
    if not result.get('ok'):raise RuntimeError('Telegram request failed')
    return result['result']

def authorized(m):
    owner=os.getenv('TELEGRAM_CHAT_ID')
    return bool(owner and m.get('chat',{}).get('type')=='private' and str(m['chat']['id'])==owner and str(m.get('from',{}).get('id'))==owner)

def answer(c,text,site):
    cmd,_,arg=text.strip().partition(' ')
    cmd=cmd.split('@')[0].lower().lstrip('/')
    arg=arg.strip()
    if cmd in ('start','help','menu'):
        return 'Signal · AI intelligence\n\n/latest for the newest reviewed events\n/read 1 for evidence and limits\n/search Opus for a topic\n/day 2026-12-21 for a date\n/status for the latest scan and any failures\n\n'+site
    if cmd=='status':
        from cloud import status
        return status(c)
    if cmd=='website':return site
    if cmd=='read':
        r=c.execute("select analysis from items where id=? and state='included'",(arg,)).fetchone()
        if not r:return 'Choose a number from /latest or /search.'
        a=json.loads(r[0])
        return '\n\n'.join([a['headline'],a['what'],a['matters'],'Limits · '+a['limits']]+[x['source']+' · '+x['label']+'\n'+x['url'] for x in a['refs']])[:3800]
    where='1'
    params=[]
    if cmd in ('day','today'):
        try:day=datetime.date.fromisoformat(arg) if cmd=='day' else datetime.datetime.now(datetime.timezone.utc).date()
        except ValueError:return 'Use /day YYYY-MM-DD'
        where="date(coalesce(nullif(published,0),seen),'unixepoch')=?"
        params=[day.isoformat()]
    elif cmd=='week':
        where='coalesce(nullif(published,0),seen)>=?'
        params=[time.time()-604800]
    elif cmd=='science':where="topic='Science'"
    elif cmd=='safety':where="topic in ('Safety','Unexpected')"
    elif cmd!='latest':
        q=arg if cmd=='search' else text.strip()
        if not q:return 'Try /search BSD or /search Opus'
        where="instr(lower(analysis||title),lower(?))"
        params=[q[:200]]
    rows=c.execute("select id,analysis,coalesce(nullif(published,0),seen) as t from items where state='included' and "+where+" order by t desc,id desc limit 10",params).fetchall()
    if not rows:return 'No matching published events. Check /status for coverage.'
    return '\n\n'.join(time.strftime('%d %b %Y',time.gmtime(r['t']))+' · /read_'+str(r['id'])+'\n'+json.loads(r['analysis'])['headline'] for r in rows)[:3800]

def handle(c,m,site):
    if not authorized(m):return
    text=m.get('text','/help').replace('/read_','/read ',1)
    markup={'keyboard':[['/latest','/today','/week'],['/science','/safety','/search'],['/status','/website','/help']],'resize_keyboard':True}
    api('sendMessage',chat_id=m['chat']['id'],text=answer(c,text,site),reply_markup=markup,link_preview_options={'is_disabled':True})
