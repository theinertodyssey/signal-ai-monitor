from http.server import BaseHTTPRequestHandler
import sys,os,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from vercel.queue.sync import subscribe,accept_and_handle
import cloud

@subscribe(topic='signal-scan',consumer_group='api/worker.py',max_concurrency=1)
def consume(payload):
    cloud.run()

class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        key=os.getenv('SIGNAL_SECRET')
        if key and secrets.compare_digest('Bearer '+key,self.headers.get('Authorization','')):
            body=cloud.run().encode()
        elif self.headers.get('ce-type'):
            # Queue redelivery notifications can be header-only.
            size=int(self.headers.get('Content-Length') or 0)
            if not 0<=size<=1048576:return self.send_error(413)
            accept_and_handle(self.rfile.read(size),dict(self.headers),lease_duration=260)
            body=b'OK'
        else:return self.send_error(403)
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)
