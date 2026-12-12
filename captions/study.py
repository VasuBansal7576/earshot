"""Fixed test of local word lookup. These are machine guesses, never human answers."""

import argparse
import csv
import gzip
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "direction/conversation")]
import cases as c

from captions import assets, guest, phrasing

PLAN = ROOT / "captions/PROTOCOL.md"
ITEMS = ROOT / "web/session/items.json"
INPUTS = ROOT / "captions/inputs.sha256"
STORE = assets.OUT / "study"
PUBLIC = c.FIELD / "words"
ARCHIVE = PUBLIC / "tokens.jsonl.gz"
SUMMARY = PUBLIC / "lookup.json"
BATCH = 8
COUNT = 16
N = 998 * 96
TAGS = ("hit", "distractor", "other", "none")


def inputs():
    items = c.read(ITEMS)
    assert len(items) == len({r["id"] for r in items}) == 24
    scenes = {r["index"]: r["scene"] for r in c.scenes().values()}
    with c.SCORES.open() as f:
        scores = {(r["scene"], r["arm"]): r for r in csv.DictReader(f)}
    assert len(scores) == 850
    todo = []
    for r in items:
        scene = scenes[r["id"]]
        for arm in c.ALL:
            info = scores[scene, arm]
            assert int(info["delay"]) == (0 if arm == "room" else c.DELAY)
            todo.append(
                {"scene": scene, "arm": arm, "signal": info["signal"], "trimmed": info["trimmed"]}
            )
    return todo + [{"control": k} for k in synthetic()]


def synthetic():
    n = 96000
    waves = {"zero": np.zeros(n), "constant": np.full(n, 0.0001)}
    for hz in (220, 440, 880):
        waves["tone-" + str(hz)] = 0.08 * np.sin(np.arange(n) * 2 * math.pi * hz / 16000)
    for seed in (1, 2, 3):
        rng = np.random.Generator(np.random.PCG64(seed))
        waves["noise-" + str(seed)] = rng.uniform(-0.08, 0.08, n)
    return {k: np.column_stack((x, x)).astype("<f4") for k, x in waves.items()}


def source(info):
    if "control" in info:
        return synthetic()[info["control"]]
    scene, arm = info["scene"], info["arm"]
    file = (
        (c.WORLD / scene / "mix_binaural.wav")
        if arm == "room"
        else (c.finished(scene, arm) / "out.wav")
    )
    raw, sr = sf.read(file, dtype="float32")
    assert sr == c.RATE and raw.shape == (96000, 2) and c.digest(raw) == info["signal"]
    trimmed = raw[: c.WINDOW] if arm == "room" else raw[c.DELAY :]
    assert c.digest(trimmed) == info["trimmed"]
    return guest.bounded(trimmed[:N])


def identity():
    return {
        **guest.identity(),
        "files": {
            str(k.relative_to(ROOT)): c.digest(k.read_bytes())
            for k in (
                PLAN,
                ITEMS,
                INPUTS,
                c.SCORES,
                ROOT / "captions/guest.py",
                ROOT / "captions/phrasing.py",
                Path(__file__).resolve(),
            )
        },
    }


def fingerprints():
    values = []
    for line, row in zip(INPUTS.read_text().splitlines(), inputs(), strict=True):
        code, key = line.split("  ")
        assert key == (row["control"] if "control" in row else row["scene"] + "/" + row["arm"])
        assert re.fullmatch("[a-f0-9]{64}", code)
        values.append(code)
    return values


def todo(i):
    return STORE / f"batch-{i:02d}"


def batches():
    rows = inputs()
    assert len(rows) == BATCH * COUNT
    for i in range(COUNT):
        yield i, rows[i * BATCH :][:BATCH]


def measure():
    model = assets.weights()
    stamp = {**identity(), "helper": c.digest(guest.material())}
    c.write_once(STORE / "identity.json", stamp)
    pcm = fingerprints()
    with guest.helper() as app:
        for i, items in batches():
            folder = todo(i)
            done = list(folder.glob("*/complete.json"))
            if done:
                assert len(done) == 1 and c.read(done[0])["sources"] == items
                continue
            xs = [source(row) for row in items]
            assert [c.digest(x) for x in xs] == pcm[i * BATCH :][:BATCH]
            trial = folder / f"attempt-{len(list(folder.glob('attempt-*'))) + 1:03d}"
            trial.mkdir(exist_ok=False, parents=True)
            try:
                result = guest.run(app, xs, model)
                c.write_once(
                    trial / "complete.json",
                    dict(batch=i, sources=items, pcm=[c.digest(x) for x in xs], **result),
                )
            except BaseException as exc:
                c.write_once(trial / "incomplete.json", {"reason": type(exc).__name__})
                raise
            print(
                "Completed",
                i + 1,
                "of",
                COUNT,
                "batches in",
                round(result["host_ns"] / 1e9, 2),
                "s",
                flush=True,
            )


def collect():
    records = []
    for i, items in batches():
        files = sorted(todo(i).glob("attempt-*"))
        assert len(files) >= 1
        failures = []
        for step, folder in enumerate(files, 1):
            assert folder.name == f"attempt-{step:03d}"
            if step < len(files):
                assert not (folder / "complete.json").exists()
                note = folder / "incomplete.json"
                failures.append(c.read(note)["reason"] if note.exists() else "Interrupted")
        item = c.read(files[-1] / "complete.json")
        assert item["sources"] == items and item["pcm"] == [c.digest(source(info)) for info in items]
        records.append({**item, "incomplete": failures})
    data = [c.read(STORE / "identity.json"), *records]
    return gzip.compress(
        b"".join(json.dumps(r, separators=(",", ":"), allow_nan=False).encode() + b"\n" for r in data),
        compresslevel=9,
        mtime=0,
    )


def integer(x, lo, hi):
    assert type(x) is int and lo <= x <= hi


def validate(record, control):
    blocks = 1000 if control else 998
    assert set(record) == {"blocks", "skipped", "decode_ns", "segments"} and record["blocks"] == blocks
    assert type(record["skipped"]) is bool
    if record["skipped"]:
        assert not record["segments"]
    else:
        assert record["decode_ns"] > 0
    if control:
        assert record["skipped"] == (control in ("zero", "constant"))
    integer(record["decode_ns"], 0, 180_000_000_000)
    budget = 448
    assert len(record["segments"]) <= 32
    for segment in record["segments"]:
        assert set(segment) == {"no_speech", "tokens"} and 0 <= segment["no_speech"] <= 1
        for start, end, p, encoded in segment["tokens"]:
            integer(start, -99999, 99999)
            integer(end, -99999, 99999)
            assert 0 <= p <= 1 and re.fullmatch(r"(?:[0-9a-f]{2}){0,256}", encoded)
            budget -= 1
    assert budget >= 0
    found = phrasing.anchors(record)
    assert all(0 <= w["start"] < w["end"] <= blocks * 6 for w in found)
    return found


def decide(counts, false_outputs):
    return false_outputs == 0 and all(
        counts[k]["hit"] >= 12 and counts[k]["distractor"] <= 1 for k in ("room", "speech")
    )


def evaluate(data):
    raw = gzip.decompress(data)
    assert len(raw) < 4 * 1024 * 1024
    stamp, *records = [json.loads(line) for line in raw.splitlines()]
    clipped = fingerprints()
    assert len(records) == COUNT and re.fullmatch("[a-f0-9]{64}", stamp["helper"])
    assert stamp == {**identity(), "helper": stamp["helper"]}
    items = c.read(ITEMS)
    rows = [{"id": x["id"], "result": {}} for x in items]
    controls = []
    timing = []
    inits = []
    wall = []
    failures = []
    counts = {k: Counter({label: 0 for label in TAGS}) for k in c.ALL}
    for i, expected in batches():
        batch = records[i]
        assert set(batch) == {"batch", "sources", "clips", "pcm", "host_ns", "init_ns", "incomplete"}
        assert batch["batch"] == i and batch["sources"] == expected
        assert len(batch["clips"]) == len(batch["pcm"]) == BATCH
        integer(batch["init_ns"], 1, 180_000_000_000)
        integer(batch["host_ns"], 1, 200_000_000_000)
        assert batch["host_ns"] >= batch["init_ns"] + sum(r["decode_ns"] for r in batch["clips"])
        inits.append(batch["init_ns"])
        wall.append(batch["host_ns"])
        for failure in batch["incomplete"]:
            assert re.fullmatch("[A-Za-z0-9_]{1,64}", failure)
            failures.append({"batch": i, "reason": failure})
        for j, (spec, record, pcm) in enumerate(
            zip(expected, batch["clips"], batch["pcm"], strict=True)
        ):
            assert clipped[i * BATCH + j] == pcm
            control = spec.get("control")
            found = validate(record, control)
            if control:
                if not control.startswith("tone-"):
                    assert pcm == c.digest(source(spec))
                controls.append({"control": control, "shown": len(found)})
            else:
                timing.append(record["decode_ns"])
                index = (BATCH * i + j) // len(c.ALL)
                key = spec["arm"]
                result = phrasing.answer(found, items[index]["answers"])
                counts[key][result] += 1
                rows[index]["result"][key] = {"label": result, "shown": len(found)}
    assert len(controls) == 8 and len(timing) == 120
    assert all(list(r["result"]) == list(c.ALL) for r in rows)
    extra = sum(r["shown"] > 0 for r in controls)
    paired = Counter(
        (r["result"]["room"]["label"] == "hit", r["result"]["speech"]["label"] == "hit") for r in rows
    )

    def times(xs):
        return [statistics.median(xs) / 1e6, max(xs) / 1e6]

    return {
        "archive": c.digest(data),
        "stamp": stamp,
        "counts": counts,
        "room_and_speech": {
            "both": paired[True, True],
            "room_only": paired[True, False],
            "speech_only": paired[False, True],
            "neither": paired[False, False],
        },
        "clips": rows,
        "controls": controls,
        "false_outputs": extra,
        "release": decide(counts, extra),
        "incomplete": failures,
        "ms_median_max": {
            "init": times(inits),
            "decode": times(timing),
            "eight_clip_request": times(wall),
        },
    }


def check():
    data = evaluate(ARCHIVE.read_bytes())
    assert data == c.read(SUMMARY)
    print(
        json.dumps(
            {
                k: data[k]
                for k in (
                    "counts",
                    "room_and_speech",
                    "false_outputs",
                    "release",
                    "incomplete",
                    "ms_median_max",
                )
            }
        )
    )
    return data


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    for task in ("sources", "record", "publish", "check"):
        mode.add_argument("--" + task, action="store_true")
    args = p.parse_args()
    if args.sources:
        audios = [c.digest(source(k)) for k in inputs()]
        assert audios == fingerprints()
        print("Verified 120 aligned recordings and 8 synthetic controls")
    elif args.record:
        measure()
    else:
        if args.publish:
            data = collect()
            scores = evaluate(data)
            c.write_once(ARCHIVE, data)
            c.write_once(SUMMARY, scores)
        check()
