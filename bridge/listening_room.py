"""Single-user, loopback-only drop-in for a running Earshot guest. No cloud access."""
import argparse
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import webbrowser

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
BUSY = threading.Lock()
RATE = 16000

class Room(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    def do_GET(self):
        if self.headers.get('Host') != self.server.authority:
            return self.send_error(403)
        if self.path in ('/', '/index.html', '/lab.html'):
            page = 'lab.html' if self.path == '/lab.html' else 'index.html'
            html = (ROOT/'site'/page).read_text()
            if page == 'index.html':
                html = html.replace('</body>', '<script src="listen/local.js"></script></body>')
            data = html.replace('href="../','href="https://github.com/VasuBansal7576/earshot/blob/main/').encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def do_POST(self):
        if (self.path != '/process' or self.headers.get('Host') != self.server.authority
            or self.headers.get('Origin') != 'http://'+self.server.authority
            or self.headers.get('Content-Type') != 'application/octet-stream'):
            return self.send_error(403)
        try:
            size = int(self.headers.get('Content-Length','0'))
        except ValueError:
            return self.send_error(400)
        if size%768 or not 768*80 <= size <= 8*RATE*12:
            return self.send_error(400)
        self.connection.settimeout(8)
        data = self.rfile.read(size)
        samples = np.frombuffer(data, dtype='<f4')
        if len(data)!=size or not np.isfinite(samples).all() or np.max(abs(samples))>1:
            return self.send_error(400)
        if not BUSY.acquire(blocking=False):
            return self.send_error(409)
        try:
            with tempfile.TemporaryDirectory(prefix='earshot-') as temp:
                d=Path(temp)
                sf.write(d/'source.wav',samples.reshape(-1,2),RATE,subtype='FLOAT')
                subprocess.run([sys.executable, str(ROOT/'bridge/earshot_world.py'), '--no-play',
                                '--wav', str(d/'source.wav'), '--capture', temp,
                                '--seconds', str((size//768-.01)*.006)], timeout=24,
                               check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                result = json.loads((d/'summary.json').read_text())
                guest = result['guest']
                if (guest.get('engine')!='onnxruntime' or guest.get('pipeline')!='core_real'
                    or result['seq_errors'] or result['received']!=size//768):
                    return self.send_error(503)
                y,rate = sf.read(d/'out.wav',dtype='float32')
                if rate!=RATE or y.shape!=(size//8,2) or not np.all(np.isfinite(y)):
                    return self.send_error(502)
                output = y.astype('<f4').tobytes()
                self.send_response(200)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Length',str(len(output)))
                self.send_header('X-Blocks',str(result['received']))
                self.send_header('X-Zero',str(result['silent_blocks']))
                self.send_header('X-Profile',str(guest.get('profile','unknown')))
                self.end_headers()
                self.wfile.write(output)
        except (OSError, subprocess.SubprocessError, KeyError, ValueError):
            self.send_error(503)
        finally:
            BUSY.release()

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--no-open',action='store_true')
    args=parser.parse_args()
    with ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Room,directory=str(ROOT/'site'))) as server:
        server.authority='127.0.0.1:'+str(server.server_port)
        url='http://'+server.authority+'/'
        print('Earshot local room',url,'· Ctrl+C to close',flush=True)
        if not args.no_open:
            webbrowser.open(url+'#try')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
