"""Run the muted Chrome checks sequentially on the loopback app. Logs stay in bridge/out."""
import argparse
import asyncio
from contextlib import nullcontext
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import sys
import time

from aiohttp import web

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'bridge'))
from listening_room import Room
from phone_link import fixture as phone_fixture

STANDARD=('gallery','room','rejoin_live','explore','table','kitchen','conversation','passing','lookup','find','return','blind','questions','studio','personal','remix','carry','focus','guard','warnings','recordings','taps','priority','handoff','words',
          'device','front','turn','results','endurance','compute','archive','presets','offline','phone','pair','loop','session')
GUEST=('live','experience','monitor','loop_guest','inspect','target')
EXTRA=('accessibility','engines','inspect_fixture','target_fixture')


async def run(args):
    selected=args.only or list(STANDARD)+(list(GUEST) if args.guest else [])
    if set(selected).intersection(GUEST) and not args.guest:
        raise SystemExit('--guest is required for live QNX controls and fault injection')
    if args.guest:
        sys.path.insert(0,str(ROOT/'qnx'))
        from acceptance import stats
        actual=stats()
        if actual['streaming'] or actual['engine']!='onnxruntime':
            raise SystemExit('Use the idle, secured development guest for the browser tests')
    folder=ROOT/'bridge/out/browser'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    folder.mkdir(parents=True,exist_ok=False)
    subprocess.run([sys.executable,'tests/fixtures.py',folder],check=True,cwd=ROOT)
    room=Room()
    runner=web.AppRunner(room.application(),access_log=None,shutdown_timeout=3)
    await runner.setup()
    history=[]
    print('Browser checks',folder,flush=True)
    try:
        await web.TCPSite(runner,'127.0.0.1',0).start()
        room.authority='127.0.0.1:'+str(runner.addresses[0][1])
        url='http://'+room.authority+'/'
        for name in selected:
            argv=[url,folder]
            if name=='phone':
                argv.append('--guided')
            elif name in ('turn','carry','pair','rejoin_live','table','kitchen','find') and args.guest:
                argv.append('--guest')
            elif name=='experience':
                argv=['http://127.0.0.1:7001/',url]
            t=time.monotonic()
            print('Running',name,flush=True)
            async with (phone_fixture(args.guest) if name=='pair' else nullcontext()):
                with (folder/(name+'.log')).open('w') as log:
                    child=await asyncio.create_subprocess_exec('node','tests/'+name+'.cjs',*argv,cwd=ROOT,
                        stdout=log,stderr=subprocess.STDOUT)
                    try:
                        status=await asyncio.wait_for(child.wait(),timeout=420)
                    finally:
                        if child.returncode is None:
                            child.terminate()
                            await child.wait()
            history.append(dict(name=name,exit=status,seconds=round(time.monotonic()-t,2)))
            (folder/'report.json').write_text(json.dumps(history,indent=2)+'\n')
            print((folder/(name+'.log')).read_text()[-2200:],flush=True)
            if status and args.fail_fast:
                break
    finally:
        await runner.cleanup()
    failed=[r['name'] for r in history if r['exit']]
    if failed:
        raise SystemExit('Failed '+', '.join(failed))
    print('PASS',len(history),'browser suites. Muted playback, no physical devices.')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--guest',action='store_true',help='Allow live synthetic audio and worker fault checks')
    parser.add_argument('--only',choices=STANDARD+GUEST+EXTRA,nargs='+')
    parser.add_argument('--fail-fast',action='store_true')
    args=parser.parse_args()
    guard=nullcontext()
    if args.guest:
        sys.path.insert(0,str(ROOT/'qnx'))
        from low_delay import audio_network
        guard=audio_network()
    with guard:
        asyncio.run(run(args))
