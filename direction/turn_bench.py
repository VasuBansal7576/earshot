"""Compare a raw voice cue with the QNX spatial cue and the deployed decision rule."""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path

import numpy as np
from guest import BIN, helper, infer
from talker.guest_voice import APP, check_voice, checker, manifest
from turn_pcm import align, prep
from turn_scenes import SPLITS, scenes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models"))
import follow
from fetch_voice import FILES
from follow_rule import choose, original
from voice import Voice, normalized

OUT = ROOT / "direction/out/turn"
HOST = ROOT / "direction/out/front-host"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(pcm):
    return sha(np.asarray(pcm, dtype="<f4", order="C").tobytes())


def sisnr(y, ref):
    x = ref.astype("d") - ref.mean(dtype="d")
    z = y.astype("d") - y.mean(dtype="d")
    target = x * (x @ z) / (x @ x + 1.0e-18)
    return float(10 * np.log10((target @ target + 1.0e-18) / ((z - target) @ (z - target) + 1.0e-18)))


def host(stereo):
    padded = prep(stereo)
    proc = subprocess.run([HOST, "stream"], input=padded.tobytes(), capture_output=True, check=True)
    raw = np.frombuffer(proc.stdout, dtype="<f4")
    assert len(raw) == len(padded) and np.isfinite(raw).all() and not np.any(raw[:64])
    return align(stereo, raw)


def spatial(view, program):
    stereo = view.stereo
    x = stereo.mean(axis=1)
    y = host(stereo)
    diff = None
    if program:
        result = align(stereo, infer(program, prep(stereo)))
        diff = float(abs(y - result).max())
        assert diff < 1.0e-5
        y = result
    reference = view.references[0]
    evidence = {
        "room": digest(stereo),
        "front": digest(y),
        "max_abs": diff,
        "front_change_db": sisnr(y, reference) - sisnr(x, reference),
    }
    return x, y, evidence


def one(model, program, voice, info, cue, present, absent):
    start = time.monotonic()
    a, b, evidence = spatial(cue, program)
    identity = follow.features(model, a, b)
    record = {"scene": info, "first": evidence}
    for name, view in (("present", present), ("absent", absent)):
        x, y, proof = spatial(view, program)
        sources, scores = follow.candidates(model, identity, x, y)
        first, second = view.references
        baseline = sisnr(x, first)
        choices = []
        for s in sources:
            s = np.clip(normalized(s), -0.49, 0.49)
            t, u = sisnr(s, first), sisnr(s, second)
            choices.append({"delta_db": t - baseline, "advantage_db": t - u, "sha256": digest(s)})
        picks = {
            "room": original(scores),
            "forward": original(scores, 1),
            "follow": choose(scores),
        }
        if voice:
            picked, meta = check_voice(voice, cue.stereo, view.stereo, measure=True)
            proof["native"] = meta
            meta["python_pick"] = picks["follow"]
            picks["follow"] = meta["pick"] or None
            if picked is not None:
                first_result, signal = picked
                assert np.array_equal(b, first_result)
                k = picks["follow"]
                expected = np.clip(normalized(sources[k]), -0.49, 0.49)
                meta["estimate_max_abs"] = float(abs(signal - expected).max())
                assert meta["estimate_max_abs"] < 1.0e-5
                t, u = sisnr(signal, first), sisnr(signal, second)
                choices[k] = {"delta_db": t - baseline, "advantage_db": t - u, "sha256": digest(signal)}
        record[name] = dict(**proof, baseline_db=baseline, cosines=scores, choices=choices, picks=picks)
    record["elapsed_s"] = time.monotonic() - start
    return record


def run(split):
    if not __debug__:
        raise RuntimeError("Keep verification enabled")
    challenge = split == "test"
    dest = OUT / split
    dest.mkdir(parents=True, exist_ok=True)
    source = {
        name: sha((ROOT / name).read_bytes())
        for name in (
            "direction/turn_bench.py",
            "direction/turn_scenes.py",
            "direction/turn_pcm.py",
            "direction/talker/guest_voice.py",
            "direction/scenes.py",
            "direction/guest.py",
            "direction/front.c",
            "direction/parameters.inc",
            "models/follow.py",
            "models/follow_rule.py",
            "models/voice.py",
        )
    }
    plan = {
        "split": split,
        "native": manifest(APP.read_bytes()) if challenge else None,
        "source": source,
        "voice": {name: v[1] for name, v in FILES.items()},
        "spatial": sha((BIN if challenge else HOST).read_bytes()),
        "device": "QNX" if challenge else "host",
    }
    spec = dest / "setup.json"
    if spec.exists() and json.loads(spec.read_text()) != plan:
        raise RuntimeError("Archive the previous recording before changing implementation")
    spec.write_text(json.dumps(plan, indent=2) + "\n")
    model = Voice()
    start, count = SPLITS[split]
    with (
        helper() if challenge else nullcontext() as program,
        checker() if challenge else nullcontext() as voice,
    ):
        for i, (info, cue, present, absent) in enumerate(scenes(split)):
            assert info["seed"] == start + i
            path = dest / f"{info['seed']}.json"
            if path.exists():
                saved = json.loads(path.read_text())
                assert saved["scene"] == info
                assert all(
                    saved[k]["room"] == digest(v.stereo)
                    for k, v in (("first", cue), ("present", present), ("absent", absent))
                )
                continue
            result = one(model, program, voice, info, cue, present, absent)
            partial = path.with_suffix(".tmp")
            partial.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
            partial.replace(path)
            if i % 5 == 0:
                print(split, i + 1, round(result["elapsed_s"], 2), "s per pair", flush=True)
    assert len(list(dest.glob("[0-9]*.json"))) == 40 * count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=SPLITS)
    run(parser.parse_args().split)
