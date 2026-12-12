"""Offline checks for clock alignment. Optionally exercise the macOS C writer."""

import argparse
import copy
import struct
import subprocess
import tempfile
from pathlib import Path

import observe as obs
from insert import patch


def reject(callback):
    try:
        callback()
    except (AssertionError, ValueError):
        return
    raise AssertionError("Accepted an inconsistent clock log")


def example():
    m = 48000
    header = [
        1,
        obs.CAPACITY,
        5,
        0,
        125,
        3,
        123,
        m,
        12 * m,
        24 * m + 1,
        3,
        1,
        1,
        2,
        1,
        2 * m + 1,
        4 * m,
        m + 1,
        4 * m - 1,
        m,
    ]
    rows = [
        [13 * m - 1, 14 * m - 1, 4, 0],
        [14 * m, 18 * m, 1, 1_000_000],
        [18 * m, 19 * m + 1, 2, 0],
        [19 * m + 1, 21 * m + 1, 0, 0],
        [21 * m + 1, 24 * m + 1, 3, 0],
    ]
    buf = bytearray(obs.HEADER.size + obs.CAPACITY * obs.POINT.size)
    obs.HEADER.pack_into(buf, 0, *header)
    for i, row in enumerate(rows):
        obs.POINT.pack_into(buf, obs.HEADER.size + i * obs.POINT.size, *row)
    return bytes(buf)


def c_test(folder):
    exe = folder / "writer"
    src = Path(__file__).resolve().with_name("control.c")
    subprocess.run(
        ["clang", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2", src, "-o", exe], check=True
    )
    output = folder / "sample"
    subprocess.run([exe, output], check=True)
    assert output.stat().st_mode & 0o777 == 0o600
    raw = output.read_bytes()
    sample = obs.unpack(raw)
    if sample["header"][4:6] == [125, 3]:
        assert raw == example()
    assert [point[2] for point in sample["spans"]] == [4, 1, 2, 0, 3]
    print("PASS macOS writer, single producer, 2 ms threshold, clock units and file format")


def check():
    raw = example()
    record = obs.unpack(raw)
    reject(lambda: obs.unpack(raw[:-1]))
    reject(lambda: obs.unpack(raw[:-1] + b"x"))
    for key, value in (
        (0, 0),
        (1, 91),
        (2, 2),
        (3, 1),
        (5, 0),
        (7, 47000),
        (9, 2),
        (10, 0),
        (16, 0),
        (20, 0),
        (22, 9),
        (23, 5),
        (24, 4),
        (25, 7),
    ):
        broken = bytearray(raw)
        struct.pack_into("<Q", broken, key * 8, value)
        reject(lambda broken=broken: obs.unpack(broken))
    changed = copy.deepcopy(record)
    changed["spans"][1][-1] += 1
    reject(lambda: obs.validate(changed))

    def sync(t):
        guest = {"lo": t * 24000 - 1, "hi": t * 24000 + 1, "ns": t * 1000000 + 500, "hz": 24000000}
        return {"start": t * 24000 - 300, "end": t * 24000 + 800, "guest": guest}

    calibration = [sync(25), sync(47)]
    join = obs.join(record, calibration, [26000500, 45000500])
    assert join["counts"] == {"timer": 1} and join["sensitive"] == 0
    assert join["gaps"][0]["overlap_ns"] == 7000000
    assert join["clocks"]["origin_ns"] == 500
    assert join["clocks"]["drift_ns"] == 0
    assert obs.join(record, calibration, [26000500, 38000500])["gaps"] == []
    assert obs.join(record, calibration, [26000500, 38000501])["counts"] == {"timer": 1}
    reject(lambda: obs.join(record, calibration, [24000000, 41500000]))
    reject(lambda: obs.join(record, calibration, [26000000, 47500000]))
    for change in ({"lo": 0}, {"hi": 1}, {"hz": 24000001}, {"ns": 48_000_000}):
        edited = copy.deepcopy(calibration)
        edited[1]["guest"].update(change)
        reject(lambda edited=edited: obs.calibration(record, edited))
    for change in ({"start": 1234567}, {"end": 12345}):
        edited = copy.deepcopy(calibration)
        edited[0].update(change)
        reject(lambda edited=edited: obs.calibration(record, edited))
    edited = copy.deepcopy(calibration)
    edited[0]["start"] = 1
    edited[0]["guest"]["lo"] -= 2000
    reject(lambda edited=edited: obs.calibration(record, edited))
    short = obs.overlaps(record, [(2_000_000, 29_400_000)], 0)
    assert short[0]["region"] == "unassigned"
    # Assign only time beyond the programmed sleep. Later, two spans
    # tie on overlap and the earlier one wins.
    for a, b, label, idx in (
        (0, 32_000_000, "timer", 1),
        (39_000_000, 60_000_000, "hypervisor", 4),
        (32_000_000, 45_000_000 + 42, "timer", 1),
    ):
        item = obs.overlaps(record, [(a, b)], 0)[0]
        assert (item["region"], item["span"]) == (label, idx), item
    edge = obs.join(record, calibration, [32000500, 45000542])
    assert edge["counts"] == {"timer": 1} and edge["sensitive"] == 1
    reject(lambda: patch(b"unrecognized source"))
    print(
        "PASS exact spans, corrupted receipts, offset drift, reversed brackets and overlap boundaries"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Use Python with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--writer", action="store_true")
    args = parser.parse_args()
    check()
    if args.writer:
        with tempfile.TemporaryDirectory() as d:
            c_test(Path(d))
