"""Process a single consented recording, in RAM, through the private QNX development guest."""

import hashlib
import struct

import clips
import numpy as np
import spatial
from live import RATE

from direction.talker.guest_voice import check_voice, checker
from direction.turn_pcm import pack


def parse(data):
    if len(data) < 4 or (len(data) - 4) % 8:
        raise ValueError("Expected a stereo recording")
    n = struct.unpack_from("<I", data)[0]
    after = (len(data) - 4) // 8 - n
    if not (
        3 * RATE <= n <= 5 * RATE
        and n % 2 == 0
        and 1.5 * RATE <= after <= 12 * RATE
        and after % 96 == 0
    ):
        raise ValueError(
            "Start with 3–5 seconds facing one person, then include 1.5–12 seconds after turning."
        )
    x = np.frombuffer(data, dtype="<f4", offset=4).reshape(-1, 2)
    for segment in (x[:n], x[n:]):
        # Check the unpadded signal. Ignore only a sub-block tail in the
        # geometry test, never in the finite-sample and amplitude validation.
        if not np.isfinite(segment).all() or abs(segment).max() > 1:
            raise ValueError("Invalid recording")
        spatial.check_stereo(segment[: len(segment) // 96 * 96].tobytes())
    return x[:n], x[n:]


def estimate(parts, *, expected_sha256=None):
    cue, after = parts
    with checker() as folder:
        signals, _ = check_voice(folder, cue, after)
    if signals is None:
        raise clips.Uncertain
    initial, selected = signals
    if (
        expected_sha256 is not None
        and hashlib.sha256(selected.tobytes()).hexdigest() != expected_sha256
    ):
        raise ValueError("The selected voice differs from the benchmark")
    return pack(cue, after, initial, selected)
