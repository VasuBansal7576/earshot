#!/usr/bin/env python3
"""Exercise the real controller, including ranges; does not inject faults."""
import importlib.util,json,socket,urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('phone_ws',ROOT/'phone/test_ws.py');ws=importlib.util.module_from_spec(spec);spec.loader.exec_module(ws)
with urllib.request.urlopen('http://127.0.0.1:7001/',timeout=3) as r:
    html=r.read().decode();assert '<title>Earshot</title>' in html;assert 'QNX live | AI:' in html
    print('HTTP 200 real QNX controller, runtime build banner present')
s=ws.ws_connect('127.0.0.1',7001);print('RFC6455 SHA-1 handshake verified')
tests=[({'t':'set','g_voice_db':9},'g_voice_db',9),({'t':'set','g_rest_db':-12},'g_rest_db',-12),({'t':'preset','name':'focus'},'preset','focus'),({'t':'fit','profile':'moderate'},'profile','moderate'),({'t':'empathy','mode':'loss'},'empathy','loss'),({'t':'preset','name':'cafe'},'preset','cafe'),({'t':'fit','profile':'normal'},'profile','normal'),({'t':'empathy','mode':'normal'},'empathy','normal')]
for cmd,key,value in tests:
    ws.ws_send_text(s,json.dumps(cmd));m,_=ws.wait_for(s,lambda m:m.get('t')=='stats' and m.get(key)==value)
    print('ACK',json.dumps(cmd),key,m[key])
ws.ws_send_text(s,json.dumps({'t':'set','g_voice_db':100}));ws.wait_for(s,lambda m:m.get('t')=='event' and 'Rejected' in m.get('msg',''));print('Invalid gain100 rejected')
ws.ws_send_text(s,json.dumps({'t':'chaos','action':'shell_injection'}));ws.wait_for(s,lambda m:m.get('t')=='event' and 'Rejected' in m.get('msg',''));print('Unknown chaos action rejected')
frames=[ws.ws_recv_json(s) for _ in range(5)]
samples=[m for m in frames if m.get('t')=='stats']
assert samples and any(len(m['slack_ms'])==min(20,m['blocks']) for m in samples)
print('Verified actual slack history, up to 20 completed blocks')
s.close()
print('PASS real HTTP/WebSocket controls (empathy is stored state, no MSBG audio path claimed)')
