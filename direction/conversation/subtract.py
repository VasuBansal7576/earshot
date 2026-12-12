"""Replay the existing two-talker rooms with just the isolated siren removed."""

import argparse
import gzip
import json
import signal
import sys

import cases as c
import numpy as np
import soundfile as sf

sys.path.insert(0, str(c.ROOT / "world"))
import recipes

ROOT = c.OUT / "without-siren"
PLAN = c.ROOT / "direction/WITHOUT_SIREN.md"
PUBLIC = c.FIELD / "without-siren"
RECIPE = c.FIELD / "scenes.jsonl.gz"
REMOVED = "stems/siren_passing.wav"


def cases():
    scenes = c.scenes()
    ledger = {
        r["scene"]["scene_id"]: r
        for r in map(json.loads, gzip.decompress(RECIPE.read_bytes()).splitlines())
    }
    assert len(ledger) == 206
    selected = {}
    for name, scene in scenes.items():
        if not c.primary(scene):
            continue
        row = ledger[name]
        meta = row["scene"]
        assert row["input_pcm_sha256"] == scene["input"]
        assert meta["recipe"] == scene["recipe"] and meta["seed"] == 10000 + scene["index"]
        assert meta["sample_rate"] == c.RATE and meta["duration_s"] == 6 and meta["channels"] == 2
        original, reference, *parts = recipes.filenames(meta)
        assert set(row["wav_sha256"]) == {original, reference, *parts}
        assert row["wav_sha256"][reference] == scene["dry"]
        danger = [s for s in meta["sources"] if s["category"].startswith("danger")]
        assert len(danger) == 1
        assert (danger[0]["id"], danger[0]["category"], danger[0]["stem_file"]) == (
            "siren_passing",
            "danger_siren",
            REMOVED,
        )
        assert sum(s["category"] == "interference_speech" for s in meta["sources"]) == 2
        selected[name] = (scene, row)
    assert len(selected) == 57
    return selected


def tag(name):
    return str((ROOT / name).relative_to(c.OUT))


def subtract(scene, row):
    name = scene["scene"]
    folder = c.WORLD / name
    assert c.read(folder / "scene.json") == row["scene"]

    def read(file):
        path = folder / file
        assert path.resolve() == path and c.digest(path.read_bytes()) == row["wav_sha256"][file]
        x, rate = sf.read(path, dtype="float32", always_2d=True)
        assert rate == c.RATE and sf.info(path).subtype == "PCM_16" and x.shape == (c.FRAMES, 2)
        return x

    original, reference, *parts = recipes.filenames(row["scene"])
    raw = read(original)
    read(reference)
    assert c.digest(raw) == scene["input"]
    siren = read(REMOVED)
    assert abs(siren).max() > 0
    x = raw - siren
    assert x.dtype == np.float32 and abs(x).max() <= 1 and np.array_equal(x + siren, raw)
    rest = sum((read(f).astype("d") for f in parts if f != REMOVED), start=np.zeros(x.shape))
    error = float(abs(rest - x).max() * 32768)
    assert error <= len(parts), (name, error)
    return x, {
        "scene": name,
        "original": scene["input"],
        "recipe": scene["recipe"],
        "dry": scene["dry"],
        "index": scene["index"],
        "siren": row["wav_sha256"][REMOVED],
        "input": c.digest(x),
        "frames": c.FRAMES,
        "peak": float(abs(x).max()),
        "residual_steps": error,
        "source_count": len(parts),
    }


def prepare():
    rows = []
    for name, (scene, ledger) in cases().items():
        x, info = subtract(scene, ledger)
        d = ROOT / name
        d.mkdir(parents=True, exist_ok=True)
        c.write_once(d / "input.f32", x.tobytes())
        c.write_once(d / "input.json", info)
        rows.append(info)
    print(
        "Verified",
        len(rows),
        "complete subtractions. Largest residual in 16-bit steps",
        max(row["residual_steps"] for row in rows),
        "Peak",
        max(row["peak"] for row in rows),
    )


def input_pair(name):
    d = ROOT / name
    x = np.fromfile(d / "input.f32", dtype="<f4").reshape(c.FRAMES, 2)
    meta = c.read(d / "input.json")
    assert meta["scene"] == name and c.digest(x) == meta["input"]
    return x, meta


def record():
    import measure as m

    original = c.read(c.SUMMARY)["identity"]
    seed = c.digest(PLAN.read_bytes())
    seal = c.read(m.g.SEAL)
    assert seal == original["helper"]
    signal.signal(signal.SIGTERM, m.interrupted)
    with m.audio_network():
        identity = m.prepared()
        assert {k: v for k, v in original["guest"].items() if k != "controller"} == {
            k: v for k, v in identity.items() if k != "controller"
        }
        c.write_once(ROOT / "identity.json", {"guest": identity, "helper": seal, "plan": seed})
        try:
            with m.g.helper() as program:
                m.h.configure("moderate", "cafe")
                for count, (name, (scene, row)) in enumerate(cases().items(), 1):
                    x, meta = input_pair(name)
                    _, verified = subtract(scene, row)
                    assert verified == meta
                    proc, pair = m.estimates(program, tag(name), x, seal["app"])
                    takes = []
                    for arm in c.order(scene["index"]):
                        take = m.recording(tag(name), x, arm, pair, identity)
                        print(
                            count,
                            "/57",
                            name,
                            arm,
                            take["ladder"],
                            "alerts",
                            take["warnings"],
                            "late",
                            take["late"],
                            flush=True,
                        )
                        takes.append(take)
                    c.write_once(ROOT / name / "room.json", dict(**meta, processing=proc, takes=takes))
        finally:
            m.h.configure("normal", "cafe")
        assert m.prepared() == identity


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["prepare", "record"])
    if not __debug__:
        parser.error("Enable assertions")
    if parser.parse_args().stage == "prepare":
        prepare()
    else:
        record()
