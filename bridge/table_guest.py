"""Run the same restricted guest filter on three local mixtures. No isolated source or seat label."""

import hashlib

import numpy as np
import spatial

from direction.guest import helper, infer

VIEWS = 3
BLOCK = 96
MIN_PERIODS = 333
MAX_PERIODS = 1000
MIN_BYTES = VIEWS * BLOCK * 8 * MIN_PERIODS
MAX_BYTES = VIEWS * BLOCK * 8 * MAX_PERIODS


def parse(data):
    if not MIN_BYTES <= len(data) <= MAX_BYTES or len(data) % (VIEWS * BLOCK * 8):
        raise ValueError("Expected three stereo views of equal length.")
    parts = np.frombuffer(data, dtype="<f4").reshape(VIEWS, -1, 2)
    for room in parts:
        spatial.check_stereo(room.tobytes())
    if abs(float(np.max(abs(parts))) - 0.44) > 1e-5:
        raise ValueError("The input level does not match this experiment.")
    return parts


def process(parts):
    estimates = []
    timing = []
    with helper() as program:
        for view in parts:
            mono, ns = infer(program, view, measure=True)
            if (
                len(mono) != len(view)
                or ns.shape != (len(view) // BLOCK,)
                or not np.all((ns > 0) & (ns < 2**32))
            ):
                raise RuntimeError("Incomplete guest response")
            estimates.append(mono)
            timing.append(ns)
    audio = np.stack(estimates).astype("<f4").tobytes()
    t = np.sort(np.concatenate(timing))
    timing_headers = {
        "X-Table-Blocks": str(len(t)),
        "X-Table-P99-Ns": str(int(t[(len(t) * 99 + 99) // 100 - 1])),
        "X-Table-Max-Ns": str(int(t[-1])),
        "X-Table-Output": hashlib.sha256(audio).hexdigest(),
    }
    return audio, timing_headers
