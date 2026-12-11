"""Record a real process death in a QNX scheduler trace and synchronous output log."""
from acceptance import SSH, ROOT, stats
import json,subprocess,time,sys
D=ROOT/'bridge/out/kill-trace'
def guest(script):
    return subprocess.check_output(SSH+['cd /data/earshot && { '+script+'; }'],timeout=30)
def run():
    D.mkdir(parents=True,exist_ok=True)
    guest('echo off > /dev/earshot/tracks; echo cafe > /dev/earshot/preset; echo normal >/dev/earshot/fit')
    before=stats()
    assert before['ai_pid']==before['ai_ready_pid']>1 and before['engine']=='onnxruntime'
    with (D/'run.log').open('w') as f:
        app=subprocess.Popen([sys.executable,ROOT/'bridge/earshot_world.py','--seconds','8.4','--no-play',
            '--scene','talk_with_friend','--capture',D],stdout=f,stderr=f)
        try:
            time.sleep(2)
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
    (D/'output.jsonl').write_bytes(guest('tail -n 1500 trace.jsonl'))
    (D/'sync.json').write_text(json.dumps(dict(before=start,after=end,action=action,new_pid=after['ai_pid'])))
    subprocess.run(['bash','qnx/kernel_trace.sh','kill-trace'],cwd=ROOT,check=True)
if __name__=='__main__':run()
