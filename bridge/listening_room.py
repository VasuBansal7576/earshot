"""Single-user, loopback-only drop-in for a running Earshot guest. No cloud access."""
import argparse
import functools
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import struct
import re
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
# Keep evidence links on the same checkout, including unpublished test runs.
DOCS = {'/'+p: ROOT/p for p in ('CREDITS.md','LIMITS.md','docs/CODELAB.md','world/ASSETS.md',
    'qnx/HASPI_CAPTURE_REPORT.md','qnx/REPORT.md','qnx/evidence/shipping/summary.json',
    'docs/evidence/handoff.csv','docs/evidence/scores.csv','docs/evidence/summary.json')}
def evidence_path(url):
    if url in DOCS:return DOCS[url]
    if re.fullmatch(r'/docs/evidence/(?:full|revision/soak)/[A-Za-z0-9_-]+\.(md|csv|json|jsonl|log)',url):
        path=ROOT/url[1:]
        if path.is_file() and not path.is_symlink():return path
    return None

class Room(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('X-Content-Type-Options', 'nosniff')
        super().end_headers()

    def do_GET(self):
        if self.headers.get('Host') != self.server.authority:
            return self.send_error(403)
        route=self.path.partition('?')[0]
        path=evidence_path(route)
        if path is not None:
            if not path.is_file():return self.send_error(404)
            data=path.read_bytes()
            self.send_response(200)
            mime='application/json' if path.suffix=='.json' else 'text/plain'
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if route in ('/', '/index.html', '/lab.html', '/studio.html', '/trace.html'):
            page = route[1:] or 'index.html'
            html = (ROOT/'site'/page).read_text()
            if page=='studio.html':
                html=html.replace('<body>','<body data-local="1">')
            if page == 'index.html':
                html = html.replace('</body>', '<script src="listen/local.js"></script></body>')
            data = html.encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()

    def do_POST(self):
        if (self.path not in ('/process','/focus','/studio') or self.headers.get('Host') != self.server.authority
            or self.headers.get('Origin') != 'http://'+self.server.authority
            or self.headers.get('Content-Type') != 'application/octet-stream'):
            return self.send_error(403)
        try:
            size = int(self.headers.get('Content-Length','0'))
        except ValueError:
            return self.send_error(400)
        focus=self.path=='/focus'
        if (focus and not 12<size<=12+RATE*4*(24+5+24)) or (not focus and (size%768 or not 768*80 <= size <= 8*RATE*12)):
            return self.send_error(400)
        self.connection.settimeout(8)
        data = self.rfile.read(size)
        if len(data)!=size or size%4:return self.send_error(400)
        if focus:
            frames,ref_len,turn_len=struct.unpack_from('<III',data)
            if (frames%96 or not RATE*1.5<=frames<=RATE*12 or not RATE*2<=ref_len<=RATE*5
                or turn_len>RATE*24 or size!=12+4*(frames*2+ref_len+turn_len)):
                return self.send_error(400)
            data=data[12:];size-=12
        samples = np.frombuffer(data, dtype='<f4')
        if len(data)!=size or not np.isfinite(samples).all() or np.max(abs(samples))>1:
            return self.send_error(400)
        if not BUSY.acquire(blocking=False):
            return self.send_error(409)
        try:
            if self.path=='/studio':
                from studio import estimate
                output=estimate(samples.reshape(-1,2)).astype('<f4').tobytes()
                self.send_response(200)
                self.send_header('Content-Type','application/octet-stream')
                self.send_header('Content-Length',str(len(output)))
                self.end_headers()
                self.wfile.write(output)
                return
            with tempfile.TemporaryDirectory(prefix='earshot-') as temp:
                d=Path(temp)
                extra=[]
                if focus:
                    size=frames*8
                    room=samples[:frames*2]
                    enrollment=samples[frames*2:frames*2+ref_len]
                    sf.write(d/'speaker.wav',enrollment,RATE,subtype='FLOAT')
                    sf.write(d/'room.wav',room.reshape(-1,2),RATE,subtype='FLOAT')
                    cmd=[ROOT/'models/.venv/bin/python',ROOT/'models/voice.py',d/'room.wav',d/'speaker.wav',d/'focus.wav']
                    if turn_len:
                        sf.write(d/'turns.wav',samples[-turn_len:],RATE,subtype='FLOAT')
                        cmd.extend(['--exchange',d/'turns.wav'])
                    job=subprocess.run(cmd,capture_output=True,timeout=60)
                    if job.returncode==3:return self.send_error(422)
                    job.check_returncode()
                    extra=['--focus',str(d/'focus.wav')]
                    samples=room
                sf.write(d/'source.wav',samples.reshape(-1,2),RATE,subtype='FLOAT')
                subprocess.run([sys.executable, str(ROOT/'bridge/earshot_world.py'), '--no-play',
                                '--wav', str(d/'source.wav'), '--capture', temp,
                                '--seconds', str((size//768-.01)*.006),*extra], timeout=24,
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
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
