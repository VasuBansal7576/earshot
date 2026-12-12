"""Record each fixed seating arrangement once under the existing QNX worker policy."""

import argparse
import json
import sys
import time
from datetime import UTC, datetime

import numpy as np
from assets import ROOT, encode, install, sha
from checks import (
    KEYS,
    RAW,
    STEPS,
    files,
    fixture,
    inputs,
    load,
    verify_front,
    verify_room,
)

sys.path.insert(0, str(ROOT))
from direction.guest import BIN, HEADER, helper, infer, sources


def initializer():
    build = json.loads(BIN.with_suffix(".json").read_bytes())
    assert build["source"] == sources() and build["binary"] == sha(BIN.read_bytes())
    return {"files": files(), "helper": build, "header": HEADER.decode(), "keys": KEYS}


def record():
    if not __debug__:
        raise RuntimeError("Use a Python interpreter with assertions enabled.")
    identity = initializer()
    install(RAW / "method.json", encode(identity))
    if (RAW / "records.json").exists():
        raise RuntimeError("Existing table retained. Use the verifier.")
    source, ir = inputs()
    records = {}
    with fixture() as src, helper() as program:
        for key in KEYS:
            room, _, tab, _ = verify_room(src, key, source, ir)
            values = []
            for index, stereo in enumerate(room):
                name = RAW / f"{key}-{index}"
                log = name.with_suffix(".json")
                if log.exists():
                    entry = load(log)
                    assert entry["input"] == sha(stereo.tobytes())
                    assert entry["estimate"] == sha(name.with_suffix(".pcm").read_bytes())
                    assert entry["time"] == sha(name.with_suffix(".ns").read_bytes())
                else:
                    if name.with_suffix(".started").exists():
                        raise RuntimeError(f"Incomplete recording in {name}. Review before continuing.")
                    anchor = datetime.now(UTC).isoformat()
                    install(name.with_suffix(".started"), anchor.encode())
                    t = time.perf_counter()
                    out, ns = infer(program, stereo, measure=True)
                    duration = time.perf_counter() - t
                    assert len(ns) == STEPS and 0 < np.min(ns) <= np.max(ns) < 2**32
                    elapsed = ns.astype("<u4").tobytes()
                    entry = {
                        "time": sha(elapsed),
                        "estimate": sha(out.tobytes()),
                        "blocks": STEPS,
                        "input": sha(stereo.tobytes()),
                        "start": anchor,
                        "host_s": round(duration, 6),
                    }
                    install(name.with_suffix(".pcm"), out.tobytes())
                    install(name.with_suffix(".ns"), elapsed)
                    install(log, encode(entry))
                values.append(entry)
            records[key] = values
            data = np.stack([np.fromfile(RAW / f"{key}-{i}.pcm", "<f4") for i in range(3)])
            peak, _, _ = verify_front(tab, data)
            print("Verified", key, "maximum absolute difference", peak, flush=True)
    assert identity == initializer()
    install(RAW / "records.json", encode({"method": identity, "entries": records}))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--record", action="store_true", required=True)
    p.parse_args()
    record()
