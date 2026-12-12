"""Low-cost controls for the dual filter, including damaged and mispaired records."""

import argparse
import csv
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "direction/conversation"))
import cases as c
import guest_pair as g
import results as r


def rejects(action):
    try:
        action()
    except (ValueError, AssertionError, RuntimeError, InterruptedError):
        return
    raise AssertionError("Malformed example was accepted")


def controls():
    original = np.ones((96, 2), dtype="<f4") * 0.05
    for x in (original[1:], original[:, 0], original[:0], original * 22, original * np.nan):
        rejects(lambda x=x: g.encode(x))
    assert len(g.encode(original)) == 772
    count = b"blocks=1 front_ns=3 speech_ns=4\n"
    header = g.HEADER + b"\n" + count
    samples = np.zeros((2, 96), "<f4")
    samples[:, 64:] = 0.5
    valid = samples.tobytes()

    def parse(payload, log=header):
        return g.unpack(subprocess.CompletedProcess([], 0, payload, log), 96)

    assert np.array_equal(parse(valid)[1], samples[1])
    for data in (valid[4:], valid + b"\0", b"", np.ones_like(samples).tobytes()):
        rejects(lambda data=data: parse(data))
    for log in (count, b"Host reference\n" + count, b"", header.replace(b"blocks=1", b"blocks=3")):
        rejects(lambda log=log: parse(valid, log))
    for bad in (np.nan, np.inf, -1.01):
        samples[1, 78] = bad
        rejects(lambda: parse(samples.tobytes()))
    rows = [
        {"scene": str(a), "speech": 0.3, "combined": b} for a, b in enumerate([0.35, 0.02, 0.8, 0.3])
    ]
    stats = r.paired(rows, "speech", "combined")
    assert (stats["higher"], stats["lower"], stats["tied"]) == (2, 1, 1)
    assert stats["lowest"] == "1" and stats["highest"] == "2"
    assert np.isclose(stats["mean"], (0.05 - 0.28 + 0.5) / 4)
    assert len(c.scenes()) == 170
    assert sum(c.primary(s) for s in c.scenes().values()) == 57
    for k in range(4):
        assert {c.order(i)[k] for i in range(30, 34)} == set(c.ARMS)
    # Exercise both a stalled read with pending input and a real cancellation.
    flag = g.Preparation()
    big = bytes(range(256)) * 2048
    with patch.object(g, "SSH", [sys.executable, "-c"]):
        slow = "import sys,time;time.sleep(.3);sys.stdout.buffer.write(sys.stdin.buffer.read())"
        assert g.communicate(slow, big, flag).stdout == big
        timer = threading.Timer(0.05, flag.set)
        start = time.monotonic()
        timer.start()
        try:
            rejects(lambda: g.communicate("import time;time.sleep(5)", big, flag))
        finally:
            timer.join()
        assert time.monotonic() - start < 2
        rejects(lambda: g.communicate(slow, big, flag))
    print("PASS speech-in-front validity, alignment, request cancellation and paired counts.")


def recordings():
    data = c.read(c.SUMMARY)
    rows = r.lines(c.CAPTURES)
    with c.SCORES.open() as f:
        scores = list(csv.DictReader(f))
    summary = r.validate(rows, scores, data["identity"])
    assert len(summary[0]) == 170 and len(summary[1]) == 680

    def check():
        r.validate(rows, scores, data["identity"])

    for row, key, bad in (
        (rows[0], "input", "0" * 64),
        (rows[0]["processing"], "combined", "3" * 64),
        (rows[0]["takes"][0], "gains", [0, 0]),
        (rows[0]["takes"][0], "ladder", [0, 1, 999]),
        (rows[0]["takes"][3], "candidate", None),
        (rows[1]["takes"][2], "pcm", rows[0]["takes"][2]["pcm"]),
        (rows[1]["takes"][0], "fit", "mild"),
        (scores[1], "seed", str(c.seed(rows[1]["scene"]))),
        (scores[2], "haspi", "NaN"),
        (scores[3], "window", "96000"),
        (scores[4], "arm", "room"),
        (scores[2], "delay", "64"),
    ):
        before = row[key]
        assert before != bad
        row[key] = bad
        rejects(check)
        row[key] = before
    rows[0]["takes"].reverse()
    rejects(check)
    probes = r.lines(c.PROBES)
    probes[4]["processing"]["front"] = probes[5]["processing"]["front"]
    rejects(lambda: r.probe(probes, data["identity"]["helper"]))
    print(
        "PASS switched recordings, wrong configuration, altered estimates, seeds, scores and angles rejected."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--records", action="store_true")
    if not __debug__:
        raise SystemExit("Assertions required")
    if p.parse_args().records:
        recordings()
    else:
        controls()
