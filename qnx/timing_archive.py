"""Replay a paced QNX session without an image, scheduler log, private audio or guest clock."""

import argparse
import csv
import gzip
import hashlib
import json

import numpy as np
import soundfile as sf
from delivery import percentiles
from timing_run import (
    BLOCKS,
    LANES,
    OUTPUT,
    WORKERS,
    D,
    E,
    digest,
    join,
    lines,
    read,
    require,
    write,
)

PATH = E / "stream.ns.gz"
REPORT = E / "timing.json"
FORMAT = "earshot-stream-v1"


def packed(values):
    raw = np.asarray(values, dtype=np.int64)
    stored = raw.astype("<i4")
    require(np.array_equal(raw, stored), "Value doesn't fit in the archive")
    return stored.tobytes()


def pack(report, folder=D):
    """Discard only redundant keys after validating both rotations and every source-worker join."""
    for k, expected in report["capture_sha256"].items():
        require(expected == digest(folder / k), f"Capture changed: {k}")
    original = join(lines(OUTPUT, folder), lines(WORKERS, folder), BLOCKS, report["output_ticks"])
    require(
        all(report[k] == v for k, v in original.items()), "Regenerate timing.json from the same capture"
    )
    initial = prior = None
    ticks = []
    for row in lines(OUTPUT, folder):
        start = row["arrival_ns"]
        if initial is None:
            initial = prior = start
        monitor = row["safety_ready_ns"]
        require(not monitor or monitor >= start, "Monitor timestamp precedes source")
        ticks.append(
            (
                start - prior,
                row["finish_ns"] - start,
                monitor - start if monitor else -1,
                6_000_000 - round(row["slack_ms"] * 1e6),
                row["ladder"] + 4 * row["host_repeat"],
            )
        )
        prior = start
    workers = {lane: np.full((3, BLOCKS), -1, dtype=np.int64) for lane in LANES[1:]}
    for row in lines(WORKERS, folder):
        start, end = row["step_begin_ns"], row["step_end_ns"]
        workers[row["worker"]][:, row["seq"]] = (
            start - row["arrival_ns"],
            end - start,
            row["ready_ns"] - end,
        )
    with (folder / "timing.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        sent, received = np.array(
            [(int(r["host_send_ns"]), int(r["host_receive_ns"])) for r in reader], dtype=np.int64
        ).T
    x, rate = sf.read(folder / "out.wav", dtype="float32", always_2d=True)
    require(x.shape == (96 * BLOCKS, 2) and rate == 16000, "Audio shape")
    peaks = np.max(abs(x.reshape(-1, 192)), axis=1).astype("<f4")
    header = {
        "format": FORMAT,
        "session": report["session"],
        "blocks": BLOCKS,
        "ticks": len(ticks),
        "first_send_ns": int(sent[0]),
    }
    body = (
        json.dumps(header, separators=(",", ":")).encode()
        + b"\n"
        + packed(np.asarray(ticks).T)
        + b"".join(packed(w) for w in workers.values())
        + packed(np.diff(sent, prepend=sent[0]))
        + packed(received - sent)
        + peaks.tobytes()
    )
    return gzip.compress(body, compresslevel=4, mtime=0)


def transport(sent, received):
    require(
        sent.shape == received.shape == (BLOCKS,)
        and np.all(received >= sent)
        and np.all(np.diff(sent) >= 0)
        and np.all(np.diff(received) >= 0),
        "Host timestamp order",
    )
    # Recover byte-for-byte the bridge CSV used in the capture, including line endings.
    h = hashlib.sha256(b"seq,host_send_ns,host_receive_ns,round_trip_ms\r\n")
    for i, (s, r) in enumerate(zip(sent.tolist(), received.tolist(), strict=True)):
        h.update(f"{i},{s},{r},{(r - s) / 1e6:.6f}\r\n".encode("ascii"))
    dt = np.diff(received)
    return {
        "blocks": BLOCKS,
        "timing_sha256": h.hexdigest(),
        "return_interval_p50_p99_max_ms": percentiles(dt),
        "over_12ms": int((dt > 12_000_000).sum()),
        "over_24ms": int((dt > 24_000_000).sum()),
        "over_48ms": int((dt > 48_000_000).sum()),
        "round_trip_p50_p99_max_ms": percentiles(received - sent),
        "sent_first_to_last_return_s": float((received[-1] - sent[0]) / 1e9),
        "physical_playback": False,
    }


def replay(body, report):
    raw, payload = body.split(b"\n", 1)
    header = json.loads(raw)
    count = header["ticks"]
    require(
        header["format"] == FORMAT
        and header["blocks"] == BLOCKS
        and BLOCKS <= count <= 2 * BLOCKS
        and count == report["output_ticks"]
        and header["session"] == report["session"]
        and header["first_send_ns"] > 0,
        "Invalid timing header",
    )
    require(len(payload) == 4 * (5 * count + 9 * BLOCKS), "Unexpected archive length")
    fields = np.frombuffer(payload, dtype="<i4").astype(np.int64)
    dt, elapsed, safety, work, code = fields[: 5 * count].reshape(5, count)
    by_source = fields[5 * count :].reshape(9, BLOCKS)
    peaks = np.frombuffer(payload, dtype="<f4", offset=len(payload) - 4 * BLOCKS)
    require(
        np.isfinite(peaks).all() and peaks.min() >= 0 and float(peaks.max()) == report["peak"],
        "Invalid peaks",
    )
    require(
        report["stream"]
        == {"received": BLOCKS, "seq_errors": 0, "silent_blocks": int((peaks == 0).sum())},
        "Stream counts differ",
    )
    held = code >= 4
    require(
        np.all((code >= 0) & (code <= 6) & (code != 3)) and not held[0] and np.sum(~held) == BLOCKS,
        "Lane code or source count",
    )
    require(
        dt[0] == 0
        and np.array_equal(dt[1:] == 0, held[1:])
        and dt.min() >= 0
        and work.min() >= 0
        and safety.min() >= -1
        and elapsed.min() >= 0,
        "Invalid tick",
    )
    # The guest time origin is arbitrary. One nanosecond distinguishes the first stamp from zero (missing).
    start = np.cumsum(dt) + 1
    source = np.cumsum(~held) - 1
    ticks = (
        {
            "session": header["session"],
            "id": i + 1,
            "seq": int(source[i]),
            "arrival_ns": int(t),
            "finish_ns": int(t + elapsed[i]),
            "host_repeat": bool(held[i]),
            "ladder": int(code[i] % 4),
            "safety_ready_ns": int(t + safety[i]) if safety[i] >= 0 else 0,
            "slack_ms": (6_000_000 - int(work[i])) / 1e6,
        }
        for i, t in enumerate(start)
    )
    arrivals = start[~held]

    def observations():
        for k, lane in enumerate(LANES[1:]):
            stamps = by_source[3 * k : 3 * k + 3]
            require(
                np.all((stamps == -1).all(axis=0) | (stamps >= 0).all(axis=0)), "Partial worker stamp"
            )
            for i in np.flatnonzero(stamps[0] >= 0):
                a, b, c = stamps[:, i]
                t = arrivals[i]
                yield {
                    "worker": lane,
                    "id": int(i) + 1,
                    "seq": int(i),
                    "arrival_ns": int(t),
                    "step_begin_ns": int(t + a),
                    "step_end_ns": int(t + a + b),
                    "ready_ns": int(t + a + b + c),
                }

    result = join(ticks, observations(), BLOCKS, count)
    for key, value in result.items():
        require(report[key] == value, f"Replay mismatch: {key}")
    require(by_source[6, 0] == 0, "First host delta")
    sent = header["first_send_ns"] + np.cumsum(by_source[6])
    delivery = transport(sent, sent + by_source[7])
    require(
        delivery == report["host_delivery"]
        and delivery["timing_sha256"] == report["capture_sha256"]["timing.csv"],
        "Host timing mismatch",
    )
    print(
        f"Verified {BLOCKS:,} stereo peaks, {count:,} output ticks, "
        f"{sum(x['n'] for x in result['model_compute_all'].values()):,} completed steps, "
        f"{result['intervals_over_12ms']} gaps over 12 ms and the original return CSV."
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", action="store_true")
    group.add_argument("--check", action="store_true")
    args = p.parse_args()
    report = read(REPORT)
    if args.publish:
        archive = pack(report)
        replay(gzip.decompress(archive), report)
        PATH.write_bytes(archive)
        report["replay"] = {"format": FORMAT, "sha256": digest(PATH)}
        write(REPORT, report)
    else:
        require(
            report["replay"] == {"format": FORMAT, "sha256": digest(PATH)}, "Unexpected timing archive"
        )
        replay(gzip.decompress(PATH.read_bytes()), report)


if __name__ == "__main__":
    main()
