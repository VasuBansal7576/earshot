"""Protocol, decoding and refusal tests. No user audio required."""

import argparse
import copy
import gzip
import json
import math
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from captions import guest
from captions.phrasing import anchors, answer


def reject(fn):
    try:
        fn()
    except (ValueError, RuntimeError, AssertionError):
        return
    raise AssertionError("Accepted invalid data")


def row(txt, b, e, p=0.95):
    return f"t {b} {e} {p} {txt.encode().hex()}\n"


def controls():
    assert guest.bounded(np.zeros((1333 * 96, 2))).shape == (1333 * 96, 2)
    for size in [0, 95, 97, 1333 * 96 + 1, 1334 * 96]:
        reject(lambda n=size: guest.bounded(np.zeros((n, 2))))
    for bad in [1.001, -1.001, float("nan"), float("inf")]:
        reject(lambda f=bad: guest.bounded(np.full((96, 2), f)))
    for shape in [(96,), (96, 1), (96, 3), (96, 2, 1)]:
        reject(lambda s=shape: guest.bounded(np.zeros(s)))
    text = (
        "model 2 45000\nclip 1000 0\ns 0.4\n"
        + row(" He", 5, 9)
        + row("’s", 9, 11)
        + row(" been", 11, 22)
        + row(" want", 22, 44)
        + row("ing", 44, 48)
        + row(" a", 48, 66)
        + row(" hut", 66, 73)
        + row(".", 73, 74)
        + "done 700\nclip 2 1\ndone 5\ncomplete\n"
    ).encode()

    def parse(raw):
        return guest.parse(raw, [1000, 2])["clips"]

    a, b = parse(text)
    assert not anchors(b)
    found = anchors(a)
    assert [k["text"] for k in found] == ["He's", "been", "wanting", "a", "hut"]
    assert found[2] == {"text": "wanting", "start": 220, "end": 480}
    assert answer(found, ["a hut", "Hi", "Full"]) == "hit"
    assert answer(found, ["hut", "a hut", "One"]) == "distractor"
    assert answer(found, ["a hut", "Hill", "Full"]) == "hit"
    assert answer(found, ["wANT", "hu", "He"]) == "other"
    assert answer([], ["a hut", "Hill", "Full"]) == "none"
    bad = [
        (b"45000", b"0"),
        (b"model 2", b"model 1"),
        (b"complete", b""),
        (b"clip 2 ", b"clip 3 "),
        (b"s 0.4", b"s nan"),
        (b"0.95", b"1.3"),
        (b"t 5 9", b"t 1.25 8"),
        (b"done 5", b"done -1"),
        (b"clip 2 1", b"clip 2 1\ns 0.4"),
        (b"t 5 9", b"t"),
        (b"s 0.4", b""),
        (b"complete", b"complete\ncomplete"),
    ]
    for k, v in bad:
        reject(lambda key=k, value=v: parse(text.replace(key, value)))
    assert not anchors(parse(text.replace(b"s 0.4", b"s 0.5"))[0])
    assert not anchors(parse(text.replace(b"0.95", b"0.49"))[0])
    assert anchors(parse(text.replace(b"0.95", b"0.50"))[0]) == found
    repeat = copy.deepcopy(a)
    repeat["segments"][0]["tokens"] = [a["segments"][0]["tokens"][-2]] * 4
    assert not anchors(repeat)
    for pos in [0, 1]:
        sample = copy.deepcopy(a)
        tokens = sample["segments"][0]["tokens"]
        for token in tokens:
            token[pos] = -1
        assert not anchors(sample)
    clip = copy.deepcopy(a)
    clip["segments"][0]["tokens"][-2][1] = 9200
    assert anchors(clip)[-1]["end"] == 6000
    print(
        "PASS 1–1,333 periods, malformed guest records, split words, boundaries, silence, repetition and distractors"
    )


def audit_controls():
    from captions import study as st

    audio = st.fingerprints()
    data = [{**st.identity(), "helper": "1" * 64}]
    for i, expected in st.batches():
        clips = []
        for f in expected:
            name = f.get("control")
            clips.append(
                {
                    "blocks": 1000 if name else 998,
                    "skipped": name in ("zero", "constant"),
                    "decode_ns": 1,
                    "segments": [],
                }
            )
        data.append(
            {
                "batch": i,
                "sources": expected,
                "clips": clips,
                "pcm": audio[i * 8 : i * 8 + 8],
                "host_ns": 50,
                "init_ns": 10,
                "incomplete": [],
            }
        )

    def check():
        return st.evaluate(gzip.compress(b"".join(json.dumps(r).encode() + b"\n" for r in data)))

    summary = check()
    assert not summary["release"] and summary["false_outputs"] == 0
    assert summary["room_and_speech"]["neither"] == 24
    data[1]["pcm"][1] = "2" * 64
    reject(check)
    data[1]["pcm"][1] = audio[1]
    data[3]["host_ns"] = 1
    reject(check)
    data[3]["host_ns"] = 50
    data[-1]["clips"][0]["skipped"] = False
    reject(check)
    data[-1]["clips"][0]["skipped"] = True
    data[1], data[4] = data[4], data[1]
    reject(check)
    fake = {k: {"hit": 12, "distractor": 1} for k in ("room", "speech")}
    assert st.decide(fake, 0) and not st.decide(fake, 1)
    fake["speech"]["distractor"] = 2
    assert not st.decide(fake, 0)
    fake["speech"]["distractor"] = 0
    fake["room"]["hit"] = 11
    assert not st.decide(fake, 0)
    print(
        "PASS synthetic audit, fixed clip digests, timing, ordering, negative controls and release cutoffs"
    )


def actual():
    from direction.guest import remote

    with guest.helper() as app:
        for data, expected in [
            (b"", 3),
            (struct.pack("<I", 17), 3),
            (struct.pack("<I", 1) + b"short", 3),
        ]:
            try:
                remote(app, input=data)
            except subprocess.CalledProcessError as e:
                assert e.returncode == expected and guest.HEADER in e.stderr.splitlines()
            else:
                raise AssertionError("Guest accepted an incomplete model")
        model = guest.a.weights()
        signals = [np.zeros((96, 2)), np.full((15936, 2), 0.2), np.zeros((1333 * 96, 2))]
        barrier = guest.run(app, signals, model)
        assert all(t["skipped"] and not anchors(t) for t in barrier["clips"])
        malformed = (
            struct.pack("<I", 1)
            + model
            + struct.pack("<I", 1)
            + struct.pack("<192f", math.nan, *[0.0] * 191)
        )
        try:
            remote(app, input=malformed, timeout=45)
        except subprocess.CalledProcessError as e:
            assert e.returncode == 5 and guest.HEADER in e.stderr.splitlines()
        else:
            raise AssertionError("Guest accepted NaN")
    assert remote("test ! -e " + app).returncode == 0
    print(
        "PASS restricted QNX helper, skipped short and silent clips, invalid model and sample rejection, cleanup"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--guest", action="store_true")
    args = p.parse_args()
    controls()
    audit_controls()
    if args.guest:
        actual()
