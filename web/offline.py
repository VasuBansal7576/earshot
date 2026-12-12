"""Assemble one offline listening demo using the same audio, code and audit as the site."""

import argparse
import base64
import csv
import hashlib
import json
import re
from html import escape
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "web/offline"
SITE = ROOT / "site"
S = SITE / "listen"
D = ROOT / "docs/evidence/field"
TARGET = SITE / "offline.html"


def read(path):
    return json.loads(path.read_text())


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def encode(data):
    return base64.b64encode(data).decode("ascii")


def recording(file):
    path = SITE / file["path"]
    if checksum(path.read_bytes()) != file["sha256"]:
        raise ValueError("Changed recording " + path.name)
    return path


def floats(file, frames, skip=0):
    x, rate = sf.read(recording(file), dtype="float32", always_2d=True)
    if rate != 16000 or x.shape != (frames, 2) or not np.isfinite(x).all():
        raise ValueError("Expected stereo float samples")
    return encode(x[skip:].astype("<f4", copy=False).tobytes())


def listening():
    phrases = read(D / "phrases.json")
    with (D / "scores.csv").open() as handle:
        scores = {(r["scene_id"], r["condition"]): float(r["haspi"]) for r in csv.DictReader(handle)}
    result = []
    for i in (14, 0, 12):
        row = phrases[i]
        if row["scene"].split("_")[1] != f"{i:04d}":
            raise ValueError("Phrase and room order differ")
        speech = [scores[row["scene"], kind] for kind in ("unaided", "earshot")]
        paths = [SITE / f"audio/room/{i}{tag}-{mode}.mp3" for tag in ("s", "") for mode in range(2)]
        if any(sf.info(p).channels != 2 or sf.info(p).samplerate != 16000 for p in paths):
            raise ValueError("Unexpected channel or sample rate")
        result.append(
            {
                "id": i,
                "question": row["question"],
                "phrase": row["phrase"],
                "speaker": row["speaker"],
                "source": row["utterance"],
                "score": speech,
                "clips": [encode(p.read_bytes()) for p in paths],
            }
        )
    if result[-1]["score"][0] <= result[-1]["score"][1]:
        raise ValueError("Keep a regression in the listening examples")
    return result


def recorded_warnings():
    """Three CC0 field recordings. Include the block decisions from QNX for comparison."""
    index = read(D / "recordings.json")
    examples = {sample["id"]: sample for sample in index["samples"]}
    out = {}
    for key, sid, mode in (("yelp", 58015, 0), ("ambulance", 378257, 0), ("blast", 17124, 2)):
        sample = examples[sid]
        record = sample["trials"][mode]
        test = (S / "recordings" / f"{sid}.pcm").read_bytes()
        if checksum(test) != sample["sha256"] or len(test) != sample["frames"] * 2:
            raise ValueError(f"Different audio in recording {sid}")
        assert sample["license"].endswith("/publicdomain/zero/1.0/")
        assert sum(n for _, n in record["guest"]) == (sample["frames"] + 95) // 96
        out[key] = {
            "sid": sid, "pcm": encode(test), "mode": mode,
            "guest": record["guest"], "source_url": sample["original"],
            "title": sample["title"], "author": sample["by"],
        }
    return out


def make_payload():
    audit = [json.loads(line) for line in (D / "gate.jsonl").read_text().splitlines()]
    if [r["id"] for r in audit] != list(range(1, 19)) or any(r["result"] == "OPEN" for r in audit):
        raise ValueError("Incomplete measurement set")
    stamps = read(S / "crash/index.json")
    take = stamps["takes"][0]
    if (
        take["id"] != "word"
        or len(take["sequence"]) != take["received"]
        or stamps["words"][take["word_index"]][0] != "sail"
    ):
        raise ValueError("Check the word and output log")
    crash = {
        k: take[k]
        for k in (
            "first",
            "last",
            "small",
            "raw",
            "sequence",
            "marker_s",
            "first_ms",
            "restored_ms",
            "sent",
            "received",
            "held",
            "over_12ms",
            "max_interval_ms",
            "silent",
            "speech",
            "pids",
        )
    }
    crash["words"] = stamps["words"]
    crash["clips"] = [floats(take["files"][k], 96 * take["received"]) for k in ["in", "out"]]
    room = read(S / "front-data.json")["rooms"][0]
    if room["seed"] != 771043 or room["kind"] != "head_on":
        raise ValueError("Expected the first front-facing trial")
    clips = [floats(room["files"][k], 96000, 174) for k in ["speech", "forward"]]
    with (D / "direction_scores.csv").open() as f:
        scored = {
            r["condition"]: r["pcm_sha256"]
            for r in csv.DictReader(f)
            if r["scene"] == str(room["seed"])
        }
    if [checksum(base64.b64decode(b)) for b in clips] != [scored[k] for k in ("speech", "forward")]:
        raise ValueError("Wrong alignment of the QNX outputs")
    front = {
        "seed": room["seed"],
        "clips": clips,
        "angle": room["angles"][1],
        "sources": [name for name, _ in room["source"]],
        "stats": read(D / "direction_hearing.json")["challenge"],
    }
    sound = read(D / "hearing.json")["eval"]
    signal = read(D / "982451/alarm_route.json")
    detector = {
        k: signal[k]
        for k in ("events", "detected", "joint_detection_and_level", "latency_ms_p50_p99_max")
    }
    ambient = [
        {k: r[k] for k in ("source_url", "author", "title")}
        for r in read(ROOT / "world/source_manifest.json")["clips"]
    ]
    return {
        "listen": listening(),
        "crash": crash,
        "front": front,
        "hearing": sound,
        "warning": detector,
        "field": recorded_warnings(),
        "ambient": ambient,
        "core": encode((S / "earshot.wasm").read_bytes()),
        "spatial": encode((S / "front.wasm").read_bytes()),
        "bed": encode((S / "chords.pcm").read_bytes()),
        "audit": [{k: r[k] for k in ("id", "title", "detail", "result")} for r in audit],
    }


def notices():
    pieces = []
    for f in [
        ROOT / "LICENSE",
        ROOT / "core/LICENSE-clarity.txt",
        *sorted((ROOT / "web/licenses").iterdir()),
    ]:
        if f.is_file() and not f.name.startswith("."):
            pieces.append(str(f.relative_to(ROOT)) + "\n" + f.read_text())
    cipic = (
        (ROOT / "world/ASSETS.md")
        .read_text()
        .split("Verbatim CIPIC Copyright")[1]
        .split("```text")[1]
        .split("```")[0]
    )
    pieces.append("CIPIC HRTF Database\n" + cipic)
    return re.sub(r" +$", lambda m: "&#32;" * len(m[0]), escape("\n\n".join(pieces)), flags=re.M)


def render():
    data = make_payload()
    values = {
        "style": "\n".join(
            p.read_text() for p in [T / "style.css", S / "repeat.css", S / "spot.css"]
        ),
        "payload": json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace(
            "<", "\\u003c"
        ),
        "notices": notices(),
        "code": "\n".join(
            p.read_text()
            for p in [
                S / "transport.js",
                S / "spot.js",
                S / "dsp.js",
                S / "recorded-core.js",
                S / "front-core.js",
                S / "audio.js",
                S / "slow.js",
                S / "repeat.js",
                T / "app.js",
            ]
        ),
    }
    html = (T / "index.html").read_text()
    for name, value in values.items():
        token = "@@" + name + "@@"
        if html.count(token) != 1:
            raise ValueError(token)
        html = html.replace(token, value)
    if any(
        key in html for key in ("/Users/", "/private/tmp", "<script src=", '<link rel="stylesheet"')
    ):
        raise ValueError("External dependency or private path")
    return html.encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    data = render()
    if check:
        if data != TARGET.read_bytes():
            raise SystemExit("Run make offline to update the single-file demo")
    else:
        TARGET.write_bytes(data)
    print(
        "Verified" if check else "Wrote", TARGET.relative_to(ROOT), len(data), "bytes", checksum(data)
    )
