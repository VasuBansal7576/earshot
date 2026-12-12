"""Preserve both clock records for every invalidated take and the take that replaced it."""

import argparse
import csv
import hashlib
import io
import json
from itertools import pairwise
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "docs/evidence/recheck"
PROFILES = "docs/evidence/field/profile_captures.json"
CLOCKS = DEST / "hearing-clocks.zip"
EARLIER = DEST / "scoring-interruption.zip"


def cases(manifest):
    """Select on alignment alone, before reading any scores."""
    fresh = {r["trace_sha256"]: r for r in manifest["excluded"]}
    assert len(fresh) == len(manifest["excluded"])
    for lost in manifest["excluded"]:
        assert lost["midstream_repeats"] > 0
        (good,) = [
            r
            for r in manifest["records"]
            if all(
                r[k] == lost[k]
                for k in ("condition", "scene", "input_pcm_sha256", "build_sha256", "packet_window")
            )
        ]
        assert good["midstream_repeats"] == 0
        fresh[good["trace_sha256"]] = good
    return fresh


def measure(meta, trace, timing):
    assert hashlib.sha256(trace).hexdigest() == meta["trace_sha256"]
    n, rest = divmod(meta["input_frames"], 96)
    assert rest == 0 and n > 1
    samples = list(csv.DictReader(io.StringIO(timing.decode("ascii"))))
    assert [int(r["seq"]) for r in samples] == list(range(n))
    sent = [int(r["host_send_ns"]) for r in samples]
    received = [int(r["host_receive_ns"]) for r in samples]
    assert all(0 <= s < r for s, r in zip(sent, received, strict=True))
    assert all(r <= s for r, s in zip(received, sent[meta["packet_window"] :]))
    rows = [json.loads(line) for line in trace.splitlines()]
    assert len(rows) == meta["trace_records"]
    assert len(rows) == n + meta["repeats"]
    held = []
    seq = -1
    for row in rows:
        if row["host_repeat"] == 1:
            assert seq >= 0
            if seq < n - 1:
                held.append(seq)
        else:
            assert row["host_repeat"] == 0
            seq += 1
        assert row["seq"] == seq
    assert seq == n - 1 and len(held) == meta["midstream_repeats"]

    def gap(clock):
        spans = [b - a for a, b in pairwise(clock)]
        assert min(spans) > 0
        return max(spans) / 1e6

    return {
        "scene": meta["scene"],
        "condition": meta["condition"],
        "midstream": len(held),
        "held_after": sorted(set(held)),
        "trailing": meta["repeats"] - len(held),
        "max_send_ms": gap(sent),
        "max_return_ms": gap(received),
        "max_guest_ms": gap([r["finish_ns"] for r in rows]),
    }


def check(interrupted):
    target = EARLIER if interrupted else CLOCKS
    with ZipFile(EARLIER if interrupted else DEST / "measures.zip") as records:
        manifest = json.loads(records.read(PROFILES))
        assert len(manifest["records"]) == 81 and manifest["packet_window"] == 10
        required = cases(manifest)
        if interrupted:
            assert len(required) == 2 and len(manifest["excluded"]) == 1
            assert manifest["excluded"][0]["scene"] == "park"
            assert manifest["excluded"][0]["midstream_repeats"] == 342
    if not required:
        assert not target.exists()
        print("All hearing takes aligned on the first attempt.")
        return
    names = ("trace.jsonl", "timing.csv")
    with ZipFile(target) as archive:
        expected = {d + "/" + name for d in required for name in names}
        if interrupted:
            expected.add(PROFILES)
        assert len(archive.namelist()) == len(expected) and set(archive.namelist()) == expected
        for d, meta in required.items():
            print(json.dumps(measure(meta, *(archive.read(d + "/" + name) for name in names))))


def preserve(trial, interrupted):
    data = (trial / PROFILES).read_bytes()
    target = EARLIER if interrupted else CLOCKS
    if interrupted:
        assert not (trial / "docs/evidence/field/scores.csv").exists()
    else:
        with ZipFile(DEST / "measures.zip") as records:
            assert records.read(PROFILES) == data
    needed = cases(json.loads(data))
    if not needed:
        return
    buf = io.BytesIO()
    with ZipFile(buf, "w", compression=ZIP_DEFLATED) as archive:
        if interrupted:
            archive.writestr(ZipInfo(PROFILES), data, compress_type=ZIP_DEFLATED)
        for path in sorted((trial / "bridge/out/field-hearing").rglob("meta.json")):
            meta = json.loads(path.read_bytes())
            d = meta["trace_sha256"]
            if d not in needed:
                continue
            assert needed.pop(d) == meta
            parts = {k: (path.parent / k).read_bytes() for k in ("trace.jsonl", "timing.csv")}
            measure(meta, *parts.values())
            for name, body in parts.items():
                archive.writestr(ZipInfo(d + "/" + name), body, compress_type=ZIP_DEFLATED)
    assert not needed
    DEST.mkdir(parents=True, exist_ok=True)
    if target.exists():
        assert target.read_bytes() == buf.getvalue()
    else:
        with target.open("xb") as f:
            f.write(buf.getvalue())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", type=Path)
    mode.add_argument("--interrupted", type=Path)
    opts = parser.parse_args()
    if opts.interrupted:
        preserve(opts.interrupted, True)
    check(True)
    if not opts.interrupted:
        if opts.publish:
            preserve(opts.publish, False)
        check(False)
