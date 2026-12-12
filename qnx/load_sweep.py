"""Repeat a fixed scene under bounded QNX CPU pressure. Restore FIFO 62 even if a test fails."""
from source_trace import source_rows
from network_priority import transport_priority
from acceptance import SSH, ROOT, stats
import collections,hashlib,json,subprocess,sys,time
import numpy as np
import soundfile as sf
D=ROOT/'bridge/out/load-field'
DEST=ROOT/'docs/evidence/field'
def guest(cmd,timeout=18):
    return subprocess.check_output(SSH+[cmd],timeout=timeout,text=True)
def priority(value):
    assert value in (10,62)
    out=guest(f'cd /data/earshot; p=$(cat run/earshot-out.pid); pidin |grep -E "^ *$p +1 +./earshot-out " && slay -P {value}f $p; pidin |grep earshot-out')
    if f'{value}f ' not in out.splitlines()[-1]:raise RuntimeError(out)
def trial(label,load,prio=62):
    folder=D/label;folder.mkdir(parents=True,exist_ok=True)
    before=stats()
    cmd=[sys.executable,ROOT/'bridge/earshot_world.py','--wav',ROOT/'world/out/eval/scene_0002_kitchen/mix_binaural.wav',
         '--seconds','8.4','--capture',folder,'--no-play']
    stream=subprocess.Popen(cmd,stdout=(folder/'bridge.log').open('w'),stderr=subprocess.STDOUT)
    try:
        time.sleep(1)
        if prio!=62:priority(prio)
        if load:
            hogs=' '.join(f'./earshot-chaos {load} {1<<i} 2>>logs/load-test.log &' for i in range(4))
            guest(f'cd /data/earshot; {hogs} wait')
        if stream.wait(timeout=18):raise RuntimeError('stream failed, inspect '+str(folder))
    finally:
        if prio!=62:priority(62)
        if stream.poll() is None:stream.terminate();stream.wait()
    time.sleep(.15);after=stats()
    traces=guest('cd /data/earshot; if test -s trace.jsonl.previous; then tail -n 4000 trace.jsonl.previous; fi; tail -n 4000 trace.jsonl').splitlines()
    tr=source_rows(traces,before['blocks'],after['blocks'],1400)
    out=sf.read(folder/'out.wav')[0]
    summary=json.loads((folder/'summary.json').read_text())
    ref=sf.read(ROOT/'world/out/eval/scene_0002_kitchen/stems/target_speech.wav')[0].mean(1)
    y=out[64:64+len(ref)].mean(1)
    truth=ref[:len(y)]
    project=truth*((y@truth)/(truth@truth))
    result=dict(name=label,priority=prio,hog_priority=load,received=summary['received'],all_zero=summary['silent_blocks'],
        blocked_ticks=after['blocked_ticks']-before['blocked_ticks'],
        max_finish_interval_ms=float(max(np.diff([r['finish_ns'] for r in tr]))/1e6),
        sequence_errors=summary['seq_errors'],
        host_repeat=after['miss_host']-before['miss_host'],drops=after['tx_drops']-before['tx_drops'],trace_records=len(tr),
        ladder=dict(collections.Counter(['RAW','SMALL','BIG'][r['ladder']] for r in tr)),
        max_rtt_ms=summary['host_round_trip_ms']['max'],peak=float(abs(out).max()),
        elapsed_over_12ms=sum(r['finish_ns']-r['arrival_ns']>12000000 for r in tr),
        output_hash=hashlib.sha256(out.astype('<f4').tobytes()).hexdigest(),
        target_si_snr_db=float(10*np.log10((project@project)/max(1e-15,(y-project)@(y-project)))))
    print(result,flush=True)
    return result
def run():
    D.mkdir(parents=True,exist_ok=True)
    guest('echo off > /dev/earshot/tracks; echo cafe > /dev/earshot/preset; echo normal >/dev/earshot/fit')
    rows=[]
    with transport_priority():
      for name,load,prio in [('quiet',0,62),('replay',0,62),('low',12,62),('contended',20,62),('high',22,62),('inverted',22,10)]:
        rows.append(trial(name,load,prio))
        rows[-1]['guest_network_priority']=24
    (DEST/'load.json').write_text(json.dumps(rows,indent=2)+'\n')
if __name__=='__main__':run()
