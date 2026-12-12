"""Recompute the effect of the twenty individual controls from paired QNX measurements."""

import argparse
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FIELD = ROOT / "docs/evidence/field"
RUN = ROOT / "bridge/out/faders"
TRACES = FIELD / "faders.jsonl"
SUMMARY = FIELD / "faders.json"
BASE = 610420
from fader_math import BLOCKS, ORDERS, RATE, N, fit, summary


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(p):
    return json.loads(p.read_text())


def expected_draw():
    # One first-position appearance per foreground size. Retain the source
    # order so reassigning the measurement to a different label is detectable.
    rng = np.random.RandomState(BASE)
    rows = []
    for size in range(1, 6):
        ids = rng.permutation(20)
        for start in range(20):
            rows.append([int(ids[(start + i) % 20]) for i in range(size)])
    rng.shuffle(rows)
    return rows


def identity(capture):
    record = FIELD / "build.json"
    assert capture["app"] == sha(record)
    saved = load(record)
    assert capture["guest"] == saved["verified_guests"]["development"]
    assert capture["count"] == len(saved["deployed"])
    assert re.fullmatch("[a-f0-9]{64}", capture["controller"])


def is_time(value):
    return type(value) is int and value > 0


def check_capture(run, blocks):
    assert run["source_blocks"] == blocks
    assert is_time(run["session"]) and is_time(run["first_tick"])
    assert is_time(run["start_ns"]) and is_time(run["finish_ns"])
    assert set(run["ladder"]) <= {"big", "small", "raw"}
    assert all(type(count) is int and count > 0 for count in run["ladder"].values())
    assert sum(run["ladder"].values()) == blocks
    assert 0 < run["peak"] <= 10 ** (-6 / 20)
    for name in ("late", "held", "zero", "override", "unstamped"):
        assert type(run[name]) is int and 0 <= run[name] <= blocks
    assert run.get("failed", 0) in (0, 1)
    for key in ("input_sha256", "output_sha256", "trace_sha256"):
        assert re.fullmatch("[a-f0-9]{64}", run[key])
    assert run["settings"]["profile"] == "normal" and run["settings"]["horn"] == 0
    elapsed = (run["finish_ns"] - run["start_ns"]) * 1e-9
    assert abs(elapsed - (blocks + run["held"]) * 96 / RATE) < 0.3


def measure(records, labels):
    assert len(labels) == len(set(labels)) == 20
    assert len(records) == 100
    draws = expected_draw()
    results = [[] for _ in labels]
    inputs, traces = set(), set()
    last_tick, last_finish = 0, 0
    totals = Counter()
    for i, record in enumerate(records):
        x = record["input"]
        assert x["seed"] == BASE + i and x["samples"] == N and x["split"] == "faders"
        target = x["target"]
        assert x["draw"] == draws[i] and target == x["draw"][0]
        assert x["classes"] == sorted(x["draw"]) and len(x["classes"]) == len(set(x["draw"]))
        assert len(x["reference_rms_dbfs"]) == len(x["classes"])
        assert all(math.isfinite(v) and v < 0 for v in x["reference_rms_dbfs"])
        assert x["paths"][0].startswith("scaper_fmt/test/" + labels[target] + "/")
        assert re.fullmatch("[a-f0-9]{64}", x["reference_sha256"])
        assert x["sha256"] not in inputs
        inputs.add(x["sha256"])
        assert tuple(record["order"]) == ORDERS[i % len(ORDERS)]
        assert set(record["runs"]) == {"-6", "0", "6"}
        for setting in record["order"]:
            run = record["runs"][str(setting)]
            check_capture(run, BLOCKS)
            assert run["first_tick"] > last_tick and run["start_ns"] > last_finish
            last_tick = run["first_tick"] + BLOCKS + run["held"] - 1
            last_finish = run["finish_ns"]
            assert run["input_sha256"] == x["sha256"] and run["trace_sha256"] not in traces
            traces.add(run["trace_sha256"])
            s = run["settings"]
            assert s["preset"] == "custom" and s["tracks"] == 1 and s["g_rest_db"] == 0
            assert s["gains"] == [setting if k == target else 0 for k in range(20)]
            assert s["g_voice_db"] == s["gains"][17]
            totals.update(
                {
                    k: run[k]
                    for k in (
                        "failed",
                        "late",
                        "held",
                        "zero",
                        "override",
                        "unstamped",
                        "source_blocks",
                    )
                }
            )
            totals.update(run["ladder"])
        results[target].append(fit(record["moments"]))
    assert all(len(group) == 5 for group in results)
    n = len(traces)
    assert n == 300 and totals["source_blocks"] == BLOCKS * n
    return {
        "sessions": n,
        "totals": dict(totals),
        "all": summary([x for group in results for x in group]),
        "classes": [
            dict(label=label, **summary(group)) for label, group in zip(labels, results, strict=True)
        ],
    }


def checked_take(folder_base, blocks):
    from fader_trial import load as samples

    attempts = sorted(folder_base.glob("take-*"))
    assert len(attempts) in (1, 2)
    assert all(not (t / "result.json").exists() for t in attempts[:-1])
    folder = attempts[-1]
    run = {"failed": len(attempts) - 1, **load(folder / "result.json")}
    check_capture(run, blocks)
    assert sha(folder / "trace.json") == run["trace_sha256"]
    trace = load(folder / "trace.json")
    fresh = [r for r in trace if not r["host_repeat"]]
    assert len(trace) == blocks + run["held"]
    assert [r["seq"] for r in fresh] == list(range(blocks))
    assert [r["id"] for r in trace] == list(range(run["first_tick"], run["first_tick"] + len(trace)))
    assert {r["session"] for r in trace} == {run["session"]}
    assert run["ladder"] == Counter(("raw", "small", "big")[r["ladder"]] for r in fresh)
    assert run["override"] == sum(bool(r["safety"]) for r in fresh)
    assert run["unstamped"] == sum(not r["safety_ready_ns"] for r in fresh)
    assert run["late"] == int((np.diff([r["finish_ns"] for r in trace]) > 12_000_000).sum())
    y = samples(folder / "out.wav", (blocks * 96, 2), run["output_sha256"])
    peaks = np.abs(y.reshape(-1, 192)).max(axis=1)
    assert np.allclose(peaks, [r["peak"] for r in fresh], rtol=1e-5, atol=1e-8)
    assert float(peaks.max()) == run["peak"] and int((peaks == 0).sum()) == run["zero"]
    for filename in ("start.json", "end.json"):
        observed = load(folder / filename)
        assert run["settings"] == {k: observed[k] for k in run["settings"]}
    first, last = load(folder / "start.json"), load(folder / "end.json")
    assert first["blocks"] == run["first_tick"] - 1
    assert last["blocks"] - first["blocks"] == len(trace)
    assert last["source_blocks"] - first["source_blocks"] == blocks
    assert all(
        first[k] == last[k] for k in ("ai_pid", "small_pid", "trace_lost", "tx_drops", "action_serial")
    )
    assert trace[0]["arrival_ns"] == run["start_ns"] and trace[-1]["finish_ns"] == run["finish_ns"]
    return run, y


def from_audio():
    from fader_math import moments
    from fader_trial import SOURCES
    from fader_trial import load as samples

    source = load(SOURCES / "inputs.json")
    items = []
    for info in source["scenes"]:
        seed = info["seed"]
        p = RUN / str(seed)
        item = load(p / "record.json")
        assert item["input"] == info
        x = samples(SOURCES / f"{seed}.wav", (N, 2), info["sha256"])
        t = samples(SOURCES / f"{seed}-stem.wav", (N,), info["reference_sha256"])
        index = info["classes"].index(info["target"])
        assert (
            abs(20 * np.log10(np.mean(t.astype(float) ** 2) ** 0.5) - info["reference_rms_dbfs"][index])
            <= 0.001
        )
        outputs = {}
        for setting in item["order"]:
            run = item["runs"][str(setting)]
            checks, y = checked_take(p / str(setting), BLOCKS)
            assert checks == run
            outputs[setting] = y
        # BLAS reductions can differ in the last bits across thread counts.
        replay = moments(x, t, outputs)

        def compare(a, b):
            if isinstance(a, dict):
                assert set(a) == set(b)
                for k in a:
                    compare(a[k], b[k])
            else:
                assert math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)

        compare(replay, item["moments"])
        items.append(item)
    return items, source["labels"]


def publish():
    if TRACES.exists() or SUMMARY.exists():
        raise SystemExit("Previous capture retained. Use a clean measurement checkout.")
    items, labels = from_audio()
    assert labels == load(FIELD / "meter_inputs.json")["labels"]
    capture = load(RUN / "identity.json")
    identity(capture)
    result = measure(items, labels)
    lines = "".join(json.dumps(r, allow_nan=False, separators=(",", ":")) + "\n" for r in items)
    TRACES.write_text(lines)
    SUMMARY.write_text(
        json.dumps(
            {
                "trial": capture,
                "protocol": sha(ROOT / "docs/FADERS.md"),
                "records": sha(TRACES),
                "observed": result,
            },
            allow_nan=False,
            indent=2,
        )
        + "\n"
    )


def check():
    r = load(SUMMARY)
    assert r["protocol"] == sha(ROOT / "docs/FADERS.md") and r["records"] == sha(TRACES)
    identity(r["trial"])
    rows = [json.loads(line) for line in TRACES.read_text().splitlines()]
    outcome = measure(rows, load(FIELD / "meter_inputs.json")["labels"])
    assert outcome == r["observed"]
    print("Verified twenty controls, five foreground counts and 300 QNX returns.", outcome["all"])
    return outcome


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", action="store_true")
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable assertions")
    if args.publish:
        publish()
    check()
