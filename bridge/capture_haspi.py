#!/usr/bin/env python3
"""Capture shipping QNX outputs for a separate hearing-outcome scorer. No scoring/playback."""
import bisect
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / 'bridge/out/haspi'
PY = ROOT / 'world/.venv/bin/python'
SSH = ['ssh', '-p', '2222', '-i', str(ROOT/'infra/state/ssh/guest'), '-o', 'BatchMode=yes',
       '-o', 'StrictHostKeyChecking=yes', '-o', f'UserKnownHostsFile={ROOT}/infra/state/ssh/known_hosts', 'root@127.0.0.1']
SCP = ['scp', '-O', '-P', '2222'] + SSH[3:-1]
FITS = ['mild', 'moderate', 'sloping_hf']
records = []

def save(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n')

def remote(command):
    return subprocess.run(SSH + [command], check=True, capture_output=True, text=True, timeout=20).stdout

def stats():
    with urllib.request.urlopen('http://127.0.0.1:7001/stats', timeout=3) as response:
        return json.load(response)

def workers(enabled):
    if not enabled:
        remote('cd /data/earshot; kill -TERM "$(cat run/earshot-supervisor.pid)" "$(cat run/earshot-supervisor-small.pid)"; sleep 1')
        # Readiness fields can remain stale after graceful supervisor shutdown.
        for key in ('ai_pid', 'small_pid'):
            pid = int(stats()[key])
            if pid and subprocess.run(SSH + [f'kill -0 {pid}'], capture_output=True).returncode == 0:
                raise RuntimeError(f'{key} still alive after disabling supervisors')
    else:
        remote('cd /data/earshot; export LD_LIBRARY_PATH=/data/earshot/lib:/proc/boot:/system/lib; '
               'nohup ./earshot-supervisor 0 big > logs/earshot-supervisor.log 2>&1 < /dev/null & '
               'echo $! > run/earshot-supervisor.pid; cp run/earshot-supervisor.pid run/supervisor.pid; '
               'nohup ./earshot-supervisor 0 small > logs/earshot-supervisor-small.log 2>&1 < /dev/null & '
               'echo $! > run/earshot-supervisor-small.pid')
        for _ in range(100):
            s = stats()
            if s['ai_pid'] > 0 and s['ai_pid'] == s['ai_ready_pid'] and s['small_pid'] > 0 and s['small_pid'] == s['small_ready_pid']:
                return
            time.sleep(.1)
        raise RuntimeError('AI workers not ready after restoration')

def capture(scene, source, fit, preset, mode, calibration=False):
    condition = f'{mode}_{fit}'
    folder = DEST / scene / condition
    folder.mkdir(parents=True, exist_ok=True)
    if (folder/'meta.json').exists():
        raise RuntimeError(f'refusing to overwrite completed capture: {folder}')
    effective = 'sloping' if fit == 'sloping_hf' else fit
    remote(f'echo {preset} > /dev/earshot/preset; echo {effective} > /dev/earshot/fit')
    before = stats()
    assert before['profile'] == effective and before['preset'] == preset
    info = sf.info(source)
    assert info.frames % 96 == 0 and info.samplerate == 16000 and info.channels == 2
    started = time.time()
    print(f'START {scene}/{condition} {info.duration:.3f}s', flush=True)
    with (folder/'bridge.log').open('w') as log:
        subprocess.run([str(PY), str(ROOT/'bridge/earshot_world.py'), '--wav', str(source),
                        '--seconds', str(info.duration), '--capture', str(folder), '--no-play'],
                       check=True, stdout=log, stderr=subprocess.STDOUT, timeout=info.duration + 30)
    after = stats()
    summary = json.loads((folder/'summary.json').read_text())
    x, rate = sf.read(folder/'in.wav', dtype='float32', always_2d=True)
    y, _ = sf.read(folder/'out.wav', dtype='float32', always_2d=True)
    original, _ = sf.read(source, dtype='float32', always_2d=True)
    assert np.array_equal(x, original) and x.shape == y.shape
    assert summary['error'] is None and not summary['seq_errors'] and not summary['playback_enabled']
    xb, yb = x.reshape(-1,96,2).astype(float), y.reshape(-1,96,2).astype(float)
    near = (np.sqrt(np.mean(xb**2,axis=(1,2))) > 1e-3) & (np.sqrt(np.mean(yb**2,axis=(1,2))) < 1e-5)
    m = dict(scene=scene, scene_path=str(source), condition=condition, fit=fit, effective_fit=effective,
             preset=preset, mixer_gains_db=dict(speech=before['g_voice_db'], rest=before['g_rest_db']),
             ai_enabled=mode=='ai', sample_rate=rate, input_frames=len(x), output_frames=len(y),
             input_sample_exact_to_scene=True, near_silent_count=int(near.sum()),
             post_startup_near_silent_count=int(near[2:].sum()), startup_guard_frames=192,
             near_silent_definition='96-frame input RMS > -60 dBFS and output RMS < -100 dBFS',
             exact_zero_output_blocks=int(np.sum(~np.any(yb,axis=(1,2)))),
             output_rms_dbfs=float(20*np.log10(max(1e-30,np.sqrt(np.mean(y.astype(float)**2))))),
             output_peak_dbfs=float(20*np.log10(max(1e-30,np.max(np.abs(y))))),
             wall_start_unix=started, wall_duration_s=time.time()-started, playback_enabled=False,
             guest_before=before, guest_after=after, bridge=summary,
             calibration=calibration, trace_complete=False)
    if calibration:
        input_peak = np.argmax(np.abs(x), axis=0)
        output_peak = np.argmax(np.abs(y), axis=0)
        m['impulse_input_peak_sample'] = input_peak.tolist()
        m['impulse_output_peak_sample'] = output_peak.tolist()
        m['latency_samples_per_ear'] = (output_peak-input_peak).tolist()
        assert len(set(m['latency_samples_per_ear'])) == 1
        m['latency_samples'] = m['latency_samples_per_ear'][0]
    m['sha256'] = {f:hashlib.sha256((folder/f).read_bytes()).hexdigest() for f in ('in.wav','out.wav')}
    save(folder/'meta.pending.json', m)
    records.append((folder,m))
    print(f'CAPTURED {scene}/{condition}: frames={len(y)} near={int(near.sum())} post={int(near[2:].sum())}', flush=True)
    return m

def finish_phase(phase, calibration):
    time.sleep(.2)
    full = DEST/f'trace-{phase}.jsonl'
    subprocess.run(SCP+['root@127.0.0.1:/data/earshot/trace.jsonl',str(full)], check=True, capture_output=True)
    rows = [json.loads(line) for line in full.read_text().splitlines()]
    ids = [r['id'] for r in rows]
    for folder,m in records:
        if m['trace_complete']:
            continue
        lo,hi = m['guest_before']['blocks'],m['guest_after']['blocks']
        selected = rows[bisect.bisect_right(ids,lo):bisect.bisect_right(ids,hi)]
        sent = [r for r in selected if not r['host_repeat']]
        assert [r['seq'] for r in sent] == list(range(m['input_frames']//96)), (folder, len(sent))
        if not m['ai_enabled']:
            assert all(r['ladder']==0 for r in sent), f'RAW reference contaminated: {folder}'
        with (folder/'trace.jsonl').open('w') as trace:
            for r in selected:
                trace.write(json.dumps(r,separators=(',',':'))+'\n')
        episodes=[]
        for r in sent:
            if r['safety']:
                if not episodes or episodes[-1]['end_seq'] != r['seq']-1:
                    episodes.append(dict(start_seq=r['seq'],end_seq=r['seq'],classes=[]))
                ep=episodes[-1];ep['end_seq']=r['seq']
                if r['safety'] not in ep['classes']:ep['classes'].append(r['safety'])
        for ep in episodes:
            ep['start_sample']=ep['start_seq']*96;ep['end_sample_exclusive']=(ep['end_seq']+1)*96
        m.update(ladder_step_histogram={k:sum(r['ladder']==v for r in sent) for k,v in [('RAW',0),('SMALL',1),('BIG',2)]},
                 safety_episodes=episodes,safety_episode_count=len(episodes),
                 host_repeat_ticks=sum(bool(r['host_repeat']) for r in selected),
                 trace_records=len(selected),trace_complete=True,
                 trace_lost_delta=m['guest_after']['trace_lost']-m['guest_before']['trace_lost'])
        if not m['calibration']:
            m['latency_samples']=calibration[m['fit']]['latency_samples']
            m['latency_measurement']=dict(method='Source-indexed stereo impulse peak, measured separately through this running fitted RAW path; transferred to same-fit AI path using verified 64-sample engine contract. Not a cross-correlation estimate on separated speech.',
                calibration_meta=str(DEST/'_calibration'/f"raw_{m['fit']}"/'meta.json'),
                ai_source_timestamp_delay_samples=64, fit_group_delay_samples=m['latency_samples']-64,
                transport_rtt_is_separate=True,
                limitation='Shared fixed DSP alignment; not a fresh impulse measurement embedded in each scene. Host-repeat ticks or ladder transition crossfades can cause local waveform deviations; inspect trace.')
        save(folder/'meta.json',m);(folder/'meta.pending.json').unlink()
    full.unlink()
    save(DEST/'index.json',[str(f/'meta.json') for f,m in records if not m['calibration']])

def main():
    DEST.mkdir(parents=True,exist_ok=True)
    s=stats()
    assert s['engine']=='onnxruntime' and s['pipeline']=='core_real' and s['safety_engine']=='core_real'
    source=DEST/'_calibration/impulse.wav';source.parent.mkdir(exist_ok=True)
    impulse=np.zeros((32064,2),dtype=np.float32);impulse[8000,:]=.001
    sf.write(source,impulse,16000,subtype='FLOAT')
    calibration={}
    disabled=False
    try:
        workers(False);disabled=True
        for fit in FITS:
            calibration[fit]=capture('_calibration',source,fit,'cafe','raw',True)
        finish_phase('calibration',calibration)
        evals=json.loads((ROOT/'world/out/eval/index.json').read_text())[:30]
        for scene in evals:
            name=scene['scene_id']
            capture(name,ROOT/'world/out/eval'/name/'mix_binaural.wav','moderate','cafe','raw')
        finish_phase('raw',calibration)
    finally:
        if disabled:
            workers(True)
    for scene in ['cafe','street','kitchen','park','home_alone','talk_with_friend']:
        preset={'street':'street','home_alone':'home'}.get(scene,'cafe')
        for fit in FITS:
            capture(scene,ROOT/'world/out'/scene/'mix_binaural.wav',fit,preset,'ai')
        finish_phase(scene,calibration)
    for scene in evals:
        name=scene['scene_id']
        capture(name,ROOT/'world/out/eval'/name/'mix_binaural.wav','moderate','cafe','ai')
    finish_phase('ai-eval',calibration)
    remote('echo cafe > /dev/earshot/preset; echo moderate > /dev/earshot/fit')
    save(DEST/'build-manifest.json',json.loads((ROOT/'qnx/evidence/shipping/build-manifest.json').read_text()))
    print(f'COMPLETE {len(records)-3} scene captures; output root {DEST}',flush=True)

if __name__=='__main__':
    main()
