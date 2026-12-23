"""Pair a dedicated Telegram bot without putting credentials on the command line."""
import getpass,json,os,secrets,sys,time,urllib.request,urllib.parse
from pathlib import Path

def pair():
    if not sys.stdin.isatty():
        raise SystemExit('Run from an interactive terminal.')
    token=getpass.getpass('New BotFather token (hidden): ').strip()
    def api(method,**args):
        url='https://api.telegram.org/bot'+token+'/'+method
        with urllib.request.urlopen(url,urllib.parse.urlencode(args).encode(),timeout=25) as r:
            return json.load(r)['result']
    name=api('getMe')['username']
    if api('getWebhookInfo')['url']:
        raise SystemExit('This bot has a webhook. Use a dedicated bot for Signal.')
    code=secrets.token_hex(12)
    print('Open this private link and tap Start within three minutes:')
    print('https://t.me/'+name+'?start='+code,flush=True)
    end=time.monotonic()+180
    while time.monotonic()<end:
        for u in api('getUpdates',timeout=10,limit=100):
            m=u.get('message',{})
            chat=m.get('chat',{})
            if chat.get('type')=='private' and m.get('text')=='/start '+code and chat.get('id')==m.get('from',{}).get('id'):
                path=Path(os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'signal-private'
                path.mkdir(mode=0o700,parents=True,exist_ok=True)
                import tempfile
                with tempfile.NamedTemporaryFile(mode='w',dir=path,delete=False) as f:
                    json.dump({'TELEGRAM_TOKEN':token,'TELEGRAM_CHAT_ID':str(chat['id'])},f)
                os.replace(f.name,path/'telegram.json')
                print('Private chat paired. Signal will pick it up automatically on first pairing. Restart after replacing credentials.')
                return
        time.sleep(2)
    raise SystemExit('Pairing expired. Retry with a dedicated bot.')
if __name__=='__main__':
    try:pair()
    except Exception as exc:raise SystemExit('Pairing failed. Check token, connectivity and bot availability. '+type(exc).__name__) from None
