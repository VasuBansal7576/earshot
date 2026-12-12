"""Publish two six-second examples of all six controller settings, captured through QNX."""

import argparse
import csv
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
from fader_scores import FIELD, RUN, check_capture, checked_take, identity, load, sha

MEDIA = ROOT / "site/audio/presets"
DEST = FIELD / "presets.json"
SAMPLES = 96000
RATE = 16000
FRAMES = 1000
DELAY = 64
ROOMS = {"kitchen": 2, "park": 3}
GAIN = {
    "cafe": (6, -20),
    "street": (3, -24),
    "focus": (8, -60),
    "home": (4, -6),
    "nature": (-6, -10),
    "raw": (0, 0),
}


def vector(name):
    voice, rest = GAIN[name]
    values = [rest] * 20
    values[17] = voice
    if name == "nature":
        for k in (2, 7, 14, 18):
            values[k] = 4
    return {
        "profile": "normal",
        "horn": 0,
        "tracks": int(name == "nature"),
        "preset": name,
        "g_voice_db": voice,
        "g_rest_db": rest,
        "gains": values,
    }


def samples(path):
    item = sf.info(path)
    assert (item.subtype, item.frames, item.samplerate, item.channels) == ("PCM_24", SAMPLES, RATE, 2)
    x, sr = sf.read(path, dtype="float64")
    assert sr == RATE and np.isfinite(x).all()
    return x


def pcm_sha(x):
    return hashlib.sha256(np.asarray(x, dtype="<f4").tobytes()).hexdigest()


def info(path):
    x = samples(path)
    audible = x[:-DELAY] if path.stem.endswith("-room") else x[DELAY:]
    energy = float(np.mean(audible**2))
    return {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": sha(path),
        "samples_sha256": pcm_sha(x),
        "rms_dbfs": round(10 * np.log10(energy), 6),
        "peak": float(np.max(abs(x))),
    }


def encode(folder, name, pcm):
    path = folder / (name + ".flac")
    assert pcm.shape == (SAMPLES, 2) and np.max(abs(pcm)) <= 1
    quantized = np.clip(np.rint(pcm.astype(float) * 2**23), -(2**23), 2**23 - 1)
    sf.write(path, quantized / (2**23), RATE, subtype="PCM_24")
    assert np.array_equal(samples(path), quantized / (2**23))
    return info(path)


def publish():
    from fader_trial import load as read_source

    if MEDIA.exists() or DEST.exists():
        raise RuntimeError("Existing publication retained")
    index = {
        "identity": load(RUN / "identity.json"),
        "rooms": {},
        "sample_rate": RATE,
        "frames": SAMPLES,
        "delay": DELAY,
        "protocol": sha(ROOT / "docs/FADERS.md"),
    }
    with (FIELD / "scenes.csv").open() as f:
        sources = {row["scene"]: row for row in csv.DictReader(f)}
    with tempfile.TemporaryDirectory(dir=MEDIA.parent) as tmp:
        stage = Path(tmp) / "presets"
        stage.mkdir()
        for room, scene in ROOMS.items():
            digest = sources[room]["input_pcm_sha256"]
            raw = read_source(ROOT / "world/out" / room / "mix_binaural.wav", (RATE * 30, 2), digest)
            source = raw[:SAMPLES]
            item = {
                "studio_scene": scene,
                "full_pcm_sha256": digest,
                "input_sha256": pcm_sha(source),
                "audio": {"room": encode(stage, room + "-room", source)},
                "runs": {},
            }
            for code in GAIN:
                run, pcm = checked_take(RUN / room / code, FRAMES)
                assert run["input_sha256"] == item["input_sha256"] and run["settings"] == vector(code)
                item["runs"][code] = run
                item["audio"][code] = encode(stage, room + "-" + code, pcm)
            index["rooms"][room] = item
        check(index, stage)
        stage.rename(MEDIA)
        DEST.write_text(json.dumps(index, indent=2, allow_nan=False) + "\n")


def check(index, folder):
    identity(index["identity"])
    assert index["delay"] == DELAY and index["frames"] == SAMPLES and index["sample_rate"] == RATE
    assert index["protocol"] == sha(ROOT / "docs/FADERS.md")
    assert set(index["rooms"]) == set(ROOMS)
    with (FIELD / "scenes.csv").open() as f:
        expected = {row["scene"]: row["input_pcm_sha256"] for row in csv.DictReader(f)}
    files, sessions = set(), set()
    for room, scene in ROOMS.items():
        item = index["rooms"][room]
        assert item["studio_scene"] == scene and item["full_pcm_sha256"] == expected[room]
        assert set(item["runs"]) == set(GAIN)
        assert set(item["audio"]) == set(GAIN) | {"room"}
        for code, entry in item["audio"].items():
            name = room + "-" + code + ".flac"
            files.add(name)
            assert entry == info(folder / name)
            assert -100 < entry["rms_dbfs"] < 0 and entry["peak"] <= 1
            if code == "room":
                continue
            run = item["runs"][code]
            check_capture(run, FRAMES)
            assert run["session"] not in sessions
            sessions.add(run["session"])
            assert run["settings"] == vector(code)
            assert run["input_sha256"] == item["input_sha256"]
            assert abs(run["peak"] - entry["peak"]) <= 0.5 / (2**23)
    assert {p.name for p in folder.glob("*.flac")} == files
    print("Verified two room inputs, twelve QNX recordings and fourteen stereo FLACs.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--publish", action="store_true")
    args = p.parse_args()
    if not __debug__:
        p.error("Enable assertions")
    if args.publish:
        publish()
    check(load(DEST), MEDIA)
