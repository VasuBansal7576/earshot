"""Package prespecified examples from the 170-room study. Fitting already happened in QNX."""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "direction/conversation"))
import cases as c
import results

SITE = ROOT / "site"
FOLDER = SITE / "audio/conversation"
INDEX = SITE / "listen/conversation.json"
PATHS = (*c.ALL, "target")


def view(data):
    with c.SCORES.open() as f:
        scores = list(csv.DictReader(f))
    scenes = c.scenes()
    for j, r in enumerate(scenes.values()):
        r["values"] = {s["arm"]: float(s["haspi"]) for s in scores[j * 5 : j * 5 + 5]}
        r["source"] = {s["arm"]: s["trimmed"] for s in scores[j * 5 : j * 5 + 5]}
    selected = {}
    for k in c.RECIPES:
        first = next(r for r in scenes.values() if r["recipe"] == k)
        selected[first["scene"]] = ["first"]
    d = data["all"]["combined_minus"]["speech"]
    for key in ("highest", "lowest"):
        selected.setdefault(d[key], []).append(key)
    return [(scenes[n], labels) for n, labels in selected.items()]


def raw(row, key):
    name = row["scene"]
    if key == "target":
        path = c.WORLD / name / "stems/target_speech_dry.wav"
        assert c.digest(path.read_bytes()) == row["dry"]
    elif key == "room":
        path = c.WORLD / name / "mix_binaural.wav"
    else:
        path = c.finished(name, key) / "out.wav"
    pcm, sr = sf.read(path, dtype="float32")
    assert sr == c.RATE and pcm.shape == (c.FRAMES, 2) and np.isfinite(pcm).all()
    y = pcm[: c.WINDOW] if key in ("target", "room") else pcm[c.DELAY :]
    if key != "target":
        assert c.digest(y) == row["source"][key]
    return y


def level(x):
    return float(np.sqrt(np.mean(x.astype("d") ** 2)))


def path(row, key):
    return FOLDER / f"{row['index']:04d}-{key}.flac"


def pack(row):
    arrays = {key: raw(row, key) for key in PATHS}
    # Equal stereo RMS. No peak over half scale and no relative gain
    # change within an excerpt. A single constant per whole version.
    target = min(0.06, *[level(v) * 0.49 / float(np.max(abs(v))) for v in arrays.values()])
    files = {}
    for key, x in arrays.items():
        dest = path(row, key)
        gain = target / level(x)
        y = x.astype("d") * gain
        if not dest.exists():
            sf.write(dest, y, c.RATE, subtype="PCM_24")
        back, sr = sf.read(dest, always_2d=True)
        assert sr == c.RATE and np.max(abs(y - back)) < 1.3e-7
        files[key] = {
            "path": str(dest.relative_to(SITE)),
            "sha256": c.digest(dest.read_bytes()),
            "bytes": dest.stat().st_size,
            "gain": gain,
            "pcm": c.digest(x),
        }
    return target, files


def selection(row, labels):
    return {
        "scene": row["scene"],
        "id": row["index"],
        "recipe": row["recipe"],
        "why": labels,
        "scores": row["values"],
    }


def report(data):
    def compact(group):
        return {"n": group["n"], "means": group["means"], "delta": group["combined_minus"]["speech"]}

    tested = [
        take for row in results.lines(c.CAPTURES) if c.primary(row)
        for take in row["takes"] if take["arm"] in ("speech", "combined")
    ]
    assert len(tested) == data["primary"]["n"]*2
    return {
        "method": c.digest(c.SUMMARY.read_bytes()),
        "prepare_ms": data["preparation_ms_p50_p99_max"]["request"][0],
        "warnings": sum(take["warnings"] for take in tested),
        "blocks": len(tested)*c.BLOCKS,
        "frames": c.WINDOW,
        "primary": compact(data["primary"]),
        "all": compact(data["all"]),
        "groups": {k: compact(data["by_recipe"][k]) for k in c.RECIPES},
        "off_axis": data["angle"]["groups"]["off_axis"],
    }


def publish(data):
    FOLDER.mkdir(parents=True, exist_ok=True)
    manifest = report(data)
    clips = []
    for row, labels in view(data):
        target, files = pack(row)
        clips.append(dict(**selection(row, labels), rms=target, files=files))
    c.write_once(INDEX, dict(**manifest, clips=clips))


def check(data):
    sealed = c.read(INDEX)
    clips = sealed.pop("clips")
    assert sealed == report(data)
    seen = set()
    for clip, (row, labels) in zip(clips, view(data), strict=True):
        files = clip.pop("files")
        rms = clip.pop("rms")
        assert clip == selection(row, labels) and 0 < rms <= 0.06
        assert list(files) == list(PATHS)
        for key, entry in files.items():
            file = path(row, key)
            assert entry["path"] == str(file.relative_to(SITE))
            assert (
                file.stat().st_size == entry["bytes"] and c.digest(file.read_bytes()) == entry["sha256"]
            )
            assert file not in seen
            seen.add(file)
            assert sf.info(file).subtype == "PCM_24"
            y, sr = sf.read(file)
            assert y.shape == (c.WINDOW, 2) and sr == c.RATE
            assert abs(level(y) - rms) < 1.3e-7 and np.max(abs(y)) < 0.491
            assert entry["gain"] > 0 and results.sha(entry["pcm"])
            if key != "target":
                assert entry["pcm"] == row["source"][key]
    assert seen == set(FOLDER.glob("*.flac"))
    print(
        "PASS", len(clips), "selected six-way examples,", len(seen), "matched stereo FLAC recordings."
    )


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    group = args.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", action="store_true")
    group.add_argument("--check", action="store_true")
    if not __debug__:
        raise SystemExit("Assertions required")
    study = results.check()
    if args.parse_args().publish:
        publish(study)
    check(study)
