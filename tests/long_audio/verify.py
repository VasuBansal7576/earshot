"""Reconstruct the live processor and confirmed-fault outcomes from a saved trial."""

import argparse
import csv
import gzip
import json
import re
import sys
from collections import Counter

import numpy as np
import plan as p

sys.path.insert(0, str(p.ROOT / "qnx"))
from verify_endurance import verified_trials

SUMMARY = p.OUTPUT / "summary.json"
ARCHIVE = p.OUTPUT / "stream.json.gz"
REQUIRED = {
    "source_sessions",
    "source_blocks",
    "silent_blocks",
    "tx_drops",
    "trace_lost",
    "safety_missing",
    "invalid_input",
    "intervals_over_12ms",
    "host_repeats",
    "blocks",
    "restarts",
    "small_restarts",
    "alarms",
}


def counters(rows, n, capacity):
    fields = {"under", "over", "discarded", "gapFrames", "accepted", "clock"}
    last = dict.fromkeys(fields, 0)
    samples = 0
    startup = None
    speeds = []
    for index, row in enumerate(rows):
        assert row["snapshot"] == (index == len(rows) - 1)
        assert set(row) == fields | {"startup", "speed", "queued", "snapshot"}
        for key in fields:
            assert type(row[key]) == int and row[key] >= last[key]
        if index and not row["snapshot"]:
            assert row["clock"] - last["clock"] == 4096
        assert row["clock"] % 128 == row["accepted"] % 96 == 0
        assert 0 <= row["queued"] <= capacity * 2 and row["queued"] % 2 == 0
        assert 0.9974999 <= row["speed"] <= 1.0025001
        assert row["gapFrames"] <= row["clock"] + 128
        assert (row["over"] > 0) == (row["discarded"] > 0)
        if startup is not None:
            assert row["startup"] == startup
        if row["startup"] is not None:
            startup = row["startup"]
            assert type(startup) == int and startup >= 0 and startup % 128 == 0
        used = row["accepted"] - row["queued"] // 2 - row["discarded"]
        assert used >= samples
        speeds.append(row["speed"])
        last = row
        samples = used
    assert startup is not None and last["accepted"] == (n + p.TAIL) * 96
    assert abs(last["clock"] - rows[0]["clock"] - 4096 * (len(rows) - 2)) <= 4096
    assert last["clock"] > 0.85 * n * 96
    return {
        "startup_ms": startup / 16,
        "stops": last["under"],
        "waiting_ms": last["gapFrames"] / 16,
        "overflow": last["over"],
        "discarded": last["discarded"],
        "residual_frames": last["queued"] // 2,
        "consumed": samples,
        "covered": samples >= n * 96,
        "speed_range": [min(speeds), max(speeds)],
    }


def monitor(tape, name, n):
    item = tape["browser"]["monitors"][name]
    reports = [v for batch in tape["batches"] for v in batch["history"][name]] + [item["end"]]
    result = counters(reports, n, 4096 if name == "default" else 16384)
    observed = item["output"]
    assert item["errors"] == 0
    assert all(type(v) == int and v >= 0 for key, v in observed.items() if key != "peak")
    assert observed["seen"] > 0 and observed["first"] >= observed["leading"]
    assert observed["longest"] <= observed["seen"] and observed["groups"] * 96 <= observed["seen"]
    assert observed["seen"] + observed["leading"] + observed["invalid"] == observed["callbacks"] * 128
    assert abs(observed["clock"] - item["end"]["clock"]) <= 4096
    assert observed["peak"] > 0
    if not observed["skipped"]:
        assert observed["next"] == observed["first"] - observed["leading"] + observed["callbacks"] * 128
    result.update(
        output_frames=observed["seen"],
        longest_zero=observed["longest"],
        empty_groups=observed["groups"],
        invalid=observed["invalid"],
        peak=observed["peak"],
        callback_breaks=observed["skipped"],
        clock_delta=observed["clock"] - item["end"]["clock"],
    )
    result["continuous"] = (
        result["covered"]
        and not any(
            result[k]
            for k in ["stops", "waiting_ms", "overflow", "discarded", "callback_breaks", "invalid"]
        )
        and result["longest_zero"] < 96
        and result["peak"] <= 0.501188
    )
    return result


def digest(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)


def stream(tape, n):
    with (p.FIELD / "scenes.csv").open() as f:
        source = next(
            r["input_pcm_sha256"] for r in csv.DictReader(f) if r["scene"] == "talk_with_friend"
        )
    recording = tape["browser"]
    assert recording["sink"] == "none" and recording["gain"] == 0 and recording["rate"] == 16000
    assert recording["source"] == "talk_with_friend" and recording["tail"] == p.TAIL
    assert (
        recording["count"] == n
        and recording["seen"] == n + p.TAIL
        and set(recording["monitors"]) == set(p.TYPES)
    )
    batches = tape["batches"]
    assert len(batches) == n // 5000 + 1
    deltas = []
    for i, r in enumerate(batches):
        assert r["start"] == i * 5000 and r["size"] == (5000 if i < n // 5000 else p.TAIL)
        assert digest(r["input"]) and digest(r["output"])
        assert r["input"] == source or i == n // 5000
        assert set(r["history"]) == set(p.TYPES)
        assert 0 < r["peak"] <= 0.501188 and 0 <= r["zeros"] <= r["near"] <= r["size"]
        assert 0 <= r["lost"] <= r["near"]
        assert len(r["deltas"]) == r["size"] and all(type(v) == int and v >= 0 for v in r["deltas"])
        deltas.extend(r["deltas"])
    assert deltas[0] == 0 and sum(deltas) == recording["elapsed_us"]
    assert n * 5000 < sum(deltas) < n * 9000
    times = np.array(deltas[1:n])
    return {
        "verified_input_groups": n // 5000,
        "after_guard_blocks": p.TAIL,
        "source_sha256": source,
        "wall_s": recording["elapsed_us"] / 1e6,
        "browser_long_intervals": int((times > 12000).sum()),
        "browser_interval_ms_p50_p99_max": (np.percentile(times, [50, 99, 100]) / 1000).tolist(),
        "zero_returned": sum(x["zeros"] for x in batches),
        "near_silence": sum(x["near"] for x in batches),
        "quiet_from_active": sum(x["lost"] for x in batches),
        "peak": max(x["peak"] for x in batches),
    }


def account(tape, n):
    start = tape["start"]
    assert start["count"] == n
    verified = start["identity"]
    stamp = dict(verified["boot"])
    assert stamp.pop("pid") > 1
    for key in ("2-neon", "3-neon"):
        previous = p.read(p.FIELD / "native" / (key + ".json"))["run"]
        assert verified["files"] == previous["files"] and stamp == previous["identity"]
    before = start["stats"]
    after = tape["finish"]
    for item in (before, after):
        assert (
            item["engine"] == "neon-speech" and item["safety_engine"] == item["pipeline"] == "core_real"
        )
        assert item["preset"] == "cafe" and item["profile"] == "normal"
        assert item["high_res_timer"] and not any(item[k] for k in ("tracks", "horn", "streaming"))
        assert (
            item["small_ready_pid"] == item["small_pid"] > 1
            and item["ai_ready_pid"] == item["ai_pid"] > 1
        )
    for role, key in (("big", "ai_pid"), ("small", "small_pid")):
        check = verified["probes"][role]
        assert (
            check["role"] == role
            and check["uid"] == check["gid"] == "65534"
            and check["secured"] == "1"
        )
        assert int(check["pid"]) == before[key]
    counters = {k: after[k] - before[k] for k in sorted(REQUIRED)}
    assert counters["source_sessions"] == 1 and counters["source_blocks"] >= n + p.TAIL
    assert all(type(v) == int and v >= 0 for v in counters.values())
    extra = counters["source_blocks"] - n - p.TAIL
    assert extra <= 300
    expected = p.schedule(n)
    requests = tape["attempts"]
    assert len(requests) == len(expected)
    for i, (row, (name, seconds, _)) in enumerate(zip(requests, expected, strict=True)):
        assert row["i"] == i and row["action"] == name and row["requested_s"] == seconds
        assert "retry_of" not in row
        assert 0 <= row["host_s"] < tape["browser"]["elapsed_us"] / 1e6
    retries = tape["retries"]
    for row in retries:
        assert 0 <= row["retry_of"] < len(requests)
        assert all(row[k] == requests[row["retry_of"]][k] for k in ("action", "requested_s"))
    confirmed = list(verified_trials(requests + retries, tape["signals"]))
    ids = [r.get("retry_of", r["i"]) for r in confirmed]
    assert len(ids) == len(set(ids))
    actions = Counter(r["action"] for r in confirmed)
    complete = actions == Counter(x[0] for x in expected)
    for r in confirmed:
        assert r["blocks"] < n + p.TAIL and r["guest_ns"] > 0
    return {
        "guest": counters,
        "guest_extra": extra,
        "worst_ms": after["worst_interval_ms"],
        "faults": dict(actions),
        "signals": len(tape["signals"]),
        "retries": len(retries),
        "rejected": len(requests) + len(retries) - len(confirmed),
        "all_confirmed": complete,
    }


def summary(tape):
    assert tape["closed"]["verified"] and tape["inputs"] == p.identity()
    n = tape["closed"]["size"]
    assert n in (p.FULL, p.SAMPLE)
    result = dict(blocks=n, chrome=tape["browser"]["browser"], **account(tape, n), **stream(tape, n))
    results = {key: monitor(tape, key, n) for key in p.TYPES}
    guest = result["guest"]
    complete = (
        result["all_confirmed"]
        and result["zero_returned"] == 0
        and not any(
            guest[k]
            for k in ("silent_blocks", "tx_drops", "trace_lost", "safety_missing", "invalid_input")
        )
    )
    result["monitors"] = results
    result["passed"] = {key: bool(complete and row["continuous"]) for key, row in results.items()}
    return result


def data(name):
    if not re.fullmatch(r"[0-9]{8}T[0-9]{6}\.[0-9]{6}Z-(smoke|full)", name):
        raise ValueError("Expected a run ID")
    base = p.BASE / name
    assert not (base / "interrupted.json").exists()

    def rows(file):
        return [json.loads(x) for x in (base / file).read_text().splitlines() if x]

    result = {
        name: p.read(base / (name + ".json"))
        for name in ("closed", "inputs", "browser", "start", "finish")
    }
    return dict(
        **result,
        batches=rows("batches.jsonl"),
        attempts=rows("requests.jsonl"),
        retries=rows("retries.jsonl"),
        signals=[
            json.loads(x) for x in (base / "signals.log").read_text().splitlines() if x.startswith("{")
        ],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--publish")
    mode.add_argument("--trial")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions.")
    if args.check:
        raw = ARCHIVE.read_bytes()
        result = summary(json.loads(gzip.decompress(raw)))
        assert result["blocks"] == p.FULL
        assert p.read(SUMMARY) == dict(**result, archive_sha256=p.digest(raw))
    else:
        tape = data(args.publish or args.trial)
        result = summary(tape)
        if args.publish:
            assert result["blocks"] == p.FULL
            all_attempts = sorted(p.BASE.glob("*-full"))
            assert next(x.name for x in all_attempts if (x / "closed.json").is_file()) == args.publish
            raw = gzip.compress(
                json.dumps(tape, allow_nan=False, separators=(",", ":")).encode(),
                compresslevel=6,
                mtime=0,
            )
            p.OUTPUT.mkdir(exist_ok=True)
            with ARCHIVE.open("xb") as f:
                f.write(raw)
            p.put(SUMMARY, dict(**result, archive_sha256=p.digest(raw)))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
