"""Independent state on either side of a known head turn. No look-ahead across the turn."""

import numpy as np

DELAY = 64
BLOCK = 96


def prep(stereo):
    # Complete the last block and flush the exact 64-sample filter delay.
    return np.pad(stereo, ((0, DELAY + (-(len(stereo) + DELAY)) % BLOCK), (0, 0)))


def align(stereo, estimate):
    if len(estimate) < len(stereo) + DELAY or np.any(estimate[:DELAY]):
        raise ValueError("Invalid filter alignment")
    return estimate[DELAY : DELAY + len(stereo)]


def pack(first, second, cue, after):
    """Return two complete block streams for the normal untrusted candidate input."""
    if len(first) != len(cue) or len(second) != len(after):
        raise ValueError("Different source and result lengths")
    stereo = np.concatenate((first, second))
    estimate = np.concatenate((cue, after))
    pad = (-len(stereo)) % BLOCK
    padded = np.pad(stereo, ((0, pad), (0, 0))).astype("<f4")
    hint = np.pad(estimate, (DELAY, pad))[: len(padded)].astype("<f4")
    if not np.isfinite(hint).all() or abs(hint).max() > 1:
        raise ValueError("Invalid voice estimate")
    return padded.tobytes(), hint.tobytes()
