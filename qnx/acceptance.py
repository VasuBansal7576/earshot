#!/usr/bin/env python3
"""End-to-end audio capture and optional 20 real SIGKILLs. No playback."""
import argparse,json,subprocess,sys,time,urllib.request
from pathlib import Path
import numpy as np
import soundfile as sf
from dev_ports import DEV
ROOT=Path(__file__).resolve().parents[1]
SSH=['ssh','-p',str(DEV.ssh),'-o','HostKeyAlias=[127.0.0.1]:2222','-i',str(ROOT/'infra/state/ssh/guest'),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o',f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts','root@127.0.0.1']
def stats():
    with urllib.request.urlopen(DEV.stats,timeout=2) as r:return json.load(r)
def main():
    p=argparse.ArgumentParser();p.add_argument('--name',default='stub-baseline');p.add_argument('--kills',type=int,default=0);p.add_argument('--seconds',type=float,default=60);p.add_argument('--wav',type=Path);p.add_argument('--chaos',choices=['cpu_storm','hang_ai','loud_attack','inject_siren']);a=p.parse_args()
    folder=ROOT/'bridge/out'/a.name;folder.mkdir(parents=True,exist_ok=True)
    before=stats();records=[]
    with (folder/'bridge.log').open('w') as log:
        proc=subprocess.Popen([str(ROOT/'world/.venv/bin/python'),str(ROOT/'bridge/earshot_world.py'),'--seconds',str(a.seconds),'--no-play','--capture',str(folder)]+(['--wav',str(a.wav)] if a.wav else []),stdout=log,stderr=subprocess.STDOUT)
        try:
            time.sleep(2)
            if a.chaos:
                t=time.monotonic_ns();result=subprocess.run(SSH+[f'echo {a.chaos} > /dev/earshot/chaos'],capture_output=True,text=True,timeout=5)
                if result.returncode:raise RuntimeError(result.stderr)
                records.append(dict(action=a.chaos,host_request_ns=t));print(json.dumps(records[-1]),flush=True)
            for i in range(a.kills):
                if proc.poll() is not None:raise RuntimeError('stream exited before all kills')
                old=stats()['ai_pid']
                if old<=1:raise RuntimeError('No valid worker PID')
                start=time.monotonic_ns()
                result=subprocess.run(SSH+[f'kill -9 {old}'],text=True,capture_output=True,timeout=5)
                if result.returncode:raise RuntimeError(result.stderr)
                deadline=time.monotonic()+4
                while time.monotonic()<deadline:
                    new=stats()
                    if new['ai_pid']!=old and new['ai_pid']>0 and new.get('ai_ready_pid')==new['ai_pid']:break
                    time.sleep(.005)
                else:raise RuntimeError('AI restart not observed within 4s')
                elapsed=(time.monotonic_ns()-start)/1e6
                rec=dict(kill=i+1,old_pid=old,new_pid=new['ai_pid'],host_kill_request_to_ready_ms=elapsed,silent_blocks=new['silent_blocks'])
                records.append(rec);print(json.dumps(rec),flush=True)
                time.sleep(2)
            code=proc.wait(timeout=a.seconds+10)
            if code:raise RuntimeError(f'bridge exit {code}; see {folder}/bridge.log')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=3)
            (folder/'kills.json').write_text(json.dumps(records,indent=2)+'\n')
    after=stats();summary=json.loads((folder/'summary.json').read_text())
    x,sr=sf.read(folder/'in.wav',dtype='float32',always_2d=True);y,_=sf.read(folder/'out.wav',dtype='float32',always_2d=True)
    exact=x.shape==y.shape and np.array_equal(x,y)
    n=min(len(x),len(y))//96;xb=x[:n*96].reshape(n,96,2);yb=y[:n*96].reshape(n,96,2)
    unexpected=int(np.sum(np.any(xb!=0,axis=(1,2))&~np.any(yb!=0,axis=(1,2))))
    input_rms=np.sqrt(np.mean(xb.astype(float)**2,axis=(1,2)));output_rms=np.sqrt(np.mean(yb.astype(float)**2,axis=(1,2)))
    near_mask=(input_rms>1e-3)&(output_rms<1e-5)
    near_silent=int(np.sum(near_mask));post_startup_near_silent=int(np.sum(near_mask[2:]))
    s=dict(name=a.name,source_wav=str(a.wav.resolve()) if a.wav else str(ROOT/'world/out/talk_with_friend/mix_binaural.wav'),input_frames=len(x),output_frames=len(y),sample_rate=sr,sample_exact=exact,
           waveform_shift_samples=0 if exact else None,unexpected_silent_blocks=unexpected,near_silent_blocks=near_silent,post_startup_near_silent_blocks=post_startup_near_silent,startup_guard_frames=128,near_silent_definition='input block RMS above -60 dBFS and output below -100 dBFS; diagnostic threshold',output_rms_dbfs=float(20*np.log10(max(1e-30,np.sqrt(np.mean(y.astype(float)**2))))),
           bridge=summary,guest_before=before,guest_after=after,kill_count=sum('kill' in r for r in records),chaos_action=a.chaos)
    if a.kills:
        ts=[r['host_kill_request_to_ready_ms'] for r in records]
        s['restart_ms']=dict(median=float(np.median(ts)),min=min(ts),max=max(ts),definition='host SSH kill request start to HTTP observation of replacement AI initialized')
    levels=[]
    for second in range((len(y)+sr-1)//sr):
        xi=x[second*sr:(second+1)*sr].astype(float);yi=y[second*sr:(second+1)*sr].astype(float)
        in_db=float(20*np.log10(max(1e-30,np.sqrt(np.mean(xi**2)))))
        out_db=float(20*np.log10(max(1e-30,np.sqrt(np.mean(yi**2)))))
        levels.append(dict(second=second,input_dbfs=in_db,output_dbfs=out_db))
    s['rms_by_second']=levels
    (folder/'rms.json').write_text(json.dumps(levels,indent=2)+'\n')
    (folder/'acceptance.json').write_text(json.dumps(s,indent=2)+'\n');print(json.dumps(s,indent=2),flush=True)
    if summary['received']!=int(np.ceil(a.seconds*16000/96)) or unexpected or post_startup_near_silent or summary['seq_errors']:raise SystemExit(1)
if __name__=='__main__':main()
