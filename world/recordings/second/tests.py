"""Exercise the offline rule, archive parser and worker protocol using made-up input."""

import argparse
import io
import json
import struct
import subprocess
import zipfile

import collection as c
import datasets as d
import decision
import evidence
import numpy as np
import run
import score


def refused(call):
    try:
        call()
    except (AssertionError, ValueError, struct.error, OverflowError, zipfile.BadZipFile):
        return
    raise AssertionError("Corrupted score record accepted")


def exercise():
    decision.controls()
    packet = b"EAR2" + struct.pack("<III", 7, 4, d.STEP)
    dtype = "<Q7f"
    data = packet + struct.pack(dtype, d.BUDGET, *([0.5] * 7))

    def decode(x):
        return list(run.parse(x, [[4, d.STEP]]))

    assert len(decode(data)) == 1
    for x in (
        b"",
        data[:-1],
        data + b"1",
        data[1:],
        b"EAR1" + data[4:],
        data[:8] + struct.pack("<I", 3) + data[12:],
        data[:12] + struct.pack("<I", d.STEP + 1) + data[16:],
        packet + struct.pack(dtype, 0, *([0.5] * 7)),
    ):
        refused(lambda source=x: decode(source))
    for x in (float("inf"), float("nan"), -0.01, 1.01):
        refused(lambda value=x: decode(data[:-4] + struct.pack("<f", value)))
    assert evidence.base_timing(b"\0\2\0\4\0\1") == {"siren": 5, "horn": 3, "any": 1}
    assert score.info({"siren": 96}, {0: 0, 96: 8, 192: 32}, 192)["siren"]["energy_left"] == 0.75
    assert score.info({"siren": 192}, {0: 0, 133: 9}, 133)["siren"]["energy_left"] == 0
    assert score.info({"siren": None}, {0: 0, 24: 18}, 24)["siren"]["energy_left"] is None
    # Clock reset and two-second hold. A gap between two events may be
    # larger than a single window, so count episodes on the original clock.
    x = np.zeros(d.RATE * 3600 // d.STEP, dtype=[("ns", "<u8"), ("scores", "<f4", (7,))])
    x["ns"] = 1
    x["scores"][[0, 8, 17, 20, 30, -1], 0] = 1
    x["scores"][19, -1] = 1
    x["ns"][30] = d.BUDGET + 1
    limits = {kind: {"single": 80, "consecutive": 50} for kind in decision.KEYS}
    results = score.negative([x], {"catalog": [[1, d.RATE * 3600]]}, limits)
    assert results["start_ms"] == [300, 4380] and results["detections"] == 5
    assert results["horns"] == 1 and results["sirens"] == 4
    for frame in [d.STEP, d.STEP + d.ALLOW, d.STEP + d.ALLOW + 1]:
        hits = score.guess(x[:1], frame, limits)[1]
        assert (hits["siren"] is not None) == (frame > d.STEP + d.ALLOW)
    all_ids = set()
    users = set()
    for phase, size, expected in zip(evidence.CLIPS, [386, 331, 288], [219, 146, 176], strict=True):
        rows = c.subset(phase)
        authors = {x["by"] for x in rows}
        ids = {x["id"] for x in rows}
        assert len(rows) == len(ids) == size and len(authors) == expected
        assert authors.isdisjoint(users) and ids.isdisjoint(all_ids)
        if phase != "eval":
            assert all(c.partition(user) == phase for user in authors)
        all_ids.update(ids)
        users.update(authors)
    print("Passed cohort, expiry, hold, partial-block, signal energy and malformed response checks.")


def host():
    binary = c.OUT / "classify"

    def execute(raw):
        result = subprocess.run(
            [binary, "events", run.MODEL], capture_output=True, input=raw, timeout=20, check=False
        )
        assert result.stderr.startswith(b"Host test\n")
        return result

    packet = d.message(1, np.arange(d.STEP * 3, dtype=float) / 40000)
    for raw, expected in [
        (b"", 21),
        (packet[:5], 12),
        (packet[:-1], 16),
        (packet + packet, 13),
        (packet[:4] + bytes(4), 13),
        (struct.pack("<II", 1, 16000 * 3600 + 1), 13),
        (packet[:-4] + struct.pack("<f", float("nan")), 17),
        (packet[:-4] + struct.pack("<f", 17), 17),
    ]:
        assert execute(raw).returncode == expected
    start = packet[:8] + packet[8 : 8 + 4 * d.STEP]
    altered = start + bytes(len(packet) - len(start))
    blank = d.message(2, np.zeros(1))
    replay = execute(
        packet + blank + struct.pack("<I", 3) + altered[4:] + struct.pack("<I", 4) + packet[4:]
    )
    assert replay.returncode == 0
    a, z, b, again = run.parse(
        replay.stdout, [[1, d.STEP * 3], [2, 1], [3, d.STEP * 3], [4, d.STEP * 3]]
    )
    assert not len(z)
    assert np.array_equal(a["scores"][0], b["scores"][0])
    assert np.array_equal(a["scores"], again["scores"])
    print(
        "Verified invalid packets stop the C worker, preceding scores survive future edits and the next clip starts clean."
    )


def corruption():
    payload = evidence.load()
    # Non-self-consistent class, ID, file, duration and clock claims all fail.
    for field, value in [
        ("source", ""),
        ("received", "f" * 64),
        ("windows", 1),
        ("phase", "tune"),
        ("catalog", [[1, d.STEP]]),
        ("worker", "a" * 64),
        ("thresholds", "0" * 64),
    ]:
        changed = dict(payload)
        key = "check/receipt.json"
        changed[key] = json.dumps({**json.loads(payload[key]), field: value}).encode()
        refused(lambda data=changed: evidence.readouts(data, "check"))
    copied = dict(payload)
    content = json.loads(copied["check/energy.json"])
    content[0][-1] += 1
    copied["check/energy.json"] = json.dumps(content).encode()
    windows, receipt = evidence.readouts(copied, "check")
    refused(lambda: list(evidence.file_records("check", copied, windows, receipt)))
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("../out", "")
    refused(lambda: evidence.load(f))
    print("Rejected tampered baseline energy, deployment, set, time and archive membership.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", action="store_true")
    parser.add_argument("--archive", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    exercise()
    if args.host:
        host()
    if args.archive:
        corruption()
