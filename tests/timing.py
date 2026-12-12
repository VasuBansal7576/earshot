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
