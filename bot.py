import os, json, time, datetime
from collect import fetch
commands={'start':'Open the menu','latest':'Latest significant developments','today':'Today in UTC','week':'Past seven days','search':'Search the archive, e.g. /search BSD','day':'Find a date, e.g. /day 2026-12-21','read':'Full assessment and sources, e.g. /read 1','safety':'Safety and unexpected behavior','science':'Scientific and mathematical developments','status':'Feed health, model errors and backlog','website':'Open the dashboard','help':'How to use Signal'}
commands.update(brief='Latest daily briefing',weekly='Latest weekly analysis',why='Check a decision, e.g. /why Opus',sources='See failed sources and last checks')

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
        return 'Signal · AI intelligence\n\n/latest for the newest reviewed events\n/read 1 for evidence and limits\n/search Opus for a topic\n/day 2026-12-21 for a date\n/brief and /weekly for saved reports\n/why Opus for review decisions\n/status for the latest scan and any failures\n/feedback 1 to rate or track an event\n/history 1 for assessment history\n\n'+site
    if cmd in ('brief','weekly'):
        prefix='Daily' if cmd=='brief' else 'Weekly'
        row=c.execute("select body from reports where id like ? order by created desc limit 1",(prefix+'%',)).fetchone()
        return row[0] if row else 'No saved '+prefix.lower()+' briefing yet. Use /status to check coverage.'
    if cmd=='why':
        if not arg:return 'Use /why followed by a title or topic, for example /why Opus.'
        rows=c.execute("select title,state,reason,analysis from items where instr(lower(title||' '||coalesce(analysis,'')),lower(?)) order by state='included' desc,coalesce(nullif(published,0),seen) desc limit 4",(arg.lower()[:120],)).fetchall()
        def decision(r):
            a=json.loads(r['analysis']) if r['state']=='included' else {}
            return r['state'].upper()+' · '+a.get('headline',r['title'])[:130]+'\n'+a.get('matters',r['reason'])[:300]
        return '\n\n'.join(map(decision,rows)) or 'No matching record in retained coverage.'
    if cmd=='history' and arg.isdigit() and len(arg)<13:
        import feedback
        feedback.schema(c)
        rows=c.execute("select at,state,summary from claim_log where url=(select url from items where id=?) order by at desc limit 8",(int(arg),))
        return '\n'.join(time.strftime('%d %b %H:%M UTC',time.gmtime(at))+' · '+state+' · '+summary[:180] for at,state,summary in rows) or 'No v3 assessments recorded for this event.'
    if cmd=='sources':
        rows=c.execute("select name,error,ok from health order by error!='' desc,name").fetchall()
        return 'Last successful check · UTC\n'+'\n'.join(('Failed · ' if x['error'] else '')+x['name']+' · '+(time.strftime('%d %b %H:%M',time.gmtime(x['ok'])) if x['ok'] else 'never') for x in rows)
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
    def line(r):
        a=json.loads(r['analysis'])
        when=time.strftime('%d %b %Y' if a.get('date_only') else '%d %b %Y %H:%M UTC',time.gmtime(r['t']))
        return when+' · /read_'+str(r['id'])+' · /feedback_'+str(r['id'])+'\n'+a['headline']
    return '\n\n'.join(map(line,rows))

def handle(c,m,site):
    if not authorized(m):return
    text=m.get('text','/help').replace('/read_','/read ',1)
    import feedback,re
    text=re.sub(r'^/([a-z]+)_(\d+)$',r'/\1 \2',text)
    markup={'keyboard':[['/latest','/today','/week'],['/science','/safety','/search'],['/brief','/weekly','/why'],['/sources','/status','/website']],'resize_keyboard':True}
    response=feedback.answer(c,text,m.get('message_id')) or answer(c,text,site)
    for i in range(0,len(response),1900):
        if i:time.sleep(1)
        api('sendMessage',chat_id=m['chat']['id'],text=response[i:i+1900],reply_markup=markup,link_preview_options={'is_disabled':True})
