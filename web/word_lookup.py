"""Verify the words from the restricted QNX process and prepare the mono listening examples."""

import argparse
import gzip
import io
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from captions import phrasing as p
from captions import study as s

c = s.c
SITE = ROOT / "site"
AUDIO = SITE / "audio/lookup"
VIEW = SITE / "listen/lookup.json"


def path(uid, key):
    assert type(uid) is int and uid in c.RANGE and key in c.ALL
    return AUDIO / f"{uid:04d}-{key}.flac"


def render(item, spec, sha):
    samples = s.source(spec)
    assert c.digest(samples) == sha
    x = 0.5 * (samples[:, 0] + samples[:, 1])
    assert x.shape == (s.N,) and x.dtype == np.dtype("<f4")
    target = path(item["id"], spec["arm"])
    if not target.exists():
        encoded = io.BytesIO()
        sf.write(encoded, x, c.RATE, format="FLAC", subtype="PCM_24")
        c.write_once(target, encoded.getvalue())
    pcm = read(target)
    assert np.max(np.abs(x - pcm)) <= 1.3e-7


def read(target):
    assert target.resolve() == target and 0 < target.stat().st_size <= 400_000
    with sf.SoundFile(target) as f:
        assert f.channels == 1 and f.frames == s.N and f.samplerate == c.RATE and f.subtype == "PCM_24"
        x = f.read(dtype="float64")
    assert x.shape == (s.N,) and 1e-6 < float(np.abs(x).max()) <= 1 and np.isfinite(x).all()
    return x


def levels(uid):
    # All five previews use a common RMS with headroom. The recognizer received
    # the original float input. Never reuse a preview to recompute its words.
    tracks = {k: read(path(uid, k)) for k in c.ALL}
    rms = {k: float(np.sqrt((x * x).mean())) for k, x in tracks.items()}
    level = min(0.05, *[0.45 * rms[k] / abs(x).max() for k, x in tracks.items()])
    return {k: round(level / v, 10) for k, v in rms.items()}


def word_marks(found, answers):
    tokens = [x["text"].lower() for x in found]
    marked = [set() for _ in found]
    for tag, answer in enumerate(answers):
        want = p.words(answer)
        assert want
        for i in range(len(tokens) - len(want) + 1):
            if tokens[i : i + len(want)] == want:
                for j in range(i, i + len(want)):
                    marked[j].add(tag)
    return [{**r, "matches": sorted(tags)} for r, tags in zip(found, marked, strict=True)]


def report(publish=False):
    data = s.ARCHIVE.read_bytes()
    out = s.evaluate(data)
    assert c.read(s.SUMMARY) == out
    items = c.read(s.ITEMS)
    raw = [json.loads(x) for x in gzip.decompress(data).splitlines()][1:]
    records = [
        (spec, clip, code)
        for trial in raw
        for spec, clip, code in zip(trial["sources"], trial["clips"], trial["pcm"], strict=True)
    ]
    assert len(records) == 128
    rows = []
    files = set()
    for i, (item, row) in enumerate(zip(items, out["clips"], strict=True)):
        uid = item["id"]
        assert uid == row["id"]
        batch = records[i * 5 : i * 5 + 5]
        if publish:
            for spec, _, code in batch:
                render(item, spec, code)
        gains = levels(uid)
        versions = {}
        for key, (spec, clip, code) in zip(c.ALL, batch, strict=True):
            assert key == spec["arm"]
            file = path(uid, key)
            files.add(file)
            words = p.anchors(clip)
            result = p.answer(words, item["answers"])
            assert row["result"][key] == {"label": result, "shown": len(words)}
            versions[key] = {
                "words": word_marks(words, item["answers"]),
                "label": result,
                "input": code,
                "path": str(file.relative_to(SITE)),
                "sha256": c.digest(file.read_bytes()),
                "bytes": file.stat().st_size,
                "gain": gains[key],
                "decode_ms": round(clip["decode_ns"] / 1e6, 3),
            }
        rows.append({**item, "room": batch[0][0]["scene"], "tracks": versions})
    assert len(files) == 120 and files == set(AUDIO.glob("*.flac"))
    controls = []
    for (spec, clip, _), label in zip(records[120:], out["controls"], strict=True):
        words = p.anchors(clip)
        assert len(words) == label["shown"] and label["control"] == spec["control"]
        controls.append({"source": spec["control"], "words": [w["text"] for w in words]})
    return {
        **{
            key: out[key]
            for key in (
                "counts",
                "room_and_speech",
                "false_outputs",
                "release",
                "ms_median_max",
                "archive",
            )
        },
        "clips": rows,
        "controls": controls,
        "frames": s.N,
        "rate": c.RATE,
    }


def controls():
    choices = ["my dog", "dog", "the road"]
    words = [{"text": x} for x in ["My", "dog", "walks", "the", "road", "doggedly"]]
    assert [x["matches"] for x in word_marks(words, choices)] == [[0], [0, 1], [], [2], [2], []]
    assert p.answer(words, choices) == "distractor"
    assert word_marks([], choices) == []
    print("PASS overlapping answers, multiple words and absent transcript")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    group = ap.add_mutually_exclusive_group(required=True)
    for flag in ("--publish", "--check", "--controls"):
        group.add_argument(flag, action="store_true")
    args = ap.parse_args()
    if not __debug__:
        ap.error("Enable assertions")
    controls()
    if args.controls:
        return
    if args.publish:
        AUDIO.mkdir(parents=True, exist_ok=True)
    public = report(args.publish)
    if args.publish:
        c.write_once(VIEW, public)
    assert c.read(VIEW) == public
    print("Verified 120 mono previews, every displayed word, all 24 answers and eight controls")


if __name__ == "__main__":
    main()
