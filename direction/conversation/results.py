"""Reconstruct the paired comparisons and verify the public records without running a model."""

import argparse
import csv
import io
import json
import math
import re

import cases as c
import numpy as np
from guest_pair import SOURCES

KINDS = ("head_on", "slight_turn", "diffuse", "alone", "off_axis", "same_direction")
FIELDS = (
    "scene",
    "recipe",
    "arm",
    "profile",
    "seed",
    "reference",
    "signal",
    "window",
    "delay",
    "trimmed",
    "scorer",
    "haspi",
)
DRAWS = 10000


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def lines(path):
    return [json.loads(x) for x in path.read_text().splitlines()]


def package(rows):
    return "".join(json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n" for r in rows).encode()


def gather():
    captures = []
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=FIELDS, lineterminator="\n")
    writer.writeheader()
    for name in c.scenes():
        row = c.read(c.OUT / name / "room.json")
        for item in row["takes"]:
            path = c.finished(name, item["arm"])
            assert c.read(path / "capture.json") == item
            assert c.digest((path / "trace.jsonl.gz").read_bytes()) == item["trace"]
        captures.append(row)
        for arm in c.ALL:
            writer.writerow(c.read(c.OUT / name / f"score-{arm}.json"))
    angles = [c.read(c.OUT / f"angle-{771043 + i}/angle.json") for i in range(180)]
    return package(captures), package(angles), output.getvalue().encode()


def paired(table, base, method):
    differences = np.array([r[method] - r[base] for r in table])
    assert len(differences) and np.isfinite(differences).all()
    rng = np.random.default_rng(0)
    picks = rng.integers(0, len(table), size=(DRAWS, len(table)))
    interval = np.percentile(differences[picks].mean(axis=1), [2.5, 97.5])
    return {
        "mean": float(differences.mean()),
        "median": float(np.median(differences)),
        "ci95": interval.tolist(),
        "higher": int((differences > 0).sum()),
        "lower": int((differences < 0).sum()),
        "tied": int((differences == 0).sum()),
        "min": float(differences.min()),
        "max": float(differences.max()),
        "lowest": table[int(differences.argmin())]["scene"],
        "highest": table[int(differences.argmax())]["scene"],
    }


def group(rows):
    # All arms are on one table, so the resampling unit is the scene.
    return {
        "n": len(rows),
        "means": {m: float(np.mean([r[m] for r in rows])) for m in c.ALL},
        "combined_minus": {m: paired(rows, m, "combined") for m in c.ALL[:-1]},
        "speech_minus_room": paired(rows, "room", "speech"),
        "speech_minus_fit": paired(rows, "fit", "speech"),
    }


def processing(item, helper):
    assert item["app"] == helper["app"]
    assert all(sha(item[k]) for k in ("app", "room", "file", "front", "combined"))
    assert all(type(item[k]) is int and item[k] > 0 for k in ("front_ns", "speech_ns", "request_ns"))
    assert item["front"] != item["combined"]


def probe(rows, helper):
    original = lines(c.FIELD / "direction_trials.jsonl")
    assert len(rows) == len(original) == 180
    pairs = {"front": [], "combined": [], "browser": []}
    for i, (row, previous) in enumerate(zip(rows, original, strict=True)):
        assert (
            row["seed"] == previous["seed"] == 771043 + i
            and row["kind"] == previous["kind"] == KINDS[i % 6]
        )
        assert (
            row["source"] == previous["data_sha256"]
            and row["processing"]["front"] == previous["qnx_sha256"]
        )
        assert row["before"] == previous["before"] and row["front"] == previous["after"]
        assert len(row["combined"]) == 3 and np.isfinite(row["combined"]).all()
        processing(row["processing"], helper)
        if i < 6:
            for method, errors in pairs.items():
                metrics = row["parity"][method]
                assert (
                    0 <= metrics["max_abs"] < 1e-4 and 0 <= metrics["error"] < 1e-6 * metrics["signal"]
                )
                errors.append(metrics)
    groups = {}
    for kind in KINDS:
        match = [r for r in rows if r["kind"] == kind]
        before, front, after = [
            np.array([r[k][1] for r in match]) for k in ("before", "front", "combined")
        ]
        assert len(match) == 30
        groups[kind] = {
            "n": len(match),
            "si_snr_db": float(np.mean(after)),
            "front_gain_db": float(np.mean(front - before)),
            "combined_gain_db": float(np.mean(after - before)),
            "better": int((after > before).sum()),
            "worse": int((after < before).sum()),
            "vs_front_db": float(np.mean(after - front)),
            "better_than_front": int((after > front).sum()),
        }
    return {
        "groups": groups,
        "parity": {
            k: {
                "n": 6,
                "max_abs": max(m["max_abs"] for m in vals),
                "snr_db": 10
                * math.log10(sum(m["signal"] for m in vals) / (sum(m["error"] for m in vals) + 1e-30)),
            }
            for k, vals in pairs.items()
        },
    }


def recording(take, scene, arm, engine, model):
    assert take["arm"] == arm and take["scene"] == scene["scene"]
    assert take["room"] == scene["input"] and take["guest"] == engine
    assert take["fit"] == "moderate" and take["gains"] == [6, -20]
    assert sha(take["pcm"]) and sha(take["trace"])
    assert take["candidate"] == (model[arm] if arm in ("front", "combined") else None)
    assert type(take["interrupted"]) is list and len(take["interrupted"]) <= 2
    assert all(s and isinstance(s, str) for s in take["interrupted"])
    assert take["first_ns"] < take["last_ns"] and take["max_interval_ns"] > 0
    assert all(
        type(take[k]) is int and take[k] >= 0
        for k in ("zeros", "held", "late", "warnings", "missing", "session", "first_id")
    )
    assert 0 < take["peak"] <= 10 ** (-6 / 20) + 1e-7
    assert take["zeros"] < c.BLOCKS and take["warnings"] + take["missing"] <= c.BLOCKS
    assert take["late"] < c.BLOCKS + take["held"] and (take["late"] > 0) == (
        take["max_interval_ns"] > 12000000
    )
    assert len(take["ladder"]) == 3 and sum(take["ladder"]) == c.BLOCKS
    assert all(type(i) is int and i >= 0 for i in take["ladder"])
    assert take["ladder"][0] == c.BLOCKS if arm == "fit" else take["ladder"][2] > 0


def validate(rows, scores, identity):
    engine = identity["guest"]["app"]
    helper = identity["helper"]
    assert engine == c.digest((c.FIELD / "build.json").read_bytes())
    assert identity["plan"] == c.digest(c.PLAN.read_bytes()) and sha(helper["app"])
    assert helper["sources"] == {k: c.digest((c.ROOT / k).read_bytes()) for k in SOURCES}
    assert identity["guest"]["count"] == len(c.read(c.FIELD / "build.json")["deployed"])
    assert identity["guest"]["guest"].startswith("QNX 8.0") and sha(identity["guest"]["controller"])
    expected = c.scenes()
    assert len(rows) == len(expected) == 170 and len(scores) == 850
    all_takes = []
    table = []
    scorer = c.scorer()
    for i, (row, scene) in enumerate(zip(rows, expected.values(), strict=True)):
        assert all(row[k] == v for k, v in scene.items())
        info = row["processing"]
        processing(info, helper)
        assert info["room"] == scene["input"]
        samples = {"room": scene["input"]}
        for arm, take in zip(c.order(scene["index"]), row["takes"], strict=True):
            recording(take, row, arm, engine, info)
            samples[arm] = take["pcm"]
            all_takes.append(take)
        match = dict(scene)
        for arm, s in zip(c.ALL, scores[5 * i : 5 * i + 5], strict=True):
            assert (
                tuple(s) == FIELDS and s["scene"] == scene["scene"] and s["recipe"] == scene["recipe"]
            )
            assert s["arm"] == arm and s["profile"] == "moderate"
            assert int(s["seed"]) == c.seed(scene["scene"]) and int(s["window"]) == c.WINDOW
            assert s["reference"] == scene["dry"] and s["signal"] == samples[arm]
            assert sha(s["trimmed"]) and s["scorer"] == scorer
            assert int(s["delay"]) == (0 if arm == "room" else c.DELAY)
            match[arm] = float(s["haspi"])
            assert 0 <= match[arm] <= 1
        table.append(match)
    assert len({t["trace"] for t in all_takes}) == len(all_takes) == 680
    return table, all_takes


def percentile_ms(rows):
    return {
        key[:-3]: np.percentile([r["processing"][key] / 1e6 for r in rows], [50, 99, 100]).tolist()
        for key in ("front_ns", "speech_ns", "request_ns")
    }


def summary(identity, packed):
    raw, tests, csv_data = packed
    rows, probes = ([json.loads(x) for x in data.splitlines()] for data in (raw, tests))
    scores = list(csv.DictReader(io.StringIO(csv_data.decode())))
    table, takes = validate(rows, scores, identity)
    main = [r for r in table if c.primary(r)]
    assert len(main) == 57
    control = {
        key: sum(t[key] for t in takes) for key in ("warnings", "missing", "held", "late", "zeros")
    }
    control.update(
        excluded=sum(len(t["interrupted"]) for t in takes),
        completed=len(takes),
        peak=max(t["peak"] for t in takes),
        ladder={
            m: np.sum([t["ladder"] for t in takes if t["arm"] == m], axis=0).tolist() for m in c.ARMS
        },
    )
    return {
        "identity": identity,
        "score_sha256": c.digest(csv_data),
        "probes_sha256": c.digest(tests),
        "recordings_sha256": c.digest(raw),
        "frames": c.WINDOW,
        "method": "HASPI v2, better ear, moderate. Paired by whole scene, 10,000 bootstrap means, seed 0.",
        "primary": group(main),
        "all": group(table),
        "by_recipe": {k: group([r for r in table if r["recipe"] == k]) for k in c.RECIPES},
        "angle": probe(probes, identity["helper"]),
        "audio": control,
        "preparation_ms_p50_p99_max": percentile_ms(rows),
    }


def check():
    data = c.read(c.SUMMARY)
    packed = [p.read_bytes() for p in (c.CAPTURES, c.PROBES, c.SCORES)]
    assert summary(data["identity"], packed) == data
    return data


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--publish", action="store_true")
    if not __debug__:
        raise SystemExit("Assertions required")
    if args.parse_args().publish:
        packed = gather()
        data = summary(c.read(c.OUT / "identity.json"), packed)
        for path, content in zip((c.CAPTURES, c.PROBES, c.SCORES), packed, strict=True):
            c.write_once(path, content)
        c.write_once(c.SUMMARY, data)
    results = check()
    for key, stats in [
        ("primary", results["primary"]),
        ("all", results["all"]),
        *results["by_recipe"].items(),
    ]:
        delta = stats["combined_minus"]["speech"]
        print(key, stats["n"], round(delta["mean"], 4), delta["ci95"], delta["higher"], delta["lower"])
    print("PASS 170 five-way comparisons, 680 QNX renders, 180 angle probes and paired resampling.")
