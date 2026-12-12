"""Check the paired monitor clocks, counter ranges and recorded delivery windows."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "docs/evidence/field"
REPORT = FIELD / "monitor.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_counters(rows, blocks, capacity):
    old = dict.fromkeys(("accepted", "clock", "discarded", "under", "over", "gapFrames"), 0)
    startup = None
    assert 100 < len(rows) < 225
    for i, row in enumerate(rows):
        assert set(row) == set(old) | {"startup", "speed", "queued", "snapshot"}
        assert row["snapshot"] is (i + 1 == len(rows))
        for key in old:
            assert type(row[key]) == int and row[key] >= old[key], key
        if i and not row["snapshot"]:
            assert row["clock"] - old["clock"] == 4096
        assert row["clock"] % 128 == row["accepted"] % 96 == 0
        assert 0 <= row["gapFrames"] <= row["clock"]
        assert 0.9975 <= row["speed"] <= 1.0025
        assert 0 <= row["queued"] < capacity * 2 and row["queued"] % 2 == 0
        assert row["discarded"] + row["queued"] // 2 <= row["accepted"] <= blocks * 96
        assert bool(row["over"]) == bool(row["discarded"])
        assert bool(row["under"]) == bool(row["gapFrames"])
        if row["startup"] is not None:
            startup = row["startup"] if startup is None else startup
            assert startup >= 0 and startup % 128 == 0
        assert row["startup"] == startup
        old = {key: row[key] for key in old}
    last = rows[-1]
    assert last["accepted"] == blocks * 96 and startup is not None
    return dict(
        startup_ms=startup / 16,
        interruptions=last["under"],
        waiting_ms=last["gapFrames"] / 16,
        startup_plus_waiting_ms=(startup + last["gapFrames"]) / 16,
        overflow=last["over"],
        discarded_frames=last["discarded"],
        final_queue_ms=last["queued"] / 32,
    )


def validate(path):
    report = json.loads(path.read_text())
    assert report["build_record"] == sha(FIELD / "build.json")
    assert report["worklet"] == sha(ROOT / "site/listen/pcm-worklet.js")
    assert report["harness"] == sha(ROOT / "tests/monitor.cjs")
    assert re.fullmatch(r"\d+(?:\.\d+){3}", report["browser"])
    assert len(report["trials"]) == 2
    results = []
    for delayed, trial in enumerate(report["trials"]):
        blocks = trial["blocks"]
        assert trial["delayed"] is bool(delayed)
        assert trial["rate"] == 16000 and trial["source"] == "talk_with_friend" and blocks == 6000
        assert trial["output_gain"] == 0 and trial["sink"] in ("none", "muted")
        assert re.fullmatch(r"[0-9a-f]{64}", trial["pcm_sha256"])
        assert 0 < trial["peak"] <= 0.501188 and 0 <= trial["all_zero"] < blocks
        guest = trial["qnx"]
        assert guest["session"] > 0 and blocks <= guest["source_blocks"] <= blocks + 200
        assert all(type(n) == int and n >= 0 for n in guest["counter_changes"].values())
        receive, delivered = trial["receive_us"], trial["delivery_us"]
        for seq in (receive, delivered):
            assert (
                len(seq) == blocks
                and all(type(n) == int and n >= 0 for n in seq)
                and seq == sorted(seq)
            )
            assert 32e6 < seq[-1] < 54e6
        spans = set()
        for i, (r, d) in enumerate(zip(receive, delivered)):
            assert d >= r
            if delayed and r >= 5_000_000 and r % 5_000_000 < 250_000 and i + 1 < len(receive):
                spans.add(r // 5_000_000)
                end = r - r % 5_000_000 + 250_000
                if end <= receive[-1]:
                    assert d >= end
        if delayed:
            assert {1, 2, 3, 4, 5, 6}.issubset(spans)
        else:
            assert not spans
        modes = ("adaptive", "short", "reserve", "deep")
        results_by_mode = {
            name: check_counters(trial[name], blocks, 4096 if name == "adaptive" else 16384)
            for name in modes
        }
        clocks = [trial[name][-1]["clock"] for name in modes]
        offset = max(clocks) - min(clocks)
        assert offset <= 1024
        starts = [results_by_mode[name]["startup_ms"] for name in modes]
        assert starts == sorted(starts) and len(set(starts)) == len(modes)
        results.append(
            dict(
                blocks=blocks,
                windows=len(spans),
                delayed=bool(delayed),
                **results_by_mode,
                clock_offset_frames=offset,
                max_hold_ms=max(d - r for d, r in zip(delivered, receive)) / 1000,
                guest=guest,
                sink=trial["sink"],
            )
        )
    assert results[0]["guest"]["session"] + 1 == results[1]["guest"]["session"]
    return dict(browser=report["browser"], trials=results, sha256=sha(path))


def check():
    monitor = validate(REPORT)
    result = json.loads((FIELD / "reserve.json").read_text())
    assert result["worklet_sha256"] == sha(ROOT / "site/listen/pcm-worklet.js")
    for k in ("soak", "quiet"):
        assert (
            result[k]["clock_sha256"]
            == json.loads((FIELD / k / "endurance.json").read_text())["host_delivery"]["timing_sha256"]
        )
        for period, n in (("full", 1000000), ("first_30s", 5000)):
            for choice in ("adaptive", "short", "reserve", "deep"):
                item = result[k][period][choice]
                assert (
                    item["blocks"] == n
                    and item["startup_ms"] + item["waiting_ms"] == item["startup_plus_waiting_ms"]
                )
                assert all(
                    math.isfinite(item[m]) and item[m] >= 0
                    for m in ("waiting_ms", "interruptions", "discarded_frames")
                )
    return dict(recorded=result, browser=monitor)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--publish", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    if args.publish:
        value = validate(args.publish)
        with REPORT.open("xb") as f:
            f.write(args.publish.read_bytes())
    summary = check()
    print(json.dumps(summary["browser"], indent=2))
