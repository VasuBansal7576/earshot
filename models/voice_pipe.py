"""Process one consented voice match over stdio without temporary recordings."""
import json
import sys
import struct

import numpy as np
from voice import RATE, Uncertain, Voice


def match(data):
    frames, ref, turns = struct.unpack_from("<III", data)
    values = np.frombuffer(data, dtype="<f4", offset=12)
    if (frames % 96 or not 1.5 * RATE <= frames <= 12 * RATE or
            not 2 * RATE <= ref <= 5 * RATE or turns > 24 * RATE or
            len(values) != frames * 2 + ref + turns or
            not np.isfinite(values).all() or np.max(abs(values)) > 1):
        raise ValueError("Invalid input format")
    samples = frames * 2
    mix = values[:samples].reshape(-1, 2).mean(axis=1)
    voice = values[samples:samples + ref]
    exchange = values[-turns:] if turns else None
    estimate, meta = Voice().focus(mix, voice, exchange)
    # Only report the number of turn links. Do not expose an embedding or
    # a score that might be confused with a probability of identification.
    report = {"links": meta.get("links", {}).get(meta.get("partner"), 0)}
    return json.dumps(report).encode() + b"\n" + np.clip(estimate, -.49, .49).astype("<f4").tobytes()


if __name__ == "__main__":
    try:
        result = match(sys.stdin.buffer.read(13 + RATE * 53 * 4))
    except Uncertain:
        raise SystemExit(3)
    sys.stdout.buffer.write(result)
