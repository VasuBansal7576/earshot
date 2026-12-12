"""Measure cold TCP streams with and without the temporary QNX ACK timer.

Separate versus batched transmission has the same four-block window. Each
pair reverses order. The guest trace counts held inputs, including seq 0.
"""
import argparse
from contextlib import nullcontext
from pathlib import Path
import socket
import struct
import subprocess
import time

import numpy as np
import soundfile as sf

from acceptance import ROOT, SSH
from guest_contract import until
from hearing_trial import configure, ready, trace, save, sha
from low_delay import audio_network

E = ROOT / 'docs/evidence/field'
BLOCKS = 64


def trial(batch, packets, port=7000):
    before = ready()
    first = time.monotonic_ns()
    with socket.create_connection(('127.0.0.1',port), timeout=3) as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        with sock.makefile('rb') as recv:
            if batch:
                sock.sendall(b''.join(packets[:4]))
            else:
                for p in packets[:4]:
                    sock.sendall(p)
                    time.sleep(.00005)
            returns = []
            for i in range(len(packets)):
                row = recv.read(784)
                assert len(row) == 784 and row[:16] == packets[i][:16]
                returns.append(time.monotonic_ns())
                if i+4 < len(packets):
                    sock.sendall(packets[i+4])
    after = until(lambda s: not s['streaming'])
    rows, delivered = trace(before, after, len(packets))
    assert all(r['safety_ready_ns'] > 0 for r in delivered)
    return dict(batch=batch, first_ms=(returns[0]-first)/1e6,
                first_pair_ms=(delivered[1]['arrival_ns']-delivered[0]['arrival_ns'])/1e6,
                held_after=[r['seq'] for r in rows if r['host_repeat']])


def test_sessions(x, focus):
    port = 7002 if focus else 7000
    packets = [struct.pack('<QQ', n, n) + t.tobytes() + (t[::2].tobytes() if focus else b'')
               for n,t in enumerate(x.reshape(-1,192))]
    rows = []
    for i in range(12):
        for batch in (bool(i%2), not bool(i%2)):
            item = trial(batch, packets, port)
            rows.append(item)
            print(port, i+1, item, flush=True)
    summary = {}
    for batch in (False,True):
        group = [r for r in rows if r['batch'] == batch]
        summary['batched' if batch else 'separate'] = dict(
            runs=len(group), held_first=sum(0 in r['held_after'] for r in group),
            median_open_to_return_ms=float(np.median([r['first_ms'] for r in group])),
            median_first_pair_ms=float(np.median([r['first_pair_ms'] for r in group])))
    return dict(port=port, packet_bytes=len(packets[0]), runs=rows, summary=summary)


def timer():
    return int(subprocess.check_output(SSH+['sysctl -n net.inet.tcp.delacktime'], timeout=8))


def main(output):
    ready()
    if timer() != 40:
        raise RuntimeError('Expected stock guest timer with no other audio sessions')
    configure('normal', 'cafe')
    x, rate = sf.read(ROOT/'site/listen/kitchen.wav', frames=96*BLOCKS, dtype='float32')
    assert x.shape == (96*BLOCKS,2) and rate == 16000
    recording = dict(blocks=BLOCKS, initial_window=4, input_sha256=sha(x.tobytes()),
                     build_sha256=sha((E/'build.json').read_bytes()), sessions=[])
    # Reverse the order for Focus. Each count includes all measured starts,
    # regardless of late host scheduling.
    for fixed, focus in ((False,False),(True,True),(True,False),(False,True)):
        with (audio_network() if fixed else nullcontext()):
            delay = timer()
            assert delay == (1 if fixed else 40)
            row = test_sessions(x, focus)
            row['guest_delacktime_ms'] = delay
            recording['sessions'].append(row)
            print(delay, row['summary'], flush=True)
        assert timer() == 40
    recording['restored_ms'] = timer()
    # Interrupt the caller and check the guard's cleanup in the real VM.
    try:
        with audio_network():
            assert timer() == 1
            raise InterruptedError('Simulated capture interruption')
    except InterruptedError:
        pass
    recording['after_exception_ms'] = timer()
    assert recording['after_exception_ms'] == 40
    save(output, recording)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=E/'startup.json')
    main(parser.parse_args().output)
