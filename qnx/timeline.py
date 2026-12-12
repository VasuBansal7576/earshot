"""Compact, anonymous output history for the browser. Does not export source audio."""
from pathlib import Path
import hashlib
import json
import numpy as np


def publish(folder, ns, steps, alert, held, events, late=None):
    folder = Path(folder)
    n = len(ns)
    assert n == len(steps) == len(alert) == len(held)
    # Bits 0–27 store the finish-to-finish interval in microseconds.
    # High nibble stores the lane (2 bits), active detector and held input.
    us = (np.diff(ns, prepend=ns[:1]) + 500) // 1000
    assert us.min() >= 0 and us.max() < (1<<28) and steps.min() >= 0 and steps.max() <= 2
    flags = steps.astype(np.uint32) | ((alert != 0).astype(np.uint32)<<2) | (held.astype(np.uint32)<<3)
    packed = (us.astype(np.uint32) | (flags<<28)).astype('<u4').tobytes()
    (folder/'ticks.u32').write_bytes(packed)
    data = dict(ticks=n, blocks=int(n-np.count_nonzero(held)), sha256=hashlib.sha256(packed).hexdigest(),
                elapsed_s=float((ns[-1]-ns[0])/1e9), slowest=int(np.argmax(us)), events=events)
    if late is not None:
        # Rounded microseconds cannot resolve 12.000001 ms. Preserve the
        # exact boundary and the associated trigger measurements here.
        assert [r['tick'] for r in late] == (np.flatnonzero(np.diff(ns)>12_000_000)+1).tolist()
        data['late'] = late
    (folder/'events.json').write_text(json.dumps(data, separators=(',',':'))+'\n')
