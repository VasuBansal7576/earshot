"""Reconstruct request occupancy, holds and distinct guest and host timing from the file tests."""

import argparse
import csv
import gzip
import hashlib
import itertools
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "docs/evidence/field/windows"
WORK = ROOT / "out/window-test"
N = 5000
ORDER = (4, 10, 10, 4, 10, 4, 4, 10)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def source_files():
    return {
        p: digest((ROOT / p).read_bytes())
        for p in ("qnx/read_ahead.py", "bridge/earshot_world.py", "docs/READ_AHEAD.md")
    }


def differences(times):
    return [b - a for a, b in itertools.pairwise(times)]


def aligned(filename, entries):
    with filename.open() as stream:
        rows = list(csv.DictReader(stream))
    n = len(rows)
    assert n == N and [int(r["seq"]) for r in rows] == list(range(n))
    send = [int(r["host_send_ns"]) for r in rows]
    recv = [int(r["host_receive_ns"]) for r in rows]
    end = [r["finish_ns"] for r in entries]
    return {
        "host": differences(send),
        "rtt": [b - a for a, b in zip(send, recv)],
        "guest": differences(end),
        "holds": [j for j, r in enumerate(entries) if r["host_repeat"]],
        "big": sum(int(r["ladder"] == 2) for r in entries if not r["host_repeat"]),
    }


def unpack(d, window):
    assert len(d["host"]) == N - 1 and len(d["rtt"]) == N
    assert len(d["guest"]) + 1 == N + len(d["holds"])
    assert all(type(j) == int and j > 0 for k in ["host", "guest", "rtt"] for j in d[k])
    assert all(0 < j <= len(d["guest"]) and type(j) == int for j in d["holds"])
    assert d["holds"] == sorted(set(d["holds"]))
    held = [v - i - 1 for i, v in enumerate(d["holds"])]
    assert all(0 <= s < N for s in held)
    # Packet k+window cannot be sent until k returned.
    sent = [0]
    for x in d["host"]:
        sent.append(sent[-1] + x)
    receive = [s + r for s, r in zip(sent, d["rtt"])]
    assert min(differences(receive)) > 0
    assert all(a <= b for a, b in zip(receive, sent[window:]))
    assert 0 < d["big"] <= N
    return {
        "packets": window,
        "held": [s for s in held if s != N - 1],
        "trailing": held.count(N - 1),
        "host_gaps": sum(x > 12_000_000 for x in differences(receive)),
        "guest_gaps": sum(x > 12_000_000 for x in d["guest"]),
        "round_trip_median_ms": statistics.median(d["rtt"]) / 1e6,
        "big": d["big"],
    }


def interrupted(folder):
    a = folder / "bridge/out/field-hearing"
    cases = []
    for name in [a / "alignment-retries/kitchen/ai_moderate" / str(i) for i in [1, 2]] + [
        a / "kitchen/ai_moderate"
    ]:
        meta = read(name / "meta.json")
        assert meta["trace_sha256"] == digest((name / "trace.jsonl").read_bytes())
        rows = [json.loads(line) for line in (name / "trace.jsonl").read_bytes().splitlines()]
        clock = aligned(name / "timing.csv", rows)
        stat = unpack(clock, 4)
        assert len(stat["held"]) == meta["midstream_repeats"] > 0
        assert read(name / "summary.json")["packet_window"] == 4
        cases.append(
            {"clock": clock, "input": meta["input_pcm_sha256"], "output": meta["output_pcm_sha256"]}
        )
    all_meta = [read(p) for p in a.rglob("meta.json")]
    return {
        "kitchen": cases,
        "build": digest((folder / "docs/evidence/field/build.json").read_bytes()),
        "trial_count": len(all_meta),
        "midstream_count": sum(r["midstream_repeats"] for r in all_meta),
    }


def series(cases):
    assert len(cases) == len(ORDER)
    results = []
    for w, row in zip(ORDER, cases, strict=True):
        expected = unpack(row["clock"], w)
        receipt = row["receipt"]
        assert all(receipt[k] == v for k, v in expected.items())
        results.append(receipt)
    assert len({r["input"] for r in results}) == 1
    counts = {str(w): sum(len(r["held"]) for r in results if r["packets"] == w) for w in (4, 10)}
    return results, counts


def summary(payload):
    assert payload["files"] == source_files()
    failed = payload["interrupted"]
    assert len(failed["kitchen"]) == 3
    results, counts = series(payload["cases"])
    extra, uncut_counts = series(payload["untrimmed"])
    assert {x["input"] for x in failed["kitchen"]} == {extra[0]["input"]}
    assert extra[0]["input"] == "c3d3127c726d584de5dc12b0e2e0e7df764b2eacb1691803cf5212f674a699c5"
    with (ROOT / "docs/evidence/field/scenes.csv").open() as f:
        (kitchen,) = [row for row in csv.DictReader(f) if row["scene"] == "kitchen"]
    assert results[0]["input"] == kitchen["input_pcm_sha256"] != extra[0]["input"]
    interrupted_results = [unpack(x["clock"], 4) for x in failed["kitchen"]]
    assert all(len(x["held"]) > 0 for x in interrupted_results)
    return {
        "rebuild_attempt": {k: v for k, v in failed.items() if k != "kitchen"},
        "kitchen_retries": interrupted_results,
        "paired": results,
        "midstream": counts,
        "untrimmed": extra,
        "untrimmed_midstream": uncut_counts,
        "chosen": 10 if counts["10"] == 0 or counts["10"] < counts["4"] else 4,
    }


def check():
    data = (BASE / "clocks.json.gz").read_bytes()
    with gzip.open(BASE / "clocks.json.gz") as f:
        raw = f.read(3_000_001)
    assert len(raw) <= 3_000_000
    outcome = summary(json.loads(raw))
    assert read(BASE / "summary.json") == dict(outcome, clock_sha256=digest(data))
    print(
        "PASS three interrupted and 16 paired takes. Holds on original and untrimmed files",
        outcome["midstream"],
        outcome["untrimmed_midstream"],
        "window",
        outcome["chosen"],
    )


def publish(path):
    payload = {"files": source_files(), "interrupted": interrupted(path)}
    for target, root in (("cases", WORK), ("untrimmed", WORK.with_name("window-test-untrimmed"))):
        payload[target] = []
        for i, entry in enumerate(read(root / "records.json"), start=1):
            location = root / str(i)
            clock = aligned(location / "timing.csv", read(location / "trace.json"))
            payload[target].append({"receipt": entry, "clock": clock})
    outcome = summary(payload)
    data = gzip.compress(json.dumps(payload, separators=(",", ":")).encode(), mtime=0)
    assert len(gzip.decompress(data)) <= 3_000_000
    BASE.mkdir()
    (BASE / "clocks.json.gz").write_bytes(data)
    (BASE / "summary.json").write_text(
        json.dumps(dict(outcome, clock_sha256=digest(data)), indent=2) + "\n"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--publish", type=Path)
    args.add_argument("--check", action="store_true")
    request = parser.parse_args()
    if not __debug__:
        raise SystemExit("Use assertions")
    if request.publish:
        publish(request.publish)
    check()
