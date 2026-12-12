"""Publish lossless recordings and replay the table without a guest or the original corpus."""

import argparse
import gzip
import math
import re
from datetime import datetime

import numpy as np
from assets import DEST, ROOT, N, encode, install, sha
from checks import (
    FIELD,
    KEYS,
    RAW,
    STEPS,
    delta,
    files,
    fixture,
    inputs,
    load,
    metrics,
    recover,
    verify_front,
    verify_room,
)


def validate(method):
    assert method["keys"] == KEYS and method["files"] == files()
    assert method["header"] == "QNX earshot_ai_t uid=65534 gid=65534"
    assert re.fullmatch("[a-f0-9]{64}", method["helper"]["binary"])
    assert method["helper"]["source"] == {
        x: sha((ROOT / "direction" / x).read_bytes())
        for x in ("front.h", "front.c", "runner.c", "parameters.inc", "build.sh")
    }


def measure(recordings, ns, lookup):
    validate(recordings["method"])
    assert list(recordings["entries"]) == KEYS and ns.shape == (len(KEYS), 3, STEPS)
    dry, ir = inputs()
    errors = []
    results = {}
    with fixture() as src:
        for k, key in enumerate(KEYS):
            order, db = key.split("_")
            room, target, tab, room_error = verify_room(src, key, dry, ir)
            blob = lookup(key, tab)
            native = recover(blob, tab)
            peak, s, e = verify_front(tab, native)
            errors.append((room_error, peak, s, e))
            for i, entry in enumerate(recordings["entries"][key]):
                assert entry["blocks"] == STEPS
                assert entry["input"] == sha(room[i].tobytes())
                assert entry["estimate"] == sha(native[i].tobytes())
                assert entry["time"] == sha(ns[k, i].tobytes())
                assert datetime.fromisoformat(entry["start"]).tzinfo
                assert np.min(ns[k, i]) > 0 and ns[k, i].sum() * 1e-9 < entry["host_s"] < 46
            assert len(recordings["entries"][key]) == 3
            scores = metrics(room, target, native)
            results[key] = {
                "delta": sha(blob),
                "bytes": len(blob),
                "stereo": sha(room.tobytes()),
                "raw": sha(native.tobytes()),
                "browser": sha(tab.tobytes()),
                "max_error": peak,
                "level_db": int(db),
                "seat": order.index("0"),
                "scores": [{m: round(v, 6) for m, v in row.items()} for row in scores],
            }
    spans = {}
    for level in [-6, 0, 6, "all"]:
        rows = [r for r in results.values() if level == "all" or r["level_db"] == level]
        groups = []
        for r in rows:
            levels = [s["change"] for s in r["scores"]]
            chosen = levels.pop(r["seat"])
            groups.append([chosen, *levels])
        x = np.array(groups)
        wanted, others = x[:, 0], x[:, 1:]
        spans[str(level)] = {
            "arrangements": len(rows),
            "target_improved": int(sum(wanted > 0)),
            "other_improved": int((others > 0).sum()),
            "target_strictly_best": int(sum(wanted > others.max(axis=1))),
            "target_range_db": [float(wanted.min()), float(wanted.max())],
            "other_range_db": [float(others.min()), float(others.max())],
        }
    seconds = [v["host_s"] for cases in recordings["entries"].values() for v in cases]
    spatial, estimate, energy, residual = np.asarray(errors).T
    total_error = float(residual.sum())
    assert len(seconds) == 54 and total_error < float(energy.sum()) * 1e-8
    catalog = {"schema": 1, "inputs": sha((DEST / "inputs.json").read_bytes()), "cases": results}
    summary = {
        "schema": 1,
        "manifest": sha(encode(catalog)),
        "counts": spans,
        "views": len(seconds),
        "samples": len(seconds) * N,
        "blocks": int(ns.size),
        "max_room_error": round(float(spatial.max()), 12),
        "max_browser_error": float(estimate.max()),
        "signal_to_error_db": round(10 * math.log10(float(energy.sum()) / total_error), 6)
        if total_error
        else None,
        "block_us": [round(float(x) * 0.001, 4) for x in np.percentile(ns, [50, 99, 100])],
        "request_seconds": [round(float(x), 6) for x in np.percentile(seconds, [50, 99, 100])],
        "sum_recording_bytes": sum(x["bytes"] for x in results.values()),
    }
    return catalog, summary


def verify_raw(*, publish=False):
    records = load(RAW / "records.json")
    nsraw = b"".join((RAW / f"{key}-{i}.ns").read_bytes() for key in KEYS for i in range(3))
    ns = np.frombuffer(nsraw, "<u4").reshape((len(KEYS), 3, STEPS))
    data = {}

    def diff(key, tab):
        y = np.stack([np.fromfile(RAW / f"{key}-{i}.pcm", "<f4") for i in range(3)])
        data[key] = delta(tab, y)
        return data[key]

    catalog, summary = measure(records, ns, diff)
    if not publish:
        print(encode(summary).decode())
        return
    for key, blob in data.items():
        install(DEST / (key + ".delta"), blob)
    install(DEST / "catalog.json", encode(catalog))
    install(FIELD / "receipts.json", encode(records))
    install(FIELD / "times.ns.gz", gzip.compress(nsraw, mtime=0))
    install(FIELD / "summary.json", encode(summary))


def check():
    assert {p.name for p in DEST.glob("*.delta")} == {key + ".delta" for key in KEYS}
    total = STEPS * len(KEYS) * 3 * 4
    with gzip.open(FIELD / "times.ns.gz") as stream:
        data = stream.read(total + 1)
    assert len(data) == total
    ns = np.frombuffer(data, "<u4").reshape((len(KEYS), 3, STEPS))
    catalog, summary = measure(
        load(FIELD / "receipts.json"), ns, lambda key, _: (DEST / (key + ".delta")).read_bytes()
    )
    assert (DEST / "catalog.json").read_bytes() == encode(catalog)
    assert (FIELD / "summary.json").read_bytes() == encode(summary)
    print(
        "PASS 54 QNX estimates, all times, inputs, independent room reconstruction and browser parity."
    )
    print(encode(summary).decode())


def controls():
    with fixture("012_0") as src:
        room, ref, tab, _ = verify_room(src, "012_0", *inputs())
        assert np.max(abs(room - ref)) > 0.001
        example = np.nextafter(tab, np.float32(1))
        example[:, :64] = 0
        verify_front(tab, example)
        blob = delta(tab, example)
        assert recover(blob, tab).tobytes() == example.tobytes()
        for bad in (
            blob[:-3],
            blob + blob,
            gzip.compress(b"too short"),
            gzip.compress(bytes(3 * N * 4 + 1)),
        ):
            try:
                recover(bad, tab)
            except ValueError:
                continue
            raise AssertionError("Accepted damaged recording")
        try:
            verify_front(tab, tab[::-1])
        except AssertionError:
            pass
        else:
            raise AssertionError("Accepted the wrong view")
        print(
            "PASS room reconstruction, alignment, matched levels and rejection of corrupt or reordered views."
        )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    p = argparse.ArgumentParser()
    a = p.add_mutually_exclusive_group(required=True)
    for name in ("publish", "check", "controls", "raw"):
        a.add_argument("--" + name, action="store_true")
    args = p.parse_args()
    if args.controls:
        controls()
    elif args.raw:
        verify_raw()
    else:
        if args.publish:
            verify_raw(publish=True)
        check()
