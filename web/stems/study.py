"""Test the browser's 20-channel engine. Recompute decisions from the published measurements."""

import argparse
import base64
import csv
import hashlib
import json
import math
import platform
import re
import subprocess
import sys
import zlib
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "core/out/stems"
FIELD = ROOT / "docs/evidence/field"
PACK = ROOT / "site/audio/studio"
PUBLIC = FIELD / "browser_studio.json"
SOURCES = [
    "web/stems/PROTOCOL.md",
    "web/stems/render.cjs",
    "web/stems/reference.py",
    "web/stems/bank.c",
    "web/stems/build.sh",
    "web/stems/layout.py",
    "web/voice_layout.py",
    "web/voice_speed/packed.c",
    "models/c_infer/export_weights.py",
    "models/c_infer/earshot.c",
    "models/c_infer/earshot.h",
    "models/c_infer/native_cells.h",
    "models/agc.h",
    "models/common.py",
    "models/agc.py",
    "models/balanced.py",
    "models/app_inputs.json",
    "site/listen/bank-core.js",
    "site/listen/bank-worker.js",
    "site/listen/audio.js",
    "site/listen/bank.wasm",
    "site/listen/models/big5.json",
    "site/listen/models/big5.layout",
    "site/listen/models/fourier.dft",
    "docs/evidence/full/studio.json",
    "site/audio/studio/index.json",
    "bridge/studio.py",
    "qnx/src/studio.c",
    "qnx/build_record.py",
    "docs/evidence/field/build.json",
    "docs/evidence/field/scenes.csv",
    "docs/evidence/field/bank_parity.json",
]
GUEST = ("earshot-studio", "models/big/big5-last.onnx", "lib/libonnxruntime.so.1.24.4")
GROUPS = [[2, 3, 13, 16, 17], [0, 1, 4, 8, 9], [5, 6, 10, 11, 12], [7, 14, 15, 18, 19]]


def read(p):
    return json.loads(p.read_bytes())


def sha(b):
    return hashlib.sha256(b).hexdigest()


def put(path, row):
    with path.open("x") as f:
        f.write(json.dumps(row, indent=2, allow_nan=False) + "\n")


def checked(p):
    q = Path(p).resolve()
    assert q.parent == BASE and q.is_dir()
    return q


def sources():
    return {n: sha((ROOT / n).read_bytes()) for n in SOURCES}


def rooms():
    catalog = read(ROOT / "docs/evidence/full/studio.json")
    ids = {
        r["scene"]: r["input_pcm_sha256"]
        for r in csv.DictReader((FIELD / "scenes.csv").read_text().splitlines())
    }
    assert len(catalog) == 30
    for i, (name, info) in enumerate(catalog.items()):
        assert re.fullmatch("[a-z0-9_]+", name)
        assert info["input"].startswith(f"scene_{i:04d}_")
        yield name, info, ids[info["input"]]


def original(info, source):
    raw = ROOT / "world/out/eval" / info["input"] / "mix_binaural.wav"
    data, rate = sf.read(raw, dtype="float32")
    assert rate == 16000 and data.shape == (96000, 2)
    assert sha(data.tobytes()) == source
    return data


def record():
    sys.path[:0] = [str(ROOT / "bridge"), str(ROOT / "qnx")]
    import studio
    from build_record import verify_guest

    now = datetime.now(UTC)
    folder = BASE / (now.strftime("%Y%m%dT%H%M%S.%fZ") + "-bank")
    folder.mkdir(mode=0o700, parents=True, exist_ok=False)
    print("Retaining", folder.relative_to(ROOT), flush=True)
    reference = list(rooms())[3]
    assert reference[0] == "park"
    data = original(*reference[1:])[:48000].copy()
    data.tofile(folder / "input.f32")
    expected = read(FIELD / "build.json")["deployed"]
    files = {name: expected[name] for name in GUEST}
    guest = verify_guest(studio.SSH[:-1], files)
    assert "QNX" in guest
    meta = {
        "started": now.isoformat(),
        "sources": sources(),
        "guest": guest,
        "files": files,
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "arch": platform.machine(),
    }
    put(folder / "identity.json", meta)
    print("Verified guest. Reading 500 blocks plus flush", flush=True)
    q = studio.estimate(data)
    assert q.shape == (20, 48000) and q.dtype == np.float32
    q.tofile(folder / "qnx.f32")
    subprocess.run(
        ["models/.venv/bin/python", "-B", "web/stems/reference.py", folder], check=True, cwd=ROOT
    )
    subprocess.run(["node", "web/stems/render.cjs", "--batch", folder], check=True, cwd=ROOT)
    put(folder / "finish.json", {"finished": datetime.now(UTC).isoformat()})
    summary = measure(folder)
    put(folder / "analysis.json", summary)
    print(json.dumps(decide(summary), indent=2))


def stats(x, reference):
    assert x.shape == reference.shape and np.isfinite(x).all() and np.isfinite(reference).all()
    delta = x.astype(np.float64) - reference
    return {
        "peak": np.max(np.abs(delta), axis=1).tolist(),
        "error_energy": np.sum(delta**2, axis=1).tolist(),
        "signal_energy": np.sum(reference.astype(np.float64) ** 2, axis=1).tolist(),
    }


def db(s, e):
    return 10 * math.log10(max(s, 1e-30) / max(e, 1e-30))


def totals(row, count, frames):
    assert set(row) == {"peak", "error_energy", "signal_energy"}
    for values in row.values():
        assert len(values) == count and all(math.isfinite(y) and y >= 0 for y in values)
    for p, e in zip(row["peak"], row["error_energy"], strict=True):
        assert p * p * (1 - 1e-10) <= e <= p * p * frames * (1 + 1e-10)
    a, b = row["signal_energy"], row["error_energy"]
    return {
        "max_abs": max(row["peak"]),
        "snr_db": db(sum(a), sum(b)),
        "channel_snr_db": [round(db(s, e), 6) for s, e in zip(a, b, strict=True)],
    }


def raw(folder, key, frames):
    values = np.fromfile(folder / (key + ".f32"), dtype="<f4").reshape(20, frames)
    assert np.isfinite(values).all()
    return values


def corrections(y, packed, scale):
    # Recover the exact 16-bit comparison without distributing raw float outputs.
    # Keeping sparse index/change pairs makes an independent offline replay small.
    rounded = np.rint(y / scale)
    assert np.all(np.abs(rounded) <= 32767)
    codes = rounded.astype("<i2")
    diff = codes.astype(np.int32) - packed
    changed = np.flatnonzero(diff)
    edits = np.empty(len(changed), dtype=[("at", "<u4"), ("by", "<i2")])
    edits["at"] = changed
    edits["by"] = diff.ravel()[changed]
    assert np.array_equal(edits["by"], diff.ravel()[changed])
    return {
        "restored": sha(codes.tobytes()),
        "changed": np.count_nonzero(diff, axis=1).tolist(),
        "changes_zlib_base64": base64.b64encode(zlib.compress(edits.tobytes())).decode(),
    }


def replay(row, packed, scale):
    raw = base64.b64decode(row["changes_zlib_base64"], validate=True)
    dec = zlib.decompressobj()
    count = sum(row["changed"])
    data = dec.decompress(raw, count * 6 + 1)
    assert len(data) == 6 * count and dec.eof and not (dec.unused_data or dec.unconsumed_tail)
    edits = np.frombuffer(data, dtype=[("at", "<u4"), ("by", "<i2")])
    ii = edits["at"]
    assert np.all(ii[1:] > ii[:-1]) and np.all(ii < packed.size)
    assert np.all(edits["by"] != 0)
    codes = packed.astype(np.int32)
    codes.ravel()[ii] += edits["by"]
    assert np.all(np.abs(codes) <= 32767)
    assert sha(codes.astype("<i2").tobytes()) == row["restored"]
    assert row["changed"] == np.count_nonzero(codes != packed, axis=1).tolist()
    # Half a quantization interval plus the error of a float32 division.
    radius = 0.5 + np.finfo(np.float32).eps * 32768
    peaks = np.max(np.abs(codes - packed), axis=1)
    assert np.all(np.abs(np.asarray(row["stems"]["peak"]) / scale - peaks) <= radius)


def measure(folder):
    log = read(folder / "identity.json")
    assert log["sources"] == sources()
    log.update(read(folder / "finish.json"))
    log["pytorch"] = read(folder / "pytorch.json")
    x = raw(folder, "reference", 48000)
    torch, q = [raw(folder, k, 48000) for k in ("pytorch", "qnx")]
    case = read(folder / "reference.json")
    assert (
        sha((folder / "input.f32").read_bytes()) == case["input"] and sha(x.tobytes()) == case["wasm"]
    )
    log["park"] = {
        "run": case,
        "torch_sha256": sha(torch.tobytes()),
        "qnx_sha256": sha(q.tobytes()),
        "vs_qnx": stats(x, q),
        "vs_pytorch": stats(x, torch),
        "qnx_vs_pytorch": stats(q, torch),
    }
    rows = []
    for name, info, source in rooms():
        data = original(info, source)
        row = read(folder / (name + ".json"))
        packed, rate = sf.read(PACK / (name + ".flac"), dtype="int16")
        assert rate == 16000 and sha(packed.tobytes()) == info["sha256"]
        packed = packed.reshape(22, 96000)
        decoded = packed * info["scale"]
        estimate = raw(folder, name, 96000)
        assert sha(estimate.tobytes()) == row["wasm"]
        assert np.array_equal(np.rint(data.T / info["scale"]), packed[:2])
        row.update(
            name=name,
            pcm16=info["sha256"],
            room=stats(data.T, decoded[:2]),
            stems=stats(estimate, decoded[2:]),
            **corrections(estimate, packed[2:], info["scale"]),
        )
        rows.append(row)
    log["scenes"] = rows
    return log


def decide(log):
    assert log["sources"] == sources() and log["pytorch"]["groups"] == GROUPS
    duration = (
        datetime.fromisoformat(log["finished"]) - datetime.fromisoformat(log["started"])
    ).total_seconds()
    assert duration > 0
    assert log["files"] == {name: read(FIELD / "build.json")["deployed"][name] for name in GUEST}
    assert log["guest"].startswith("QNX") and log["node"].startswith("v")
    pack = read(PACK / "index.json")
    original = read(FIELD / "bank_parity.json")["big5"]
    park = log["park"]
    case = park["run"]
    assert case["scene"] == "scene_0003_park" and case["frames"] == 48000
    for h in (park["torch_sha256"], park["qnx_sha256"], case["input"], case["wasm"]):
        assert re.fullmatch("[0-9a-f]{64}", h)
    measured = totals(park["qnx_vs_pytorch"], 20, 48000)
    assert abs(measured["snr_db"] - original["snr_db"]) < 1e-4
    assert all(
        abs(a - b) < 1e-10
        for a, b in zip(park["qnx_vs_pytorch"]["peak"], original["max_abs_by_channel"], strict=True)
    )
    ref = {k: totals(park["vs_" + k], 20, 48000) for k in ("qnx", "pytorch")}
    passed = all(t["max_abs"] <= 1e-4 and t["snr_db"] >= 60 for t in ref.values())
    times = []
    changed = 0
    peak = -1
    slowest = None
    for (name, info, source), row in zip(rooms(), log["scenes"], strict=True):
        assert row["input"] == row["source"] == source and row["scene"] == info["input"]
        assert row["name"] == name and row["frames"] == 96000
        assert row["pcm16"] == info["sha256"] == pack[name]["pcm"]
        assert re.fullmatch("[0-9a-f]{64}", row["wasm"])
        if name == "park":
            assert case["source"] == source
        stems = totals(row["stems"], 20, 96000)
        source_totals = totals(row["room"], 2, 96000)
        assert source_totals["max_abs"] <= info["scale"] * (0.5 + np.finfo(np.float32).eps * 32768)
        if stems["max_abs"] > peak:
            peak = stems["max_abs"]
            worst = name
            channel = row["stems"]["peak"].index(peak)
        assert len(row["changed"]) == 20 and all(
            type(i) is int and 0 <= i <= 96000 for i in row["changed"]
        )
        packed, rate = sf.read(PACK / (name + ".flac"), dtype="int16")
        assert rate == 16000 and sha(packed.tobytes()) == row["pcm16"]
        replay(row, packed.reshape(22, 96000)[2:], info["scale"])
        changed += sum(row["changed"])
        t = row["elapsed_ms"]
        assert t > 0 and math.isfinite(t)
        if not times or t > max(times):
            slowest = name
        times.append(t)
    assert 0 < case["elapsed_ms"] and (sum(times) + case["elapsed_ms"]) * 0.001 <= duration
    return {
        "numerical_pass": bool(passed and peak <= 1e-4),
        "park": ref,
        "rooms": len(times),
        "estimates": 20 * 96000 * len(times),
        "different_rounded_samples": changed,
        "peak_vs_pack": peak,
        "scene": worst,
        "channel": channel,
        "four_node_workers": {"median_ms": median(times), "max_ms": max(times), "slowest": slowest},
    }


def controls():
    packed = np.zeros((20, 1152), np.int16)
    scale = 2e-5
    for y in (
        packed.astype(np.float32),
        np.linspace(-4.7e-5, 4.7e-5, packed.size, dtype=np.float32).reshape(packed.shape),
    ):
        row = corrections(y, packed, scale)
        row["stems"] = stats(y, packed * scale)
        replay(row, packed, scale)
        for key, bad in (
            ("restored", "AAAA"),
            ("changes_zlib_base64", "AAAA"),
            ("changed", [0] * 19 + [1]),
        ):
            try:
                replay(row | {key: bad}, packed, scale)
            except (AssertionError, zlib.error):
                continue
            raise ValueError("Accepted a damaged " + key)
    print("Verified sparse 16-bit replay and six rejection controls.")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--record", action="store_true")
    group.add_argument("--controls", action="store_true")
    group.add_argument("--inspect", type=checked)
    group.add_argument("--publish", type=checked)
    group.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.controls:
        controls()
        return
    if args.record:
        record()
        return
    if args.check:
        data = read(PUBLIC)
        result = decide(data["measurements"])
        assert result == data["result"]
    else:
        folder = args.inspect or args.publish
        record_data = measure(folder)
        result = decide(record_data)
        if args.publish:
            put(PUBLIC, {"measurements": record_data, "result": result})
    print(json.dumps(result, indent=2))
    if not result["numerical_pass"]:
        raise SystemExit("Keep the existing recorded scenes. Numerical test did not qualify.")


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep assertions enabled")
    main()
