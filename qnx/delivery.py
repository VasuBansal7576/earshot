"""Join two clocks by sequence only. Host and guest timestamps are never subtracted."""
import csv
import hashlib
import numpy as np


def percentiles(ns):
    return (np.percentile(ns, [50, 99, 100]) / 1e6).tolist() if len(ns) else []


def late_intervals(arrival, finish, repeated, steps, safety_ns, work_us, seq):
    """Finish[i] is the result of the pulse issued at the next input tick.

    If that tick also admitted fresh audio, arrival[i+1] stamps its start.
    Missing stamps during starvation and the last two boundaries are unknown.
    Do not compare finish[i]-finish[i-1] with arrival[i]-arrival[i-1].
    """
    assert all(len(x) == len(finish) for x in (arrival, repeated, steps, safety_ns, work_us, seq))
    intervals = np.diff(finish)
    outcomes = []
    for i in np.flatnonzero(intervals > 12_000_000):
        j = i + 1
        known = j + 1 < len(finish) and not repeated[j] and not repeated[j+1]
        pulse_interval = int(arrival[j+1] - arrival[j]) if known else None
        if known and (finish[j] < arrival[j+1] or finish[i] < arrival[j]):
            raise ValueError("Output released before its input tick")
        outcomes.append(dict(
            tick=int(j), seq=int(seq[j]), held=bool(repeated[j]),
            lane=('RAW','SMALL','BIG')[steps[j]],
            interval_ms=float(intervals[i]/1e6),
            trigger_interval_ms=pulse_interval/1e6 if known else None,
            trigger_to_finish_us=float((finish[j]-arrival[j+1])/1e3) if known else None,
            work_us=round(float(work_us[j]),3),
            monitor_us=float((safety_ns[j]-arrival[j])/1e3) if safety_ns[j] else None))
    return outcomes


def host_delivery(path, blocks):
    """Transport timing at the Mac receiver, without a speaker or audio device."""
    received = np.empty(blocks, np.int64)
    sent = np.empty_like(received)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1<<20), b""):
            digest.update(chunk)
    with path.open(newline="") as f:
        reader = csv.reader(f)
        assert next(reader) == ['seq','host_send_ns','host_receive_ns','round_trip_ms']
        n = 0
        for index, start, end, delay in reader:
            assert int(index) == n and n < blocks
            sent[n], received[n] = int(start), int(end)
            assert abs(int(received[n]-sent[n]) - round(float(delay)*1e6)) <= 1
            n += 1
    assert n == blocks and n >= 2
    intervals = np.diff(received)
    assert intervals.min() >= 0 and np.all(received >= sent)
    return dict(blocks=n, timing_sha256=digest.hexdigest(),
                return_interval_p50_p99_max_ms=percentiles(intervals),
                over_12ms=int((intervals>12_000_000).sum()),
                over_24ms=int((intervals>24_000_000).sum()),
                over_48ms=int((intervals>48_000_000).sum()),
                round_trip_p50_p99_max_ms=percentiles(received-sent),
                sent_first_to_last_return_s=float((received[-1]-sent[0])/1e9),
                physical_playback=False)
