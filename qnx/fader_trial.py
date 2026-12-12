"""Collect independent, paired QNX gain measurements. No microphone or loudspeaker."""

import argparse
import csv
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

import numpy as np
import soundfile as sf
from acceptance import ROOT, SSH
from build_record import RECORD, check, verify_guest
from fader_math import ORDERS, RATE, N, fit, moments
from guest_contract import stream
from hearing_trial import guest, ready, trace
from low_delay import audio_network

SOURCES = ROOT / "models/out/faders"
OUTPUT = ROOT / "bridge/out/faders"
FIELD = ROOT / "docs/evidence/field"
PRESETS = ("cafe", "street", "focus", "home", "nature", "raw")
ROOMS = ("kitchen", "park")
KEYS = ("g_voice_db", "g_rest_db", "preset", "gains", "tracks", "horn", "profile")


def read(file):
    return json.loads(file.read_text())


def write(file, document):
    raw = json.dumps(document, separators=(",", ":"), allow_nan=False)
    with file.open("x") as f:
        f.write(raw + "\n")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(samples):
    return sha(samples.astype("<f4", copy=False).tobytes())


def load(file, shape, expected):
    pcm, rate = sf.read(file, dtype="float32")
    assert rate == RATE and pcm.shape == shape and np.isfinite(pcm).all()
    assert digest(pcm) == expected, file
    return pcm


def prepared():
    assert not check() and SSH[2] == "2222"
    state = ready()
    assert state["preset"] == "cafe" and state["profile"] == "normal"
    assert not state["horn"] and not state["tracks"] and not state["streaming"]
    expected = read(RECORD)["deployed"]
    # Presentation-only changes have their own identity on the developer guest.
    expected["index.html"] = sha((ROOT / "phone/index.html").read_bytes())
    target = verify_guest(SSH, expected)
    assert target.startswith("QNX 8.0")
    return {
        "guest": target,
        "count": len(expected),
        "app": sha(RECORD.read_bytes()),
        "controller": expected["index.html"],
    }


def configure(preset, index=None, gain=None):
    assert preset in PRESETS
    cmd = f"echo off >/dev/earshot/tracks && echo {preset} >/dev/earshot/preset"
    if index is not None:
        assert type(index) is int and index in range(20) and gain in (-6, 0, 6) and preset == "raw"
        cmd += f" && echo on >/dev/earshot/tracks && echo '{index} {gain}' >/dev/earshot/tracks"
    guest(cmd)
    before = ready()
    assert not before["horn"] and before["profile"] == "normal"
    if index is not None:
        assert before["tracks"] and before["gains"] == [gain if j == index else 0 for j in range(20)]
    else:
        assert before["preset"] == preset and before["tracks"] == (preset == "nature")
    return before


def collect(x, before, folder):
    output = stream(x)
    after = ready()
    n = len(x) // 96
    assert output.shape == (n, 192) and n * 96 == len(x)
    assert all(
        before[k] == after[k]
        for k in (*KEYS, "ai_pid", "small_pid", "tx_drops", "trace_lost", "action_serial")
    )
    rows, fresh = trace(before, after, n)
    assert len(rows) - n == sum(r["host_repeat"] for r in rows)
    assert len({r["session"] for r in rows}) == 1 and len(fresh) == n
    peak = np.max(abs(output), axis=1)
    assert np.allclose(peak, [r["peak"] for r in fresh], rtol=1e-5, atol=1e-8)
    assert after["source_blocks"] - before["source_blocks"] == n
    pcm = output.reshape(-1, 2)
    sf.write(folder / "out.wav", pcm, RATE, subtype="FLOAT")
    write(folder / "trace.json", rows)
    write(folder / "start.json", before)
    write(folder / "end.json", after)
    summary = {
        "session": rows[0]["session"],
        "first_tick": rows[0]["id"],
        "start_ns": rows[0]["arrival_ns"],
        "finish_ns": rows[-1]["finish_ns"],
        "settings": {k: before[k] for k in KEYS},
        "source_blocks": n,
        "held": len(rows) - n,
        "zero": int((peak == 0).sum()),
        "peak": float(peak.max()),
        "ladder": dict(Counter(["raw", "small", "big"][r["ladder"]] for r in fresh)),
        "override": sum(bool(r["safety"]) for r in fresh),
        "unstamped": sum(not r["safety_ready_ns"] for r in fresh),
        "late": int((np.diff([r["finish_ns"] for r in rows]) > 12_000_000).sum()),
        "input_sha256": digest(x),
        "output_sha256": digest(pcm),
        "trace_sha256": sha((folder / "trace.json").read_bytes()),
    }
    write(folder / "result.json", summary)
    return summary, pcm


def take(x, base, preset, index=None, gain=None):
    base.mkdir(parents=True, exist_ok=True)
    attempts = sorted(base.glob("take-*"))
    if attempts and (attempts[-1] / "result.json").is_file():
        folder = attempts[-1]
        summary = read(folder / "result.json")
        assert digest(x) == summary["input_sha256"]
        assert sha((folder / "trace.json").read_bytes()) == summary["trace_sha256"]
        return summary, load(folder / "out.wav", x.shape, summary["output_sha256"])
    if any((p / "result.json").exists() for p in attempts) or len(attempts) > 1:
        raise RuntimeError(f"Inspect earlier incomplete acquisitions in {base}")
    folder = base / f"take-{len(attempts) + 1}"
    folder.mkdir()
    try:
        return collect(x, configure(preset, index, gain), folder)
    except BaseException as exc:
        write(folder / "failed.json", {"reason": type(exc).__name__})
        raise


def sweep(folder, limit):
    manifest = read(SOURCES / "inputs.json")
    assert len(manifest["scenes"]) == 100 and len(manifest["labels"]) == 20
    for i, info in enumerate(manifest["scenes"][:limit]):
        seed, index = info["seed"], info["target"]
        assert seed == 610420 + i and index == info["draw"][0]
        x = load(SOURCES / f"{seed}.wav", (N, 2), info["sha256"])
        t = load(SOURCES / f"{seed}-stem.wav", (N,), info["reference_sha256"])
        assert np.max(abs(x)) <= 0.700001
        row = folder / str(seed)
        order = ORDERS[i % 6]
        outputs, runs = {}, {}
        for gain in order:
            part = row / str(gain)
            result, y = take(x, part, "raw", index, gain)
            runs[str(gain)] = {"failed": len(list(part.glob("take-*"))) - 1, **result}
            outputs[gain] = y
        table = moments(x, t, outputs)
        outcome = fit(table)
        report = {"input": info, "order": list(order), "runs": runs, "moments": table}
        p = row / "record.json"
        if p.exists():
            assert read(p) == report
        else:
            write(p, report)
        print(
            i + 1,
            seed,
            manifest["labels"][index],
            [round(outcome[k]["target_db"], 2) for k in ("-6", "6")],
            [runs[str(g)]["held"] for g in order],
            flush=True,
        )


def presets(folder):
    with (FIELD / "scenes.csv").open() as f:
        sources = {r["scene"]: r for r in csv.DictReader(f)}
    for name in ROOMS:
        path = ROOT / "world/out" / name / "mix_binaural.wav"
        x = load(path, (RATE * 30, 2), sources[name]["input_pcm_sha256"])[: 6 * RATE]
        for preset in PRESETS:
            result, _ = take(x, folder / name / preset, preset)
            print(name, preset, result["ladder"], result["held"], "holds", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke", action="store_true", help="One complete mixture, stored separately")
    p.add_argument("--presets", action="store_true")
    args = p.parse_args()
    if not __debug__ or args.smoke and args.presets:
        p.error("Choose only one mode, with assertions enabled")
    OUTPUT.mkdir(exist_ok=True, parents=True)
    root = Path(tempfile.mkdtemp(dir=OUTPUT, prefix="trial-")) if args.smoke else OUTPUT
    stamp = root / "identity.json"
    initial = prepared()
    if stamp.exists():
        assert read(stamp) == initial
    else:
        write(stamp, initial)
    with audio_network():
        try:
            if args.presets:
                presets(root)
            else:
                sweep(root, 1 if args.smoke else 100)
        finally:
            configure("cafe")
    assert prepared() == initial


if __name__ == "__main__":
    main()
