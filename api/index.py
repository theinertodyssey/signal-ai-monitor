from http.server import BaseHTTPRequestHandler
import os,sys,json,secrets
from urllib.parse import parse_qs,urlsplit
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import cloud,app,bot
class handler(BaseHTTPRequestHandler):
    def reply(self,body,code=200):
        data=body.encode()
        self.send_response(code)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        try:
            try:c=cloud.load('published')
            except Exception:
                c=cloud.collect.db()
                with c:cloud.backfill(c)
                self.reply(app.render(c,parse_qs(urlsplit(self.path).query),public=True).replace('<header>','<p>Live sync unavailable. Showing reviewed history.</p><header>'))
                return
            html=app.render(c,parse_qs(urlsplit(self.path).query),public=True)
            try:coverage=c.execute('select * from coverage').fetchone()
            except cloud.sqlite3.OperationalError:coverage=None
            if coverage:
                label='Last scan '+app.date(coverage['checked'])+' UTC'
                if cloud.time.time()-coverage['checked']>7200:label+=' · Delayed scan'
                if coverage['error']:label+=' · Review incomplete'
                if 'waiting' in coverage.keys() and 'System' in parse_qs(urlsplit(self.path).query).get('view',[]):
                    label+=f" · {coverage['waiting']} leads in queue · {coverage['held']} held for evidence"
                    if coverage['failed']:label+=f" · {coverage['failed']} unavailable feeds"
                html=html.replace('<h1>',f'<div class="status">{label}</div><h1>',1)
            else:html=html.replace('<header>','<p>Live coverage unavailable. Showing reviewed history.</p><header>')
            self.reply(html)
        except ValueError:self.reply('Invalid date or page',400)
    def do_POST(self):
        key=os.getenv('SIGNAL_SECRET')
        if not key or not secrets.compare_digest(key,self.headers.get('X-Telegram-Bot-Api-Secret-Token','')):return self.reply('Forbidden',403)
        n=int(self.headers.get('Content-Length',0))
        if not 0<n<65536:return self.reply('Invalid request',400)
        msg=json.loads(self.rfile.read(n)).get('message',{})
        if bot.authorized(msg):
            try:
                c=cloud.load('monitor')
                bot.handle(c,msg,'https://'+os.environ['VERCEL_PROJECT_PRODUCTION_URL'])
            except Exception as e:
                print('Telegram processing failed',type(e).__name__)
                return self.reply('Retry',503)
        self.reply('OK')
