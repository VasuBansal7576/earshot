"""Does a live trace download disturb audio? A balanced pilot on the development guest."""

import argparse
import csv
import gzip
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from acceptance import ROOT, SSH
from deferred_trace import MIB, NAMES, ROTATION, Deferred, unpack
from delivery import host_delivery
from hearing_trial import guest, ready, trace
from low_delay import audio_network

ORDER = ("ABC", "CBA", "BCA", "ACB", "CAB", "BAC")
N = 16000
DURATION = N * 96 // 16000
WINDOW = 5_000_000_000
PUBLIC = ROOT / "docs/evidence/field/transfers"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def stats(values):
    return {
        "intervals": len(values),
        "over_12ms": int(np.sum(values > 12000000)),
        "p99_ms": float(np.percentile(values, 99) / 1e6),
        "worst_ms": int(max(values)) / 1e6,
    }


def choose():
    # Only use a stable, closed fragment. Need headroom to cover the new
    # audio without the logger rotating over it during this comparison.
    for name in NAMES:
        closed = name + ".previous"
        sizes = guest(f"cd /data/earshot && stat -c %s {closed} {name}").splitlines()
        length, current = map(int, sizes)
        if ROTATION <= length <= ROTATION + MIB and current + N * 512 < ROTATION:
            return closed, length
    raise RuntimeError("No closed rotation with room to record without replacement.")


def remote(script):
    return guest("cd /data/earshot && { " + script + "; }")


def measure(data):
    # All time differences are within the corresponding clock. The same
    # sequence assigns one release to each return, including any prior holds.
    t = np.asarray(data["receive_ns"], dtype=np.int64)
    dt = np.asarray(data["guest_delta_ns"], dtype=np.int64)
    held = np.asarray(data["held"], dtype=np.int64)
    assert len(t) == N and not t[0] and np.all(np.diff(t) >= 0)
    assert len(held) == len(dt) and np.isin(held, [0, 1]).all() and not held[0]
    assert dt[0] == 0 and min(dt[1:]) > 0 and held.sum() == len(dt) - N
    seq = np.cumsum(1 - held) - 1
    dest = {code: {"host": [], "guest": []} for code in "ABC"}
    rows = []
    names = "".join(ORDER)
    start = data["starts_ns"]
    assert data["order"] == list(ORDER) and len(start) == len(names) == len(data["elapsed_ns"])
    assert 0 < start[0] < WINDOW and start[-1] + WINDOW < t[-1]
    for i, (begin, code) in enumerate(zip(start, names, strict=True)):
        assert 0 < data["elapsed_ns"][i] < WINDOW and abs(begin - start[0] - i * WINDOW) < 100000000
        end = start[i + 1] if i + 1 < len(start) else begin + WINDOW
        mask = (t >= begin) & (t < end)
        host = np.diff(t)[mask[1:]]
        guest_values = dt[mask[seq]]
        assert not mask[0] and len(host) > 600
        rows.append(
            {
                "code": code,
                "round": i // 3 + 1,
                "duration_ms": data["elapsed_ns"][i] / 1e6,
                "host": stats(host),
                "guest": stats(guest_values),
            }
        )
        dest[code]["host"].append(host)
        dest[code]["guest"].append(guest_values)
    summary = {
        code: {clock: stats(np.concatenate(rows)) for clock, rows in clocks.items()}
        for code, clocks in dest.items()
    }
    b, c = summary["B"], summary["C"]
    adopt = (
        c["host"]["over_12ms"] <= b["host"]["over_12ms"]
        and c["guest"]["over_12ms"] <= b["guest"]["over_12ms"]
        and (
            c["host"]["over_12ms"] < b["host"]["over_12ms"]
            or c["guest"]["over_12ms"] < b["guest"]["over_12ms"]
        )
    )
    return {
        "conditions": {"A": "Stat only", "B": "Immediate download", "C": "Defer download"},
        "blocks": N,
        "guest_all": stats(dt[1:]),
        "host_all": stats(np.diff(t)),
        "held_ticks": int(held.sum()),
        "windows": rows,
        "summary": summary,
        "defer_for_next_test": adopt,
    }


def check(folder):
    r = json.loads((folder / "results.json").read_text())
    payload = (folder / "times.json.gz").read_bytes()
    assert sha(payload) == r["sha256"]
    raw = json.loads(gzip.decompress(payload))
    report = measure(raw)
    assert r["timing"] == report
    assert r["confirmed"] == {"direct": 6, "deferred": 6, "same_payload": True}
    assert ROTATION <= r["size"] <= ROTATION + MIB
    assert r["peak"] <= 10 ** (-6 / 20) and r["peak"] > 0
    assert not r["zero"] and r["guest_late"] == report["guest_all"]["over_12ms"]
    assert r["host"]["over_12ms"] == report["host_all"]["over_12ms"] and r["host"]["blocks"] == N
    assert r["host"]["return_interval_p50_p99_max_ms"][2] == report["host_all"]["worst_ms"]
    print(json.dumps(report["summary"], indent=1))
    print("Use deferred transfer next:", report["defer_for_next_test"])


def pilot(d, smoke):
    assert SSH[2] == "2222"
    ready()
    source, length = choose()
    reference = unpack(remote("on -p 5 gzip -1c " + source), length)
    digest = sha(reference)
    spool = Deferred(remote, d)
    assert spool.stage(source, length)
    spool.flush()
    assert (d / (source.removesuffix(".previous") + "-" + digest[:12])).read_bytes() == reference
    assert not spool.items
    print("Verified direct and staged transfers of", length, "bytes.", flush=True)
    if smoke:
        return
    before = ready()
    # Keep only compressed bytes in host memory during the test. Verify all
    # digests after playback to avoid a host-decompression cost in one arm.
    direct = []
    starts, elapsed = [], []
    with (d / "bridge.log").open("w") as log:
        proc = subprocess.Popen(
            [
                sys.executable,
                ROOT / "bridge/earshot_world.py",
                "--scene",
                "talk_with_friend",
                "--seconds",
                str(DURATION),
                "--no-play",
                "--capture",
                d,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            base = time.monotonic_ns() + 3_000_000_000
            for i, code in enumerate("".join(ORDER)):
                due = base + i * WINDOW
                time.sleep(max(0, (due - time.monotonic_ns()) / 1e9))
                assert proc.poll() is None
                begin = time.monotonic_ns()
                starts.append(begin)
                if code == "A":
                    assert int(remote("stat -c %s " + source)) == length
                elif code == "B":
                    direct.append(remote("on -p 5 gzip -1c " + source))
                else:
                    assert spool.stage(source, length)
                elapsed.append(time.monotonic_ns() - begin)
                print(i + 1, code, round(elapsed[-1] / 1e6, 1), "ms", flush=True)
            assert proc.wait(timeout=30) == 0
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=10)
            spool.flush()
    after = ready()
    assert before["ai_pid"] == after["ai_pid"] and before["small_pid"] == after["small_pid"]
    assert all(before[k] == after[k] for k in ("tx_drops", "trace_lost"))
    assert len(direct) == 6 and all(sha(unpack(x, length)) == digest for x in direct)
    records = [json.loads(line) for line in spool.log.read_text().splitlines()]
    saved = [a for a in records if a["action"] == "saved"]
    assert len(saved) == 7 and all(item["sha256"] == digest for item in saved)
    ticks, unique = trace(before, after, N)
    assert len(unique) == N
    result = json.loads((d / "summary.json").read_text())
    assert result["sent"] == result["received"] == N
    assert not any(
        result[k] for k in ("error", "seq_errors", "playback_enabled", "mic", "silent_blocks")
    )
    pcm, sr = sf.read(d / "out.wav", dtype="float32")
    assert sr == 16000 and pcm.shape == (96 * N, 2) and np.isfinite(pcm).all()
    peaks = np.max(abs(pcm.reshape(-1, 192)), axis=1)
    assert np.allclose(peaks, [r["peak"] for r in unique], rtol=1e-5, atol=1e-8)
    with (d / "timing.csv").open() as f:
        received = [int(row["host_receive_ns"]) for row in csv.DictReader(f)]
    data = {
        "order": list(ORDER),
        "starts_ns": [s - received[0] for s in starts],
        "elapsed_ns": elapsed,
        "receive_ns": [s - received[0] for s in received],
        "guest_delta_ns": [0, *np.diff([r["finish_ns"] for r in ticks]).tolist()],
        "held": [int(r["host_repeat"]) for r in ticks],
    }
    output = d / "public"
    output.mkdir()
    raw = gzip.compress(json.dumps(data, separators=(",", ":")).encode(), mtime=0)
    (output / "times.json.gz").write_bytes(raw)
    report = {
        "host": host_delivery(d / "timing.csv", N),
        "rotation": source,
        "size": length,
        "payload_sha256": digest,
        "confirmed": {"direct": 6, "deferred": 6, "same_payload": True},
        "sha256": sha(raw),
        "peak": float(max(peaks)),
        "zero": int((peaks == 0).sum()),
        "guest_late": after["intervals_over_12ms"] - before["intervals_over_12ms"],
        "timing": measure(data),
    }
    (output / "results.json").write_text(json.dumps(report, allow_nan=False, indent=2) + "\n")
    check(output)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--smoke", action="store_true")
    g.add_argument("--run", action="store_true")
    a = p.parse_args()
    if not __debug__:
        p.error("Run with assertions enabled")
    if a.check:
        check(PUBLIC)
    else:
        folder = Path(tempfile.mkdtemp(prefix="log-transfer-", dir=ROOT / "bridge/out"))
        print(folder, flush=True)
        with audio_network():
            pilot(folder, a.smoke)
