"""Negative controls for the linked word, kernel and source data."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qnx"))
from lesson import published, reconcile


def reject(args):
    try:
        reconcile(*args)
    except (AssertionError, ValueError):
        return
    raise AssertionError("Invalid capture accepted")


def run():
    rows, audio, trace, kernel, demo = published("word")
    good = reconcile(rows, audio, trace, kernel, demo)
    i = good["first"]
    for field, invalid in (
        ("sequence", rows[i - 1]["sequence"]),
        ("lane", "BIG"),
        ("sample_offset", 0),
        ("finish_vs_request_ms", 0),
        ("abs_peak", 0),
    ):
        trial = rows.copy()
        trial[i] = {**trial[i], field: invalid}
        reject((trial, audio, trace, kernel, demo))
    for bad_audio in (audio[:-768], audio[:8] + b"FAIL" + audio[12:]):
        reject((rows, bad_audio, trace, kernel, demo))
    events = [e for e in kernel["traceEvents"] if e["name"] != "BIG thread died"]
    reject((rows, audio, trace, {"traceEvents": events}, demo))
    reject((rows, audio, dict(trace, pids=[4, 4]), kernel, demo))
    reject((rows, audio, dict(trace, blocks=trace["blocks"][1:]), kernel, demo))
    print("PASS 10 altered lesson records rejected")


if __name__ == "__main__":
    run()
