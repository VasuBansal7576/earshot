"""Reconcile a QNX thread death, mixer decisions and stereo output. Python stdlib only."""

import argparse
import csv
import hashlib
import json
import math
import struct
from collections import Counter
from pathlib import Path

from source_trace import last_session

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "docs/evidence/field"
PLAYER = ROOT / "site/listen"
N = 1400
LANES = ("RAW", "SMALL", "BIG")


def read(path):
    return json.loads(path.read_text())


def peaks(wav):
    """One absolute sample peak per 6 ms of 16 kHz stereo float WAV."""
    assert wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    assert len(wav) == struct.unpack_from("<I", wav, 4)[0] + 8
    position, chunks = 12, {}
    while position < len(wav):
        kind, size = struct.unpack_from("<4sI", wav, position)
        position += 8
        assert position + size <= len(wav) and kind not in chunks
        chunks[kind] = wav[position : position + size]
        position += size + size % 2
    assert struct.unpack_from("<HHIIHH", chunks[b"fmt "]) == (3, 2, 16000, 128000, 8, 32)
    assert len(chunks[b"data"]) == N * 96 * 8
    levels = []
    for block in struct.iter_unpack("<192f", chunks[b"data"]):
        assert all(map(math.isfinite, block))
        levels.append(max(map(abs, block)))
    return levels


def published(take):
    demo = next(item for item in read(PLAYER / "crash/index.json")["takes"] if item["id"] == take)
    trace = read(PLAYER / demo["dispatch"])
    kernel = read(FIELD / demo["kernel"])
    for name in ("in", "out"):
        file = demo["files"][name]
        audio = (ROOT / "site" / file["path"]).read_bytes()
        assert hashlib.sha256(audio).hexdigest() == file["sha256"]
    with (FIELD / demo["records"]).open() as source:
        entries = list(csv.DictReader(source))
    assert demo["pids"] == trace["pids"] and demo["death_us"] == trace["death_us"]
    return entries, audio, trace, kernel, demo


def local(folder):
    sync, trace = read(folder / "sync.json"), read(folder / "dispatch.json")
    summary = read(folder / "summary.json")
    assert summary["received"] == N and not summary["seq_errors"] and not summary["playback_enabled"]
    action = sync["action"]
    assert action["action"] == 1 and action["rc"] == 0
    assert trace["pids"] == [action["pid"], sync["new_pid"]]
    logs = last_session(
        [json.loads(line) for line in (folder / "output.jsonl").read_text().splitlines()], N
    )
    rows = []
    for x in logs:
        if x["host_repeat"]:
            continue
        rows.append(
            {
                "sequence": x["seq"],
                "sample_offset": x["seq"] * 96,
                "arrival_ns": x["arrival_ns"],
                "finish_ns": x["finish_ns"],
                "finish_vs_request_ms": (x["finish_ns"] - action["requested_ns"]) / 1e6,
                "lane": LANES[x["ladder"]],
                "abs_peak": x["peak"],
            }
        )
    return rows, (folder / "out.wav").read_bytes(), trace, read(folder / "kernel.json"), None


def reconcile(rows, wav, trace, kernel, demo=None):
    assert len(rows) == trace["received"] == N
    assert len(set(trace["pids"])) == 2 and min(trace["pids"]) > 1
    assert abs(trace["drift_ns"]) < 50_000
    values = peaks(wav)
    request = set()
    positions = []
    times = []
    for i, (r, level) in enumerate(zip(rows, values)):
        assert int(r["sequence"]) == i and int(r["sample_offset"]) == i * 96
        finish = int(r["finish_ns"])
        assert finish >= int(r["arrival_ns"]) and r["lane"] in LANES
        assert abs(level - float(r["abs_peak"])) < 1e-6
        delta = float(r["finish_vs_request_ms"])
        request.add(finish - round(delta * 1e6))
        times.append(finish)
        positions.append(delta)
    assert len(request) == 1 and times[0] < next(iter(request)) < times[-1]
    intervals = [(times[i] - times[i - 1]) / 1e6 for i in range(1, N)]
    assert min(intervals) > 0
    assert max(values) <= 10 ** (-6 / 20) + 1e-7
    assert values.count(0) == trace["silent_blocks"] == 0
    events = kernel["traceEvents"]
    (call,) = [e["ts"] for e in events if e["name"] == "SIGKILL requested"]
    (death,) = [e["ts"] for e in events if e["name"] == "BIG thread died"]
    assert round(death - call, 2) == trace["death_us"]
    data = [e for e in events if e["pid"] == 2 and e["ph"] == "i"]
    assert len(data) == len(trace["blocks"])
    for event, (when, seq, lane, peak, held) in zip(data, trace["blocks"]):
        assert abs((event["ts"] - call) - when) < 0.006
        assert (event["name"], event["args"]["seq"], event["args"]["peak"]) == (lane, seq, peak)
        if not held:
            assert rows[seq]["lane"] == lane and abs(positions[seq] * 1e3 - when) < 0.006
            assert abs(values[seq] - peak) < 1e-6
    assert sum(1 for e in events if e["ph"] == "X" and e["name"] == "earshot-out") > 0
    lanes = [r["lane"] for r in rows]
    first = next(i for i, t in enumerate(positions) if t >= 0 and lanes[i] != "BIG")
    end = lanes.index("BIG", first)
    assert positions[first] < 120 and len(data) and 0 < first < end < N
    ladder = Counter(lanes[first:end])
    if demo is not None:
        assert demo["sequence"] == "".join(str(LANES.index(v)) for v in lanes)
        assert (first, end, ladder["SMALL"], ladder["RAW"]) == (
            demo["first"],
            demo["last"],
            demo["small"],
            demo["raw"],
        )
    return {
        "first": first,
        "back": end,
        "lanes": dict(ladder),
        "zero": values.count(0),
        "peak": max(values),
        "longest_ms": max(intervals),
        "late": sum(t > 12 for t in intervals),
        "death_us": trace["death_us"],
        "pids": trace["pids"],
        "sample": 96 * first,
    }


def main():
    if not __debug__:
        raise SystemExit("Run Python with assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    case = p.add_mutually_exclusive_group()
    case.add_argument("--take", choices=("word", "pause"), default="word")
    case.add_argument("--capture", type=Path, help="Folder printed by make trace")
    a = p.parse_args()
    raw = local(a.capture) if a.capture else published(a.take)
    r = reconcile(*raw)
    print(f"Worker {r['pids'][0]} → {r['pids'][1]}. Kernel thread death after {r['death_us']} µs.")
    print(
        f"First fallback at source block {r['first']} (frame {r['sample']}). BIG returned at {r['back']}."
    )
    print(f"{r['lanes']}, {(r['back'] - r['first']) * 6} ms of source audio.")
    print(f"{N} returns, {r['zero']} all-zero blocks, peak {r['peak']:.6f}.")
    print(f"Longest gap between source finishes {r['longest_ms']:.3f} ms. {r['late']} above 12 ms.")
    for i in (r["first"] - 1, r["first"], r["back"] - 1, r["back"]):
        entry = raw[0][i]
        print(
            f"{i:4}  {float(entry['finish_vs_request_ms']):+9.3f} ms  {entry['lane']:5}  peak {float(entry['abs_peak']):.6f}"
        )


if __name__ == "__main__":
    main()
