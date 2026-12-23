from urllib.error import HTTPError
import html, os, re, secrets, time, threading, json, tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlencode
from urllib.request import urlopen

nonce=secrets.token_urlsafe(32)
lock=threading.Lock()
pending={}

def api(token,method,**args):
    with urlopen('https://api.telegram.org/bot'+token+'/'+method,urlencode(args).encode(),timeout=12) as response:
        return json.load(response)['result']

def connect(form):
    global pending
    if not secrets.compare_digest(form.get('nonce',''),nonce):raise ValueError()
    if 'token' in form:
        token=form['token'].strip()
        if not re.fullmatch(r'[0-9]+:[A-Za-z0-9_-]{25,80}',token):raise ValueError()
        name=api(token,'getMe')['username']
        if not re.fullmatch('[A-Za-z0-9_]+',name) or api(token,'getWebhookInfo')['url']:raise ValueError()
        code=secrets.token_hex(16)
        pending={'code':code,'token':token,'name':name,'until':time.monotonic()+900,'status':'Waiting for your private Start message.'}
        threading.Thread(target=watch,args=(code,),daemon=True).start()
        return waiting()
    code=form.get('code')
    if not code or pending.get('code')!=code:raise ValueError()
    token=pending['token']
    updates=api(token,'getUpdates',timeout=0,limit=100)
    return verify(code,token,updates)

def verify(code,token,updates):
    for u in updates:
        m=u.get('message',{})
        chat=m.get('chat',{})
        if chat.get('type')=='private' and m.get('text')=='/start '+code and chat.get('id')==m.get('from',{}).get('id'):
            path=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'signal-private'
            path.mkdir(mode=0o700,parents=True,exist_ok=True)
            cfg=dict(TELEGRAM_TOKEN=token,TELEGRAM_CHAT_ID=str(chat['id']))
            with tempfile.NamedTemporaryFile(mode='w',dir=path,delete=False) as f:json.dump(cfg,f)
            os.replace(f.name,path/'telegram.json')
            os.environ.update(cfg)
            pending.clear()
            return 'Connected. Future reports and qualifying alerts will arrive in your private chat.'
        if chat.get('type')=='private' and m.get('text')=='/start':
            pending['status']='A plain Start was received. Send the exact command below to verify your chat.'
    if len(updates)==100:pending['status']='The bot has a full update queue. Use a dedicated bot.'
    return waiting()

def waiting():
    code=pending['code']
    name=pending['name']
    return f"""
    <p><b>Connecting to @{name}</b> · This page updates automatically.</p>
    <p>{pending['status']}</p>
    <a href="https://t.me/{name}?start={code}" rel="noreferrer" target="_blank">Open @{name} and tap Start ↗</a>
    <p>If you already tapped Start, copy this entire line into the private bot chat.</p>
    <code style="display:block;overflow-wrap:anywhere;background:white;padding:12px;user-select:all">/start {code}</code>
    <p>Keep this code private. It expires in 15 minutes.</p>"""

def watch(code):
    while True:
        with lock:
            if pending.get('code')!=code:return
            if time.monotonic()>pending['until']:
                pending.clear()
                return
            token=pending['token']
        try:
            updates=api(token,'getUpdates',timeout=0,limit=100)
            with lock:
                if pending.get('code')!=code:return
                verify(code,token,updates)
                if not pending:return
        except Exception as e:
            with lock:
                if pending.get('code')!=code:return
                pending['status']={409:'Another program is polling this bot. Stop that program or use a dedicated bot.',401:'Telegram rejected the token.',429:'Telegram rate limit reached. Retrying shortly.'}.get(getattr(e,'code',0),'Could not verify the message. Retrying automatically.')
            time.sleep(15)
        time.sleep(4)

def serve(h,connected):
    host='127.0.0.1:'+str(h.server.server_port)
    if h.headers.get('Host')!=host:return h.send_error(403)
    content='<p>Starting the bot alone does not connect Signal. Enter the token from <a href="https://t.me/BotFather" target="_blank" rel="noreferrer">@BotFather</a> for a dedicated bot. Signal saves it locally after verification.</p><input type=password name=token required autocomplete=off placeholder="New bot token"><button>Connect Telegram</button>'
    if connected():content='<p><b>Connected to Telegram</b> · Private chat verified.</p><a href="/">Return to dashboard</a>'
    elif h.command=='GET' and pending and ('signal_pair='+pending.get('code','!')) in h.headers.get('Cookie','').split('; '):
        with lock:
            if pending:content=waiting()
    elif h.command=='POST':
        if h.headers.get('Origin')!='http://'+host and not (h.headers.get('Origin') in (None,'null') and h.headers.get('Sec-Fetch-Site')=='same-origin'):return h.send_error(403)
        try:
            n=int(h.headers['Content-Length'])
            if not 0<n<2048:raise ValueError()
            form={k:v[0] for k,v in parse_qs(h.rfile.read(n).decode()).items()}
            with lock:
                if connected():raise ValueError()
                content=connect(form)
        except Exception as e:
            content={401:'Telegram rejected this bot token.',404:'Telegram could not find this bot.',429:'Telegram is rate limiting requests. Please wait a minute.'}.get(getattr(e,'code',0),'Setup expired, token format invalid or bot already has a webhook.' if isinstance(e,ValueError) else 'Signal could not reach Telegram.')+' <a href="/telegram">Try again</a>'
    b=f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Signal · Telegram</title>
    <style>body{{margin:10vh auto;max-width:560px;padding:20px;background:#f4f5f1;color:#172e2b;font:17px/1.6 system-ui}}a{{color:#116450}}input,button{{padding:14px;font:inherit;border-radius:6px;border:1px solid #abc;margin:6px 0;width:100%;box-sizing:border-box}}button{{background:#154c40;color:white;cursor:pointer}}</style>
    <a href="/">← Signal</a><h1>Telegram notifications</h1><form method=post action="/telegram"><input type=hidden name=nonce value="{nonce}">{content}</form>""".encode()
    h.send_response(200)
    if "Open @" in content:h.send_header("Refresh","5; url=/telegram")
    if h.command=='POST' and 'Open @' in content and pending:
        h.send_header('Set-Cookie','signal_pair='+pending['code']+'; HttpOnly; SameSite=Strict; Path=/telegram; Max-Age=900')
    for k,v in [('Content-Type','text/html; charset=utf-8'),('Cache-Control','no-store'),('Referrer-Policy','same-origin'),('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"),('Content-Length',str(len(b)))]:h.send_header(k,v)
    h.end_headers()
    h.wfile.write(b)
