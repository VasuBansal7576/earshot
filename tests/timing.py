"""A held frame must not consume a source ID, shift a worker stamp or hide a gap."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'qnx'))
from timing_run import join

rows = []
workers = []
for i, (seq, start, finish) in enumerate([(0,1,7), (0,1,13), (1,13,19), (2,19,34), (3,34,40)]):
    rows.append(dict(seq=seq, id=i+1, session=2, host_repeat=i==1, ladder=min(seq,2),
                     arrival_ns=start*10**6, finish_ns=finish*10**6+15_000,
                     safety_ready_ns=0 if i==1 else start*10**6+18_000, slack_ms=5.991))
    if i!=1:
        for role in ('SMALL','BIG'):
            workers.append(dict(worker=role, id=seq+1, seq=seq, arrival_ns=start*10**6,
                                step_begin_ns=start*10**6+13_000,
                                step_end_ns=start*10**6+998_000, ready_ns=start*10**6+999_000))


def invalid(ticks, observations):
    try:
        join(ticks, observations, 4, 5)
    except ValueError:
        return
    raise AssertionError('Incomplete or mixed capture was accepted')


r=join(rows,workers,4,5)
assert r['held_ticks']==r['intervals_over_12ms']==1
assert r['model_compute']['BIG']['n']==r['arrival_to_worker_ready']['SMALL']['n']==4
assert r['next_input_tick_to_finish']['n']==2
assert r['late'][0]['trigger_interval_ms']==15 and r['late'][0]['trigger_to_finish_us']==15
assert r['arrival_to_output_finish']['BIG']['n']==2
invalid(rows[:1]+rows[2:],workers)
invalid(rows[:-1]+[dict(rows[-1],session=5)],workers)
invalid(rows,workers+[workers[-1]])
invalid(rows,[dict(workers[0],arrival_ns=2),*workers[1:]])
invalid(rows,[{'observer_overrun':True},*workers])
invalid(rows,[dict(workers[0],id=2),*workers[1:]])
print('Joined per-source worker records to output across holds. Duplicate, partial and mismatched traces rejected.')

import csv
import gzip
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import soundfile as sf

import timing_archive as archive
from delivery import host_delivery

with TemporaryDirectory() as d:
    folder=Path(d)
    p=folder/'timing.csv'
    with p.open('w',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(['seq','host_send_ns','host_receive_ns','round_trip_ms'])
        for i in range(4):
            send=339990123456+i*6000000
            writer.writerow([i,send,send+24000123,'24.000123'])
    sf.write(folder/'out.wav',np.full((384,2),.25,'<f4'),16000,subtype='FLOAT')
    # One skipped result is represented by three negative sentinels.
    observations=workers[1:]
    report=join(rows,observations,4,5)
    report.update(capture_sha256={'timing.csv':archive.digest(p)},host_delivery=host_delivery(p,4),
                  stream=dict(received=4,seq_errors=0,silent_blocks=0),peak=.25)
    def lines(name, source):
        assert source == folder
        return iter(rows if name==archive.OUTPUT else observations)
    with patch.object(archive,'BLOCKS',4),patch.object(archive,'lines',lines):
        payload=gzip.decompress(archive.pack(report,folder))
        changed=folder/'changed'
        changed.mkdir()
        (changed/'timing.csv').write_bytes(p.read_bytes()+b'\n')
        try:
            archive.pack(report,changed)
        except ValueError as exc:
            assert 'Capture changed: timing.csv' in str(exc)
        else:
            raise AssertionError('An altered clock from a different capture was accepted')
        archive.replay(payload,report)
        def reject(b):
            try:
                archive.replay(b,report)
            except ValueError:
                return
            raise AssertionError("Corrupt timing replay accepted")
        reject(payload[:-4])
        start=payload.index(b'\n')+1
        for pos,value in [(1,5),(6,-2),(12,-2),(16,-1),(21,7),(25,0),(29,0),(49,13),(60,0)]:
            altered=bytearray(payload)
            struct.pack_into('<i',altered,start+4*pos,value)
            reject(bytes(altered))
        report['model_compute']['BIG']['p99_ms']+=.1
        reject(payload)
print('Verified held ticks and skipped steps in the compact archive. Twelve corrupted inputs rejected.')
