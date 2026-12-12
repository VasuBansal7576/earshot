"""Negative controls for the linked word, kernel and source data."""

import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qnx"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from codelab import MINUTES, SLUG, convert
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
    sha = "a" * 40
    draft = convert(sha)
    assert draft.startswith(f"id: {SLUG}\n") and draft.count("Duration: ") == len(MINUTES)
    assert "status: draft" in draft and "published: YYYY-MM-DD" in draft
    assert "](" + ".." not in draft and "](" + "evidence/" not in draft
    assert f"/archive/{sha}.zip" in draft and f"/blob/{sha}/qnx/src/out.c" in draft
    assert "site/trace.html?take=word#quiz" in draft and "site/trace.html?take=pause#quiz" in draft
    dated = convert(sha, date(2001, 12, 15))
    assert "status: published" in dated and "published: 2001-12-15" in dated
    print("PASS codelab draft and release metadata, interactive links, local lesson inputs")


if __name__ == "__main__":
    run()
