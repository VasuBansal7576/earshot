"""Record a real process death in a QNX scheduler trace and synchronous output log."""
from acceptance import SSH, ROOT, stats
import argparse,json,subprocess,time,sys
import secrets
def guest(script):
    return subprocess.check_output(SSH+['cd /data/earshot && { '+script+'; }'],timeout=30)
def run(word=False,lesson=False,*,preroll_block=None):
    if preroll_block is not None and not (lesson and type(preroll_block) is int and 100 <= preroll_block <= 1150):
        raise ValueError('Custom trigger requires an isolated lesson and a bounded source position.')
    name='lesson-'+secrets.token_hex(6) if lesson else ('field-word' if word else 'field-kill')
    D=ROOT/'bridge/out'/name
    if stats()['streaming']:raise RuntimeError('Another stream is running.')
    if lesson:
        # Check the local trace decoder before stopping any process.
        subprocess.run(['bash','-ec','source infra/env.sh; docker image inspect "$QNX_HVF_IMAGE" >/dev/null'],
                       cwd=ROOT,check=True)
        print("Private capture",D,flush=True)
    D.mkdir(parents=True,exist_ok=False)
    guest('echo off > /dev/earshot/tracks; echo cafe > /dev/earshot/preset; echo normal >/dev/earshot/fit')
    before=stats()
    assert before['ai_pid']==before['ai_ready_pid']>1 and before['engine']=='onnxruntime'
    with (D/'run.log').open('w') as f:
        app=subprocess.Popen([sys.executable,ROOT/'bridge/earshot_world.py','--seconds','8.4','--no-play',
            '--scene','talk_with_friend','--capture',D],stdout=f,stderr=f)
        try:
            # Start the ~550 ms tracer pre-roll by source count. Host-side
            # process launch and module import times should not place the kill.
            target=before['source_blocks']+(preroll_block or (556 if word else 324))
            timeout=time.monotonic()+10
            time.sleep((target-before['source_blocks'])*.006-.08)
            while stats()['source_blocks']<target:
                if app.poll() is not None or time.monotonic()>timeout:
                    raise RuntimeError("No running capture")
                time.sleep(.018)
            assert app.poll() is None and stats()['blocks']>before['blocks']+40
            start=json.loads(guest('./earshot-clock'))
            guest('tracelogger -n 350 -f /dev/shmem/earshot-crash.kev & logger=$!; sleep 0.55; echo kill_ai > /dev/earshot/chaos; wait $logger')
            end=json.loads(guest('./earshot-clock'))
            (D/'scheduler.kev').write_bytes(guest('cat /dev/shmem/earshot-crash.kev'))
            assert app.wait(timeout=15)==0
        finally:
            if app.poll() is None:app.terminate();app.wait()
    after=stats()
    time.sleep(.2)
    action=json.loads(guest('tail -n 1 logs/earshot-chaos.log'))
    assert action['pid']==before['ai_pid']!=after['ai_pid'] and action['action']==1 and not action['rc']
    assert after['ai_ready_pid']==after['ai_pid']>1
    # A trace rotation in the middle of these 1,400 blocks must not truncate the recording.
    (D/'output.jsonl').write_bytes(guest('if test -f trace.jsonl.previous; then tail -n 1500 trace.jsonl.previous; fi; tail -n 1500 trace.jsonl'))
    (D/'sync.json').write_text(json.dumps(dict(before=start,after=end,action=action,new_pid=after['ai_pid'])))
    subprocess.run(['bash','qnx/kernel_trace.sh',name],cwd=ROOT,check=True)
    if lesson:
        subprocess.run([sys.executable,'qnx/lesson.py','--capture',D],cwd=ROOT,check=True)
    else:
        subprocess.run([sys.executable,'web/crash_demo.py'],cwd=ROOT,check=True)
    return D
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--word',action='store_true',help='Target the spoken word “sail” in the deterministic source')
    p.add_argument('--lesson',action='store_true',help='Keep all new measurements under bridge/out')
    args=p.parse_args()
    run(args.word,args.lesson)
