"""Collect 630 s of paced QNX audio, both completed worker traces and a scheduler sample.

The development services restart once, while idle, to make room in both
rotating logs. IDs in the output ring count *ticks*, including held frames.
IDs in a worker ring count *inputs*. Join by sequence and arrival time.
"""
import argparse
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import soundfile as sf

from acceptance import ROOT, SSH, stats
from build_record import check
from delivery import host_delivery, late_intervals
from low_delay import audio_network

D = ROOT / 'bridge/out/field-timing'
E = ROOT / 'docs/evidence/field'
BLOCKS = 105_000
LANES = ('RAW', 'SMALL', 'BIG')
OUTPUT = 'trace.jsonl'
WORKERS = OUTPUT + '.workers.jsonl'


def remote(command):
    return subprocess.check_output(SSH + ['cd /data/earshot && { ' + command + '; }'], timeout=65)


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def require(test, detail):
    if not test:
        raise ValueError(detail)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def timing(values):
    if not len(values):
        return dict(n=0)
    xs = np.asarray(values)
    require(xs.min() >= 0, 'Timestamp order')
    return dict(n=len(xs), over_6ms=int((xs > 6_000_000).sum()),
                **dict(zip(['median_ms', 'p99_ms', 'max_ms'],
                           (np.percentile(xs, [50, 99, 100]) / 1e6).tolist())))


def lines(name, folder=D):
    for suffix in ('.previous', ''):
        path = folder / (name + suffix + '.gz')
        with gzip.open(path, 'rb') as f:
            for line in f:
                yield json.loads(line)


def join(ticks, workers, blocks, count):
    """Reconcile distinct clocks and every returned packet before aggregating."""
    arrivals = np.zeros(count, dtype=np.int64)
    finish, seq, step, monitor = (np.zeros_like(arrivals) for _ in range(4))
    repeats = np.zeros(count, dtype=bool)
    work = np.zeros(count)
    source = 0
    session = None
    n = 0
    for i, row in enumerate(ticks):
        require(i < count and row['id'] == i+1, 'Output rotation, missing tick or duplicate')
        if session is None:
            session = row['session']
        require(session == row['session'] and session, 'Unexpected session')
        n = i+1
        arrivals[i], finish[i] = row['arrival_ns'], row['finish_ns']
        seq[i], step[i], repeats[i] = row['seq'], row['ladder'], row['host_repeat']
        monitor[i], work[i] = row['safety_ready_ns'], (6 - row['slack_ms']) * 1000
        if repeats[i]:
            require(source and seq[i] == source-1 and arrivals[i] == arrivals[i-1], 'Unexpected hold')
        else:
            require(seq[i] == source and 0 <= step[i] < len(LANES), 'Unexpected source sequence')
            source += 1
        require(finish[i] >= arrivals[i] > 0 and (not i or finish[i] > finish[i-1]), 'Clock reversal')
    require(n == count and source == blocks, 'Incomplete output or source stream')
    beginnings = arrivals[~repeats]
    require(np.all(np.diff(beginnings) > 0), 'Duplicate source')
    durations, ready, dispatch = (defaultdict(list) for _ in range(3))
    last = {key: -1 for key in LANES[1:]}
    for row in workers:
        require(not row.get('observer_overrun'), 'Trace worker observer overrun')
        role, s = row['worker'], row['seq']
        require(role in last and last[role] < s < blocks, 'Unknown or duplicate worker row')
        require(row['id'] == s + 1 and row['arrival_ns'] == beginnings[s], 'Worker and source differ')
        begin, end, stamp = row['step_begin_ns'], row['step_end_ns'], row['ready_ns']
        require(beginnings[s] <= begin <= end <= stamp, 'Worker clock reversal')
        last[role] = s
        durations[role].append(end-begin)
        ready[role].append(stamp-int(beginnings[s]))
        dispatch[role].append(begin-int(beginnings[s]))
    present = (~repeats) & (monitor > 0)
    require(np.all(monitor[present] <= finish[present]), 'Invalid monitor stamp')
    late = late_intervals(arrivals, finish, repeats, step, monitor, work, seq)
    clean_pair = (~repeats[:-1]) & (~repeats[1:])
    return {
        'source_blocks': blocks, 'output_ticks': count, 'session': session,
        'held_ticks': int(repeats.sum()),
        'source_to_result': 'Input tick to post-limiter finish. Held frames excluded. Signal delay, playback and transport are separate.',
        'worker_population': 'Completed, traceable steps including late results. Warm-up and skipped inputs have no worker result.',
        'model_compute': {k: timing(durations[k][:100000]) for k in last},
        'model_compute_all': {k: timing(durations[k]) for k in last},
        'without_worker_result': {k: blocks-len(durations[k]) for k in last},
        'arrival_to_worker_start': {k: timing(dispatch[k]) for k in last},
        'arrival_to_worker_ready': {k: timing(ready[k]) for k in last},
        'arrival_to_output_finish': {k: timing((finish-arrivals)[(~repeats) & (step == i)])
                                     for i,k in enumerate(LANES)},
        'safety': timing((monitor-arrivals)[present]),
        'unstamped_safety': int(blocks-present.sum()),
        'finish_interval': timing(np.diff(finish)),
        'output_work': timing(np.rint(work*1000)),
        'next_input_tick_to_finish': timing((finish[:-1]-arrivals[1:])[clean_pair]),
        'intervals_over_12ms': len(late), 'late': late,
    }


def analyze_capture(folder):
    start, end, capture = [read(folder/(name+'.json')) for name in ('before','after','summary')]
    require(start['blocks'] == start['source_blocks'] == 0 and end['source_blocks'] == BLOCKS, 'Unexpected stream bounds')
    require(not any(end[k] for k in ('streaming','trace_lost','tx_drops')), 'Incomplete trace')
    require(capture['received'] == capture['sent'] == BLOCKS and not capture['seq_errors']
            and not capture['mic'] and not capture['playback_enabled'], 'Invalid capture')
    for key in ('ai_pid','small_pid'):
        require(start[key] == end[key] > 1, 'Unexpected worker restart')
    report = join(lines(OUTPUT, folder), lines(WORKERS, folder), BLOCKS, end['blocks'])
    require(report['intervals_over_12ms'] == end['intervals_over_12ms'], 'Gap count differs')
    samples, rate = sf.read(folder/'out.wav', dtype='float32', always_2d=True)
    require(rate == 16000 and samples.shape == (BLOCKS * 96,2) and np.isfinite(samples).all(), 'Invalid QNX audio')
    zero = int((np.max(abs(samples.reshape(-1,192)), axis=1) == 0).sum())
    require(zero == capture['silent_blocks'], 'PCM silence count differs')
    report['peak'] = float(np.max(abs(samples)))
    report['guest_delacktime_ms'] = start.get('guest_delacktime_ms')
    report['stream'] = {k:capture[k] for k in ('received','silent_blocks','seq_errors')}
    report['host_delivery'] = host_delivery(folder/'timing.csv', BLOCKS)
    report['capture_sha256'] = {p.name:digest(p) for p in sorted(folder.iterdir())
                                if p.suffix in ('.gz','.wav','.csv','.kev','.json')}
    return report


def analyze():
    report = analyze_capture(D)
    print(json.dumps(report,indent=2))
    write(E/'timing.json',report)


@audio_network()
def record():
    require(not check(), 'Build changed')
    require(not stats()['streaming'] and SSH[2]=='2222', 'Development guest is busy')
    if D.exists():
        D.rename(D.with_name(D.name+'-'+str(time.time_ns())))
    D.mkdir(parents=True)
    remote('sh stop.sh && sh start.sh')
    remote('echo off >/dev/earshot/tracks && echo cafe >/dev/earshot/preset && echo normal >/dev/earshot/fit')
    before = stats()
    before['guest_delacktime_ms'] = int(remote('sysctl -n net.inet.tcp.delacktime'))
    require(before['guest_delacktime_ms']==1, 'Unexpected TCP timer')
    require(before['engine']=='onnxruntime' and before['high_res_timer'] and not before['tracks']
            and not before['blocks'] and not before['source_blocks'] and not before['streaming'], 'Unexpected service state')
    write(D/'before.json',before)
    with (D/'bridge.log').open('w') as log:
        proc = subprocess.Popen([sys.executable, ROOT/'bridge/earshot_world.py', '--seconds','630',
                                 '--no-play','--scene','talk_with_friend','--capture',D],stdout=log,stderr=log)
        try:
            time.sleep(3)
            require(proc.poll() is None and stats()['streaming'], 'Stream failed to start')
            remote('tracelogger -n 220 -f /dev/shmem/earshot-trace.kev')
            (D/'scheduler.kev').write_bytes(remote('cat /dev/shmem/earshot-trace.kev'))
            require(proc.wait(timeout=690)==0, 'Capture failed')
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
    time.sleep(.35)
    write(D/'after.json',stats())
    for name in (OUTPUT, WORKERS):
        for suffix in ('.previous',''):
            path = name + suffix
            raw = remote('cat '+path)
            with gzip.open(D/(path+'.gz'),'wb',compresslevel=2) as f:
                f.write(raw)
    analyze()


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--analyze',action='store_true',help='Rebuild from saved files without touching QNX')
    analyze() if p.parse_args().analyze else record()
