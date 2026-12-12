"""Export a guided replay from one unedited kitchen run on the development guest."""

import argparse
import gzip
import hashlib
import io
import itertools
import json
import re
import struct
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "video/out/entry/sources"
SITE = ROOT / "site"
PUBLIC = SITE / "listen/controller"
N = 6500
KEYS = [
    "source_sessions",
    "source_blocks",
    "blocks",
    "preset",
    "profile",
    "g_voice_db",
    "g_rest_db",
    "tracks",
    "ai_pid",
    "ai_ready_pid",
    "small_pid",
    "action_serial",
]
SELECTORS = [
    '[data-quick="voice"][data-val="6"]',
    '[data-quick="rest"][data-val="-20"]',
    '[data-preset="nature"]',
    '[data-preset="cafe"]',
    '[data-tab="fit"]',
    '[data-profile="mild"]',
    '[data-profile="sloping"]',
    '[data-profile="moderate"]',
    '[data-tab="chaos"]',
    '[data-chaos="kill_ai"]',
    '[data-chaos="kill_ai"]',
]


def read(p):
    return json.loads(p.read_bytes())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dump(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()


def copy_from_film():
    pointer = read(SOURCE / "take.json")
    assert re.fullmatch(r"guest-\d{8}T\d{6}\.\d{6}Z", pointer["folder"])
    d = SOURCE / pointer["folder"]
    assert sha((d / "record.json").read_bytes()) == pointer["sha256"]
    meta = read(d / "record.json")
    assert meta["blocks"] == N
    for filename in (
        "phone/take.json",
        "trace.jsonl",
        "summary.json",
        "build.json",
        "in.wav",
        "out.wav",
    ):
        assert sha((d / filename).read_bytes()) == meta["hashes"][filename]
    summary = read(d / "summary.json")
    assert not any(summary[k] for k in ["mic", "playback_enabled", "seq_errors", "error"])
    assert summary["sent"] == summary["received"] == N
    cam = read(d / "phone/take.json")
    assert cam["viewport"] == [390, 844] and cam["dpr"] == 2 and cam["engine"] == "onnxruntime"
    assert cam["start"] == meta["session"] and len(cam["frames"]) == meta["frames"]
    assert cam["events"] == meta["observed_taps"]
    content = {k: (d / k).read_bytes() for k in ["in.wav", "out.wav"]}
    content["trace.jsonl.gz"] = gzip.compress(
        (d / "trace.jsonl").read_bytes(), compresslevel=7, mtime=0
    )
    steps = []
    for i, e in enumerate(cam["events"]):
        # Keep uncropped, full device-pixel screenshots. Use only capture
        # windows wholly before the press or well after acknowledgement.
        first = max((r for r in cam["frames"] if r["close"] <= e["tap"]), key=lambda a: a["close"])
        last = min(
            (r for r in cam["frames"] if r["open"] >= e["done"] + (0.85 if i == 10 else 0.42)),
            key=lambda a: a["open"],
        )
        event = dict(e)
        for which, r in [("prior", first), ("settled", last)]:
            f = f"step-{i + 1:02}-{which}.png"
            assert re.fullmatch(r"[0-9]{5}\.png", r["name"])
            content[f] = (d / "phone" / r["name"]).read_bytes()
            assert sha(content[f]) == r["sha256"]
            event[which] = {**r, "file": f}
        steps.append(event)
    content["capture.json"] = dump(
        {
            "record_sha256": pointer["sha256"],
            "app": meta["app"],
            "session": meta["session"],
            "counters": meta["counters_before"],
            "restart": meta["restart"],
            "hashes": meta["hashes"],
            "held": meta["held"],
            "origin": cam["origin"],
            "steps": steps,
            "last": {k: cam["readings"][-1]["state"][k] for k in KEYS},
        }
    )
    return content


def analyze(files):
    c = json.loads(files["capture.json"])
    assert c["app"]["controller"] == sha((ROOT / "phone/index.html").read_bytes())
    assert c["app"]["app"] == sha((ROOT / "docs/evidence/field/build.json").read_bytes())
    assert c["app"]["guest"] == "QNX 8.0.0 QEMU_virt"
    assert c["app"]["count"] == len(read(ROOT / "docs/evidence/field/build.json")["deployed"])
    steps, base, restart = c["steps"], c["counters"], c["restart"]
    assert [e["selector"] for e in steps] == SELECTORS
    assert 1 < restart["main"] != restart["replacement"] > 1
    assert restart["backup"] not in (restart["main"], restart["replacement"])
    assert base["action_serial"] + 1 == restart["serial"]
    assert 0 < steps[-1]["tap"] - steps[-2]["tap"] < 4
    marks = []
    for i, e in enumerate(steps):
        before, after = e["before"], e["after"]
        assert 0 < e["x"] < 390 and 0 < e["y"] < 844
        assert 0 < e["width"] <= 390 and 0 < e["height"] <= 844
        assert e["prior"]["open"] <= e["prior"]["close"] <= e["tap"] <= e["done"]
        assert e["tap"] - e["prior"]["close"] < 0.7
        assert e["done"] < e["settled"]["open"] <= e["settled"]["close"] <= e["done"] + 2
        if i:
            assert steps[i - 1]["settled"]["close"] < e["tap"]
            assert steps[i - 1]["after"]["source_blocks"] <= before["source_blocks"]
        for key in ("prior", "settled"):
            frame = e[key]
            assert frame["file"] == f"step-{i + 1:02}-{key}.png"
            body = files[frame["file"]]
            assert sha(body) == frame["sha256"] and body[:8] == b"\x89PNG\r\n\x1a\n"
            assert struct.unpack(">II", body[16:24]) == (780, 1688)
        for r in (before, after):
            assert set(r) == set(KEYS)
            assert r["source_sessions"] == c["session"] and r["small_pid"] == restart["backup"]
            if r is before or i < 10:
                assert r["ai_pid"] == restart["main"] and r["action_serial"] == base["action_serial"]
        if "expected" in e:
            assert e["tap"] <= e["accepted"] <= e["done"]
            assert e["expected"].items() <= after.items()
        lo = before["source_blocks"] - base["source_blocks"]
        hi = after["source_blocks"] - base["source_blocks"]
        assert 0 < lo <= hi < N and hi - lo < 200
        marks.append([lo, hi])
    assert steps[0]["before"]["preset"] == "raw"
    assert steps[0]["after"]["g_voice_db"] == 6 and steps[1]["after"]["g_rest_db"] == -20
    assert steps[2]["after"]["preset"] == "nature" and steps[2]["after"]["tracks"] == 1
    # Café resets the gains without toggling multitrack off (qnx/src/common.c).
    cafe = steps[3]["after"]
    assert cafe["preset"] == "cafe" and cafe["tracks"] == 1
    assert cafe["g_voice_db"] == 6 and cafe["g_rest_db"] == -20
    assert [s["after"]["profile"] for s in steps[5:8]] == ["mild", "sloping", "moderate"]
    assert steps[10]["after"]["action_serial"] == restart["serial"]
    # Validate the new worker using a separate final status sample. A
    # successful acknowledgement alone can occur before its replacement.
    final = c["last"]
    assert final["source_sessions"] == c["session"]
    assert final["action_serial"] == restart["serial"] and final["small_pid"] == restart["backup"]
    assert final["ai_pid"] == final["ai_ready_pid"] == restart["replacement"]
    trace = gzip.decompress(files["trace.jsonl.gz"])
    assert sha(trace) == c["hashes"]["trace.jsonl"]
    rows = [json.loads(s) for s in trace.splitlines()]
    assert len(rows) == N + c["held"]
    fresh = []
    previous = 0
    long = []
    for j, r in enumerate(rows):
        assert r["session"] == c["session"] and r["id"] == base["blocks"] + 1 + j
        assert r["host_repeat"] in (0, 1) and r["seq"] == len(fresh) - r["host_repeat"] >= 0
        assert r["ladder"] in (0, 1, 2) and 0 <= r["safety"] <= 6
        assert r["finish_ns"] > previous
        if previous and r["finish_ns"] - previous > 12000000:
            long.append([r["seq"], r["finish_ns"] - previous])
        previous = r["finish_ns"]
        if not r["host_repeat"]:
            fresh.append(r)
    assert len(fresh) == N
    for name in ("in.wav", "out.wav"):
        assert sha(files[name]) == c["hashes"][name]
        x, sr = sf.read(io.BytesIO(files[name]), dtype="float32")
        assert sr == 16000 and x.shape == (N * 96, 2) and np.isfinite(x).all()
        assert abs(x).max() <= 1
    peak = abs(x).reshape(N, -1).max(axis=1)
    assert (peak <= 0.501188).all()
    np.testing.assert_array_equal(peak, np.array([r["peak"] for r in fresh], dtype="f4"))
    lane = "".join(str(r["ladder"]) for r in fresh)
    at = next(r["seq"] for r in fresh if r["finish_ns"] >= restart["request_ns"])
    assert marks[-1][0] - 3 <= at <= marks[-1][1] + 3
    recovery = None
    fallback = next((i for i in range(at, min(at + 100, N)) if lane[i] != "2"), None)
    if fallback is not None:
        idx = lane.find("2", fallback)
        recovery = idx if idx >= 0 else None
    starts = [0] + [(prev[1] + now[0]) // 2 for prev, now in itertools.pairwise(marks)] + [N]
    blocks = []
    for i, s in enumerate(steps):
        a, b = starts[i : i + 2]
        assert a <= marks[i][0] <= marks[i][1] < b
        blocks.append(
            {
                "start": a,
                "end": b,
                "bracket": marks[i],
                "marker": at if i == 10 else marks[i][1],
                "x": s["x"],
                "y": s["y"],
                "width": s["width"],
                "height": s["height"],
                "before": s["prior"]["file"],
                "after": s["settled"]["file"],
            }
        )
    return {
        "blocks": N,
        "session": c["session"],
        "held": c["held"],
        "silent": int(sum(peak == 0)),
        "late": long,
        "restart": restart,
        "stop": at,
        "fallback": fallback,
        "back": recovery,
        "routes": lane,
        "peaks": np.rint(peak.astype(float)*65535).astype(int).tolist(),
        "override": "".join(str(r["safety"]) for r in fresh),
        "steps": blocks,
        "files": {
            k: {"path": "listen/controller/" + k, "sha256": sha(v), "bytes": len(v)}
            for k, v in sorted(files.items())
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run with assertions enabled")
    if args.publish:
        files = copy_from_film()
        result = analyze(files)
        PUBLIC.mkdir(exist_ok=False)
        for name, raw in files.items():
            (PUBLIC / name).write_bytes(raw)
        (PUBLIC / "index.json").write_bytes(dump(result))
    files = {p.name: p.read_bytes() for p in PUBLIC.iterdir() if p.name != "index.json"}
    assert len(files) == 26 and all(b"/Users/" not in files[k] for k in ["capture.json"])
    result = analyze(files)
    assert (PUBLIC / "index.json").read_bytes() == dump(result)
    print(
        "Verified 11 taps, 22 full screenshots, 6,500 pairs of stereo blocks, one restart and",
        len(result["late"]),
        "intervals over 12 ms. Stop and fallback",
        result["stop"],
        result["fallback"],
        result["back"],
    )


if __name__ == "__main__":
    main()
