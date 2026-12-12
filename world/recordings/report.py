"""Publish or replay all guest and WebAssembly decisions from a fixed set of labelled clips."""

import argparse
import csv
import gzip
import io
import json
import math
import struct
import subprocess
import sys
from collections import Counter
from itertools import groupby
from pathlib import Path

from sources import CC0, EXAMPLES, GROUPS, HASH, LOCK, OUT, REV, ROOT, dump, sha

HERE = Path(__file__).resolve().parent
FIELD = ROOT / "docs/evidence/field"
SITE = ROOT / "site/listen/recordings"
TAPE = FIELD / "recordings.bin.gz"
REPORT = FIELD / "recordings.json"
CSV = FIELD / "recordings.csv"
HEADER = struct.Struct("<4I4d")
MODES = ["default", "quiet", "horn"]
sys.path.insert(0, str(ROOT / "tests"))
from detector_identity import identity


def read(path):
    return json.loads(path.read_bytes())


def record(path, body):
    if path.exists():
        assert path.read_bytes() == body, f"Retaining a different {path}"
    else:
        with path.open("xb") as f:
            f.write(body)


def inputs():
    lock = read(LOCK)
    assert lock["revision"] == REV and lock["labels"] == HASH and lock["examples"] == EXAMPLES
    selection = lock["selection"]
    assert len(selection) == len({c["id"] for c in selection}) == 288
    assert Counter(c["group"] for c in selection) == GROUPS
    for clip in selection:
        assert clip["license"] == CC0 and clip["by"] and isinstance(clip["id"], int)
        assert clip["original"] == f"https://freesound.org/s/{clip['id']}/"
        assert clip["group"] == next(t for t in GROUPS if t in clip["labels"])
    return selection


def pack(*, install_examples):
    guest = read(OUT / "guest.json")
    signals = read(OUT / "inputs.json")
    qnx = (OUT / "guest.bin").read_bytes()
    web = (OUT / "web.bin").read_bytes()
    assert len(qnx) == len(web)
    data = (OUT / "inputs.bin").read_bytes()
    assert sha(data) == signals["input_sha256"]
    source = io.BytesIO(data)
    if install_examples:
        SITE.mkdir(parents=True, exist_ok=True)
    for clip, rule in zip(inputs(), signals["clips"], strict=True):
        sid, frames = struct.unpack("<II", source.read(8))
        assert sid == clip["id"] == rule["id"] and frames == rule["frames"]
        pcm = source.read(frames * 2)
        assert len(pcm) == frames * 2 and sha(pcm) == rule["pcm_sha256"]
        if sid in EXAMPLES:
            sample = SITE / f"{sid}.pcm"
            if install_examples:
                record(sample, pcm)
            else:
                assert sample.read_bytes() == pcm
    assert not source.read(1)
    proof = {
        "format": "earshot-recordings-v1",
        "guest": guest,
        "signals": signals,
        "web_sha256": sha(web),
    }
    return gzip.compress(
        json.dumps(proof, allow_nan=False).encode() + b"\n" + qnx + web, compresslevel=9, mtime=0
    )


def unpack(tape):
    header, data = gzip.decompress(tape).split(b"\n", 1)
    proof = json.loads(header)
    assert proof["format"] == "earshot-recordings-v1"
    guest = proof["guest"]
    signals = proof["signals"]
    assert guest["input_sha256"] == signals["input_sha256"]
    assert guest["role"] == "QNX earshot_ai_t uid=65534 gid=65534"
    assert guest["deployment"]["guest"] == "QNX 8.0.0 QEMU_virt"
    assert guest["deployment"]["app"] == sha((FIELD / "build.json").read_bytes())
    assert guest["deployment"]["count"] == len(read(FIELD / "build.json")["deployed"])
    detector = identity()
    assert detector == read(FIELD / "alarm_plan.json")["source"]
    paths = [
        LOCK,
        HERE / "PROTOCOL.md",
        HERE / "build.sh",
        HERE / "probe.c",
        HERE / "measure.py",
        HERE / "replay.cjs",
        HERE / "sources.py",
        ROOT / "web/core.c",
        ROOT / "site/listen/earshot.wasm",
        ROOT / "site/listen/recorded-core.js",
        ROOT / "site/listen/dsp.js",
    ]
    assert guest["probe"]["source"] == detector | {
        str(p.relative_to(ROOT)): sha(p.read_bytes()) for p in paths
    }
    assert len(data) % 2 == 0
    qnx, web = data[: len(data) // 2], data[len(data) // 2 :]
    assert sha(qnx) == guest["responses_sha256"] and sha(web) == proof["web_sha256"]
    assert qnx[:4] == web[:4] == b"EAR1"
    return guest, signals, io.BytesIO(qnx[4:]), io.BytesIO(web[4:])


def trial(stream, clip, i):
    header = stream.read(HEADER.size)
    sid, n, k, mode, input_energy, open_energy, output_energy, peak = HEADER.unpack(header)
    assert sid == clip["id"] and n == clip["frames"] and n > 0 and k == (n + 95) // 96 and mode == i
    assert input_energy == clip["sum_squares"] / (262144 if mode == 1 else 32768) ** 2
    assert (
        0 <= open_energy <= input_energy
        and 0 <= peak <= 0.50119
        and 0 <= output_energy <= n * peak**2 + 1e-8
    )
    codes = stream.read(k)
    assert len(codes) == k and max(codes) <= 5
    return (
        codes,
        header + codes,
        {"input": input_energy, "opened": open_energy, "output": output_energy, "peak": peak},
    )


def summarize(values):
    return {
        "files": len(values),
        "open": sum(r["opened"] > 0 for r in values),
        "siren": sum(r["siren"] > 0 for r in values),
        "horn": sum(r["horn"] > 0 for r in values),
        "three": sum(r["three"] > 0 for r in values),
        "four": sum(r["four"] > 0 for r in values),
        "unclassified": sum(r["unclassified"] > 0 for r in values),
        "same_energy_or_more": sum(r["change_db"] is not None and r["change_db"] >= 0 for r in values),
        "blocks": sum(r["blocks"] for r in values),
        "web_differences": sum(r["web_differences"] for r in values),
    }


def describe(codes, other, levels):
    first = next((i for i, c in enumerate(codes) if c), None)
    change = None
    if levels["input"] > 0 and levels["output"] > 0:
        change = 10 * math.log10(levels["output"] / levels["input"])
    return {
        "blocks": len(codes),
        "opened": len(codes) - codes.count(0),
        "siren": codes.count(1),
        "three": codes.count(2),
        "four": codes.count(3),
        "horn": codes.count(4),
        "unclassified": codes.count(5),
        "first_end_ms": None if first is None else (first + 1) * 6,
        "open_energy_fraction": levels["opened"] / levels["input"] if levels["input"] else None,
        "change_db": change,
        "sample_peak": levels["peak"],
        "web_differences": sum(x != y for x, y in zip(codes, other, strict=True)),
    }


def runs(codes):
    return [[k, len(list(rows))] for k, rows in groupby(codes)]


def report(tape):
    guest, signals, qnx, web = unpack(tape)
    samples = {}
    verified = bytearray(b"EAR1")
    check = bytearray()
    rows = []
    for clip, entry in zip(inputs(), signals["clips"], strict=True):
        sid = clip["id"]
        assert sid == entry["id"]
        if sid in EXAMPLES:
            signal = (SITE / f"{sid}.pcm").read_bytes()
            assert len(signal) == entry["frames"] * 2 and sha(signal) == entry["pcm_sha256"]
            assert sum(x * x for (x,) in struct.iter_unpack("<h", signal)) == entry["sum_squares"]
            check.extend(struct.pack("<II", sid, entry["frames"]) + signal)
            samples[sid] = dict(clip, frames=entry["frames"], sha256=entry["pcm_sha256"], trials=[])
        for i, mode in enumerate(MODES):
            codes, _, levels = trial(qnx, entry, i)
            other, raw, portable = trial(web, entry, i)
            row = describe(codes, other, levels)
            rows.append(
                dict(
                    id=sid,
                    group=clip["group"],
                    condition=mode,
                    frames=entry["frames"],
                    source=clip["original"],
                    **row,
                    original_sha256=entry["original_sha256"],
                    pcm_sha256=entry["pcm_sha256"],
                )
            )
            if sid in EXAMPLES:
                verified.extend(raw)
                samples[sid]["trials"].append(
                    dict(**row, guest=runs(codes), web=runs(other), energy=portable)
                )
    assert not qnx.read(1) and not web.read(1)
    assert len(rows) == 864
    combined = {}
    for mode in MODES:
        values = [r for r in rows if r["condition"] == mode]
        combined[mode] = {
            "all": summarize(values),
            "groups": {k: summarize([r for r in values if r["group"] == k]) for k in GROUPS},
        }
    proof = {
        "recording_sha256": sha(tape),
        "probe_sha256": guest["probe"]["binary"],
        "adapter_sha256": guest["probe"]["source"]["web/core.c"],
        "files": len(inputs()),
        "conditions": combined,
        "seconds": sum(s["frames"] for s in signals["clips"]) / 16000,
        "samples": [samples[k] for k in EXAMPLES],
    }
    data = io.StringIO()
    w = csv.DictWriter(data, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return proof, data.getvalue().encode(), bytes(check), bytes(verified)


def verify_samples(data, expected):
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as name:
        file = Path(name) / "samples.bin"
        file.write_bytes(data)
        generated = subprocess.check_output(["node", HERE / "replay.cjs", file], cwd=ROOT, timeout=120)
        # Floating-point sums are compared independently of the decision byte stream.
        ref, observed = io.BytesIO(expected), io.BytesIO(generated)
        assert ref.read(4) == observed.read(4) == b"EAR1"
        for _ in range(len(EXAMPLES) * 3):
            a, b = [HEADER.unpack(x.read(HEADER.size)) for x in (ref, observed)]
            assert a[:4] == b[:4]
            assert all(math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-12) for x, y in zip(a[4:], b[4:]))
            assert ref.read(a[2]) == observed.read(b[2])
        assert not ref.read(1) and not observed.read(1)


def compare(first, repeat):
    old, a, qnx_a, web_a = unpack(first)
    new, b, qnx_b, web_b = unpack(repeat)
    assert a == b and old["probe"]["source"] == new["probe"]["source"]
    for label, pair in (("QNX", (qnx_a, qnx_b)), ("WebAssembly", (web_a, web_b))):
        checked = 0
        for entry in a["clips"]:
            for i, mode in enumerate(MODES):
                x, y = [trial(stream, entry, i) for stream in pair]
                if x[0] != y[0]:
                    raise ValueError(f"{label} decision changed in {entry['id']} ({mode})")
                for key, value in x[2].items():
                    if not math.isclose(value, y[2][key], rel_tol=1e-9, abs_tol=1e-12):
                        raise ValueError(f"{label} {key} changed in {entry['id']} ({mode})")
                checked += len(x[0])
        assert all(not stream.read(1) for stream in pair)
        print(label, checked, "decisions and all signal levels agree with the published test.")
    for label, meta in (("Original", old), ("New", new)):
        print(label, "probe", meta["probe"]["binary"], "controller", meta["deployment"]["controller"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--publish", action="store_true")
    action.add_argument("--check", action="store_true")
    action.add_argument("--compare", action="store_true", help="Compare local capture to the public log")
    opt = cli.parse_args()
    if not __debug__:
        cli.error("Enable assertions")
    archive = pack(install_examples=True) if opt.publish else TAPE.read_bytes()
    if opt.compare:
        compare(archive, pack(install_examples=False))
    details, rows, data, recorded = report(archive)
    verify_samples(data, recorded)
    if opt.publish:
        record(TAPE, archive)
        record(REPORT, dump(details).encode())
        record(CSV, rows)
    assert json.loads(REPORT.read_bytes()) == details and CSV.read_bytes() == rows
    for mode, condition in details["conditions"].items():
        print(mode, condition["all"])
        print([(k, g["siren"], g["horn"], g["open"]) for k, g in condition["groups"].items()])
    print("Verified 288 clips, 864 runs, every decision and 24 local replays.")
