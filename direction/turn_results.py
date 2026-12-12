"""Rebuild paired outcomes from the recorded similarities, choices and isolated references."""

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models"))
from fetch_voice import FILES
from follow_rule import choose, native, original

FIELD = ROOT / "docs/evidence/field"
OUTPUT = ROOT / "direction/out/turn/test"
ROWS = FIELD / "turn_trials.jsonl"
SUMMARY = FIELD / "turns.json"
START = 733940
METHODS = ("room", "forward", "follow")
SCORES = ((-3, -3), (3, 3), (-3, 3), (3, -3))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def valid_sha(h):
    return isinstance(h, str) and bool(re.fullmatch("[0-9a-f]{64}", h))


def read(path):
    return json.loads(path.read_bytes())


def useful(c):
    return c["delta_db"] > 0 and c["advantage_db"] >= 3


def summarize(rows, method=None, decision=None):
    chosen = []
    false_match = 0
    for row in rows:
        choices = []
        for key in ("present", "absent"):
            room = row[key]
            i = decision(room["cosines"]) if decision else room["picks"][method]
            choices.append(i)
        if choices[0] is not None:
            chosen.append(row["present"]["choices"][choices[0]])
        false_match += int(choices[1] is not None)
    gains = [v["delta_db"] for v in chosen]
    return {
        "n": len(rows),
        "selected": len(chosen),
        "helped": sum(map(useful, chosen)),
        "other_louder": sum(v["advantage_db"] < 0 for v in chosen),
        "declined": len(rows) - len(chosen),
        "false_match": false_match,
        "mean_change_when_selected_db": statistics.fmean(gains) if gains else None,
        "median_change_when_selected_db": statistics.median(gains) if gains else None,
    }


def speaker(o):
    assert (
        type(o["offset"]) is int
        and o["offset"] >= 0
        and re.fullmatch("[0-9]+-[0-9]+-[0-9]+", o["name"])
    )
    return o["name"].partition("-")[0]


def check_inputs(r, i):
    scene = r["scene"]
    condition, reader = divmod(i, 40)
    assert scene["seed"] == START + i and scene["condition"] == condition
    assert scene["head"] == "subject_" + ("012", "015", "017", "018")[(reader + condition) % 4]
    assert (scene["rotation_deg"] < 0) == bool((reader + condition) % 2)
    assert 42 <= abs(scene["rotation_deg"]) <= 66
    assert 0 < scene["wet"] < 0.35 and 0.9 <= scene["bias"] <= 1.1
    views = ("first", "present", "absent")
    first, present, absent = [scene[k] for k in views]
    assert (
        first["frames"] == 16000 * (3 + (reader + condition) % 3)
        and present["frames"] == absent["frames"] == 96000
    )
    assert present["snr_db"] == absent["snr_db"]
    assert (first["snr_db"], present["snr_db"]) == SCORES[condition]
    assert abs(first["angles_deg"][0]) <= 9 and abs(present["angles_deg"][1]) <= 6
    assert (
        [a - scene["rotation_deg"] for a in first["angles_deg"]]
        == present["angles_deg"]
        == absent["angles_deg"]
    )
    assert len({u["name"] for k in views for u in scene[k]["utterances"]}) == 6
    ids = [[speaker(u) for u in scene[k]["utterances"]] for k in views]
    assert all(len(v) == 2 for v in ids)
    assert ids[0] == ids[1] and ids[0][1] == ids[2][1] and len(set(ids[0] + ids[2])) == 3
    for key in views:
        view = r[key]
        assert valid_sha(view["room"]) and valid_sha(view["front"])
        assert 0 <= view["max_abs"] < 1e-5 and math.isfinite(view["front_change_db"])
    return ids[0][0]


def check_picks(room):
    s = room["cosines"]
    assert len(s) == 4 and all(
        len(v) == 3 and all(f is None or -1.00001 <= f <= 1.00001 for f in v) for v in s
    )
    assert len(room["choices"]) == 4 and math.isfinite(room["baseline_db"])
    for option in room["choices"]:
        assert (
            valid_sha(option["sha256"])
            and math.isfinite(option["delta_db"])
            and math.isfinite(option["advantage_db"])
        )
    meta = room["native"]
    assert all(0 < meta[k] < 60 * 10**9 for k in ("voice_ns", "load_ns", "filter_ns"))
    assert 0 < meta["host_s"] < 70 and meta["valid"] in (0, 1)
    reference = [s[i][k] for i in (2, 3) for k in (1, 2)]
    assert len(meta["scores"]) == 4 and all(
        math.isfinite(v) and abs(v) <= 1.00001 for v in meta["scores"]
    )
    if meta["valid"]:
        assert all(v is not None for v in reference)
        assert max(abs(a - b) for a, b in zip(reference, meta["scores"], strict=True)) < 0.0001
    else:
        assert not any(meta["scores"]) and not meta["pick"]
    assert meta["python_pick"] == choose(s)
    assert (meta["pick"] or None) == native(meta["scores"])
    if meta["pick"]:
        assert 0 <= meta["estimate_max_abs"] < 1e-5
    assert room["picks"] == {
        "room": original(s),
        "forward": original(s, 1),
        "follow": meta["pick"] or None,
    }


def report(plan, rows, encoded):
    assert plan["device"] == "QNX" and plan["split"] == "test"
    assert set(plan["source"]) == {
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
    }
    assert all(digest((ROOT / name).read_bytes()) == h for name, h in plan["source"].items())
    assert plan["voice"] == {name: v[1] for name, v in FILES.items()}
    assert plan["spatial"] == read(FIELD / "direction.json")["programs"]["qnx"]
    assert set(plan["native"]["sources"]) == {
        "direction/front.h",
        "direction/front.c",
        "direction/parameters.inc",
        *(
            "direction/talker/" + n
            for n in (
                "main.c",
                "features.c",
                "features.h",
                "speaker.c",
                "speaker.h",
                "thresholds.h",
                "build.sh",
            )
        ),
    }
    assert all(digest((ROOT / k).read_bytes()) == h for k, h in plan["native"]["sources"].items())
    assert valid_sha(plan["native"]["app"]) and plan["native"]["model"] == FILES["speaker.onnx"][1]
    assert len(rows) == 160
    targets = Counter()
    roster = sorted({speaker(r["scene"]["first"]["utterances"][0]) for r in rows[:40]})
    assert len(roster) == 40
    for i, r in enumerate(rows):
        target = check_inputs(r, i)
        assert target == roster[i % 40]
        targets[target] += 1
        for k in ("present", "absent"):
            check_picks(r[k])
    assert len(targets) == 40 and set(targets.values()) == {4}
    assert len({r[k]["room"] for r in rows for k in ("first", "present", "absent")}) == 480
    results = {method: summarize(rows, method) for method in METHODS}
    pairs = Counter()
    for row in rows:

        def outcome(method, row=row):
            v = row["present"]
            k = v["picks"][method]
            return bool(k is not None and useful(v["choices"][k]))

        pairs[str(int(outcome("room"))) + str(int(outcome("follow")))] += 1
    groups = [
        {
            "snr_db": list(SCORES[j]),
            "summary": {k: summarize(rows[j * 40 : (j + 1) * 40], k) for k in METHODS},
        }
        for j in range(4)
    ]
    runs = [r[k] for r in rows for k in ("present", "absent")]
    metadata = [r["native"] for r in runs]

    def timings(values):
        return [
            statistics.median(values),
            statistics.quantiles(values, n=100, method="inclusive")[98],
            max(values),
        ]

    errors = [
        abs(r["cosines"][i][j] - r["native"]["scores"][(i - 2) * 2 + j - 1])
        for r in runs
        if r["native"]["valid"]
        for i in (2, 3)
        for j in (1, 2)
    ]
    return {
        "plan": plan,
        "native": {
            "requests": len(runs),
            "agreement": sum(m["python_pick"] == (m["pick"] or None) for m in metadata),
            "valid": sum(m["valid"] for m in metadata),
            "max_cosine_error": max(errors),
            "load_s_p50_p99_max": timings([m["load_ns"] / 1.0e9 for m in metadata]),
            "filter_s_p50_p99_max": timings([m["filter_ns"] / 1.0e9 for m in metadata]),
            "speaker_s_p50_p99_max": timings([m["voice_ns"] / 1.0e9 for m in metadata]),
            "host_request_s_p50_p99_max": timings([m["host_s"] for m in metadata]),
        },
        "trials_sha256": digest(encoded),
        "protocol_sha256": digest((ROOT / "direction/TURNS.md").read_bytes()),
        "summary": results,
        "paired_helped_room_follow": dict(pairs),
        "groups": groups,
        "readers": sorted(targets),
        "host_guest_max_abs": max(
            r[k]["max_abs"] for r in rows for k in ("first", "present", "absent")
        ),
        "definition": "Positive change in target SI-SNR and at least 3 dB advantage over the other reader. Pre-mix estimates only.",
    }


def verify():
    if not __debug__:
        raise RuntimeError("Keep verification enabled")
    encoded = ROWS.read_bytes()
    rows = [json.loads(line) for line in encoded.splitlines()]
    saved = read(SUMMARY)
    assert report(saved["plan"], rows, encoded) == saved
    return saved, rows


def publish():
    if not __debug__ or ROWS.exists() or SUMMARY.exists():
        raise RuntimeError("Use --check on existing results with assertions enabled")
    plan = read(OUTPUT / "setup.json")
    rows = [read(OUTPUT / f"{i}.json") for i in range(START, START + 160)]
    encoded = (
        "\n".join(json.dumps(r, separators=(",", ":"), allow_nan=False) for r in rows) + "\n"
    ).encode()
    result = report(plan, rows, encoded)
    ROWS.write_bytes(encoded)
    SUMMARY.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if not parser.parse_args().check:
        publish()
    result, _ = verify()
    print(json.dumps(result["summary"], indent=2))
