"""Measure the latency cost of a larger window on prerecorded QNX sources."""
import socket
import struct
import time

import numpy as np
import soundfile as sf

from guest_contract import until
from hearing_trial import ROOT, E, ready, configure, save, trace, sha
from low_delay import audio_network

FRAME = struct.Struct('<QQ')
COUNT = 368
# Stop writing (and reading) after these responses, then catch up in order.
STALLS = {57:12, 129:24, 201:30, 273:42}
WINDOWS = (4,6,8,10)
REPEATS = 4


def measure(window, blocks):
    if window not in WINDOWS or len(blocks)!=COUNT:
        raise ValueError('Unexpected input')
    latencies=[]
    stalled=[]
    before=ready()
    opened=time.monotonic_ns()
    with socket.create_connection(('127.0.0.1',7000),timeout=3) as sock:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        sent=[]
        def submit(n):
            stamp=time.monotonic_ns()
            sock.sendall(FRAME.pack(n,stamp)+blocks[n])
            sent.append(stamp)
        with sock.makefile('rb') as reader:
            for n in range(window):
                submit(n)
            for n in range(COUNT):
                packet=reader.read(784)
                now=time.monotonic_ns()
                assert len(packet)==784 and FRAME.unpack_from(packet)==(n,sent[n])
                response=np.frombuffer(packet,dtype='<f4',offset=16)
                assert np.isfinite(response).all() and abs(response).max()<=10**(-6/20)
                latencies.append((now-sent[n])/1e6)
                if n in STALLS:
                    time.sleep(STALLS[n]/1000)
                    stalled.append(dict(after_return=n,target_ms=STALLS[n],actual_ms=(time.monotonic_ns()-now)/1e6))
                if n+window<COUNT:
                    submit(n+window)
    after=until(lambda s:not s['streaming'])
    assert after['source_blocks']-before['source_blocks']==COUNT
    assert after['source_sessions']-before['source_sessions']==1
    assert all(after[k]==before[k] for k in ('tx_drops','trace_lost','invalid_input','ai_pid','small_pid'))
    history, _=trace(before,after,COUNT)
    held=[r['seq'] for r in history if r['host_repeat'] and r['seq']<COUNT-1]
    for row in stalled:
        row['held']=sum(row['after_return']<=seq<row['after_return']+window for seq in held)
    return dict(window=window,held_after=held,stalls=stalled,
                first_ms=(sent[0]-opened)/1e6+latencies[0],median_ms=float(np.median(latencies)),
                baseline_p99_ms=float(np.percentile(latencies[5:55],99)))


def run():
    with audio_network():
        configure('normal','cafe')
        x,rate=sf.read(ROOT/'site/listen/kitchen.wav',frames=COUNT*96,dtype='float32')
        assert rate==16000 and x.shape==(COUNT*96,2)
        blocks=[b.astype('<f4').tobytes() for b in x.reshape(COUNT,192)]
        rows=[]
        for offset in range(REPEATS):
            for size in WINDOWS[offset:]+WINDOWS[:offset]:
                row=measure(size,blocks)
                rows.append(row)
                print(size, row['held_after'],round(row['first_ms'],2),round(row['median_ms'],2),flush=True)
        summary={}
        for size in WINDOWS:
            group=[r for r in rows if r['window']==size]
            delays=np.array([r['median_ms'] for r in group])
            summary[size]=dict(starts=len(group),median_of_medians_ms=float(np.median(delays)),
                               first_ms=float(np.median([r['first_ms'] for r in group])),
                               held=sum(len(r['held_after']) for r in group),
                               held_per_stall=[sum(s['held'] for r in group for s in r['stalls']
                                                    if s['target_ms']==ms) for ms in STALLS.values()])
        report=dict(runs=rows,summary=summary,blocks=COUNT,input_sha256=sha(b''.join(blocks)),
                    build_sha256=sha((E/'build.json').read_bytes()),guest_delacktime_ms=1,
                    pauses_ms=list(STALLS.values()),host_playback=False,
                    method='Four rotated orders. Pause reads and writes together at fixed sequences. One held output means the input missed a 6 ms tick. All distinct source packets still had to return.')
        save(E/'file_buffer.json',report)
        print(summary)


if __name__=='__main__':
    run()
