"""Derive the clock study from exact finish intervals and guest signal timestamps."""

import argparse
import csv
import gzip
import hashlib
import io
import json
import random
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/evidence/field/clocks"
ORDER = ("ABDC", "BCAD", "CDBA", "DACB")
PROFILES = {
    "A": (True, 250, False),
    "B": (True, 1000, False),
    "C": (False, 160, False),
    "D": (False, 160, True),
}
RECORD = "docs/evidence/field/build.json"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def rounded(ns):
    return (np.percentile(ns, [50, 99, 100]) / 1e6).tolist()


def packet(folder, row):
    # One compact, exact row per output tick, including holds. The host
    # receive clock supplies one return per source block and none for holds.
    def lines(name):
        data = (folder / name).read_bytes()
        assert digest(data) == row["files"][name]
        return [json.loads(line) for line in data.splitlines() if line.startswith(b"{")]

    ticks = lines("trace.jsonl")
    events = lines("events.jsonl")
    signals = lines("actions.log")
    timing = (folder / "timing.csv").read_bytes()
    assert digest(timing) == row["host"]["timing_sha256"]
    rows = list(csv.DictReader(io.StringIO(timing.decode())))
    assert len(rows) == row["blocks"] and len(ticks) == row["ticks"]
    assert all(int(item["seq"]) == i for i, item in enumerate(rows))
    fields = ("finish_ns", "seq", "ladder", "host_repeat")
    g = np.array([[t[k] for k in fields] for t in ticks], dtype=np.int64)
    h = np.array(
        [[item[k] for k in ("host_send_ns", "host_receive_ns")] for item in rows], dtype=np.int64
    )
    # Store first absolute value in each clock and signed differences thereafter.
    g[1:, 0] = np.diff(g[:, 0])
    h[1:] = np.diff(h, axis=0)
    return {"guest": g.tolist(), "host": h.tolist(), "events": events, "signals": signals}


def verify(row, p):
    n = row["blocks"]
    ticks = np.asarray(p["guest"], dtype=np.int64)
    host = np.cumsum(np.asarray(p["host"], dtype=np.int64), axis=0)
    assert ticks.shape == (row["ticks"], 4) and host.shape == (n, 2)
    d, seq, step, held = ticks.T
    finish = np.cumsum(d)
    late = np.flatnonzero(d[1:] > 12000000) + 1
    assert finish[0] == row["first_ns"] and np.all(d[1:] > 0)
    assert np.all((held == 0) | (held == 1)) and held.sum() == row["held_ticks"]
    assert np.array_equal(seq[held == 0], np.arange(n))
    assert row["ticks"] == row["held_ticks"] + n
    assert rounded(d[1:]) == row["interval_ms"]
    assert rounded(abs(d[1:] - 6000000)) == row["abs_jitter_ms"]
    assert row["over_12ms"] == len(late) == row["counters"]["intervals_over_12ms"]
    assert row["counters"]["trace_lost"] == 0 and row["counters"]["source_blocks"] == n
    assert np.all((step >= 0) & (step <= 2))
    lanes = ("RAW", "SMALL", "BIG")
    assert [row["ladders"][k] for k in lanes] == np.bincount(step[held == 0], minlength=3).tolist()
    assert len(row["late"]) == len(late)
    for i, detail in zip(late, row["late"], strict=True):
        assert (i, seq[i], bool(held[i]), lanes[step[i]], d[i] / 1e6) == tuple(
            detail[k] for k in ("tick", "seq", "held", "lane", "interval_ms")
        )
    sent, received = host.T
    gaps = np.diff(received)
    h = row["host"]
    assert np.all(received >= sent) and np.all(gaps >= 0) and h["blocks"] == n
    assert h["return_interval_p50_p99_max_ms"] == rounded(gaps)
    assert h["round_trip_p50_p99_max_ms"] == rounded(received - sent)
    assert h["sent_first_to_last_return_s"] == (received[-1] - sent[0]) / 1e9
    assert row["cpu_cores"] == row["cpu_seconds"] / h["sent_first_to_last_return_s"] > 0
    for ms in (12, 24, 48):
        assert (gaps > ms * 1_000_000).sum() == h[f"over_{ms}ms"]
    pcm = row["pcm"]
    assert pcm["frames"] == n * 96 and pcm["identical_input"] and pcm["source_loops"] == n // 5000
    rng = random.Random(row["seed"])
    assert len(p["events"]) == len(p["signals"]) == len(row["kills"]) == n // 500
    previous = None
    seen = set()
    late_windows = 0
    for i, (ack, signal, k) in enumerate(zip(p["events"], p["signals"], row["kills"], strict=True)):
        assert ack["action"] == "kill" and signal["action"] == 1
        assert signal["serial"] == ack["serial"] == i + 1 and signal["rc"] == ack["rc"] == 0
        assert signal["pid"] == ack["pid"] == k["old"] > 1 and k["old"] not in seen
        assert ack["after"] == k["new"] > 1 and k["old"] != k["new"]
        assert previous is None or k["old"] == previous
        previous = k["new"]
        seen.add(k["old"])
        assert k["scheduled"] == ack["scheduled"] == 250 + 500 * i + rng.randrange(-100, 101)
        assert k["observed"] == ack["observed"] >= k["scheduled"]
        t = signal["at_ns"]
        assert t == ack["guest_ns"] == k["stamp_ns"] and finish[0] < t < finish[-1]
        # Independently select intervals with right edge at or after the signal
        # and left edge strictly before 500 ms after the signal.
        inside = np.flatnonzero((finish[1:] >= t) & (finish[:-1] < t + 500_000_000))
        assert inside.size and (inside[0], inside[-1] + 1) == (k["start"], k["end"])
        worst = d[inside + 1].max()
        assert k["max_ms"] == worst / 1e6
        late_windows += int(worst > 12_000_000)
    assert late_windows == row["kill_windows_over_12ms"]
    assert row["readbacks"] == [
        int(m) for m in re.findall(r"observed=(\d)", "\n".join(row["policy_log"]))
    ]
    if not row["requested"]:
        assert not row["policy_log"] and row["policy_rc"] is None
    return d[1:]


def aggregate(series, packets):
    expected = [(j + 1, i + 1, k) for j, line in enumerate(ORDER) for i, k in enumerate(line)]
    assert len(series) == len(packets) == len(expected)
    by_profile = {k: [] for k in PROFILES}
    intervals = {k: [] for k in PROFILES}
    refs = set()
    for (j, i, k), r, p in zip(expected, series, packets, strict=True):
        assert r["attempt"] in (f"{j}-{i}-{k}", f"{j}-{i}-{k}-second")
        assert r["seed"] == 77020 + j and r["profile"] == k and r["blocks"] == 20000
        assert (r["stock"], r["spin_us"], r["requested"]) == PROFILES[k]
        assert r["verified_files"] == 123 and r["guest"] == "QNX 8.0.0 QEMU_virt"
        assert r["build_sha256"] == digest((ROOT / RECORD).read_bytes())
        refs.add((r["pcm"]["reference_pcm_sha256"], r["pcm"]["sent_pcm_sha256"]))
        intervals[k].append(verify(r, p))
        by_profile[k].append(r)
    assert len(refs) == 1
    summary = {}
    for k, rows in by_profile.items():
        delta = np.concatenate(intervals[k])
        summary[k] = {
            "source_blocks": sum(r["blocks"] for r in rows),
            "intervals": len(delta),
            "late": int((delta > 12_000_000).sum()),
            "p50_p99_max_ms": rounded(delta),
            "late_by_round": [r["over_12ms"] for r in rows],
            "windows_over_12ms": sum(r["kill_windows_over_12ms"] for r in rows),
            "kills": sum(len(r["kills"]) for r in rows),
            "held_ticks": sum(r["held_ticks"] for r in rows),
            "big": sum(r["ladders"]["BIG"] for r in rows),
            "host_late": sum(r["host"]["over_12ms"] for r in rows),
            "host_max_ms": max(r["host"]["return_interval_p50_p99_max_ms"][-1] for r in rows),
            "cpu_cores": sum(r["cpu_seconds"] for r in rows)
            / sum(r["host"]["sent_first_to_last_return_s"] for r in rows),
            "counter_totals": {
                name: sum(r["counters"][name] for r in rows) for name in rows[0]["counters"]
            },
            "pcm_totals": {
                name: sum(r["pcm"][name] for r in rows)
                for name in ("all_zero", "unexpected_zero", "near_silence")
            },
        }
    differences = {
        f"{x}-{y}": [
            a - b for a, b in zip(summary[x]["late_by_round"], summary[y]["late_by_round"], strict=True)
        ]
        for x, y in ("BA", "DC")
    }
    return {"profiles": summary, "differences": differences}


def report(data):
    summary = data["aggregate"]
    plan = data["setup"]
    failures = data["incomplete"]
    policy = [r for r in data["series"] if r["requested"]]
    samples = [v for r in policy for v in r["readbacks"]]
    intro = [
        "# Six-millisecond clock comparison",
        "",
        (
            f"{plan['cpu']} ({plan['model']}), macOS {plan['os']}, virtual QNX 8.0.0. Four fresh boots per setting, "
            "20,000 source blocks per boot and 40 confirmed BIG worker kills per boot. "
            "See the [frozen protocol](../../../../infra/hvf/README.md) for the limits and exact order."
        ),
        "",
        (
            "A and B use the published qnx-hvf build at 250 and 1,000 µs. "
            "C and D use our build at 160 µs. Only D requests a time constraint for vCPU 0. "
            f"{sum(r['policy_rc'] == 0 for r in policy)} of 4 requests succeeded. "
            f"{sum(samples)} of {len(samples)} sampled readbacks matched."
        ),
        "",
        "| Setting | Guest intervals >12 ms by round | Total | p99 (ms) | Worst (ms) | Kill windows >12 ms / 160 | BIG share | Held ticks | Host gaps >12 ms | Mean emulator cores |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for k, r in summary["profiles"].items():
        counts = ", ".join(str(c) for c in r["late_by_round"])
        _, p99, worst = r["p50_p99_max_ms"]
        intro.append(
            f"| {k} | {counts} | {r['late']} | {p99:.3f} | {worst:.3f} | "
            f"{r['windows_over_12ms']} | {100 * r['big'] / r['source_blocks']:.1f}% | {r['held_ticks']} | "
            f"{r['host_late']} | {r['cpu_cores']:.2f} |"
        )
    intro.extend(["", "## Within-round differences in late intervals", ""])
    for k, counts in summary["differences"].items():
        intro.append(
            f"* {k.replace('-', ' minus ')} gave {', '.join(f'{c:+d}' for c in counts)}. Total {sum(counts):+d}."
        )
    intro.extend(
        [
            "",
            (
                "A negative difference means fewer late intervals. Four repetitions on one Mac cannot establish general performance. "
                "Host return gaps do not include speaker playback. CPU is the emulator's process time divided by elapsed time, across four virtual cores."
            ),
            "",
            "## Integrity",
            "",
            "| Setting | Source blocks | Zero returns | Near silence | Missing monitor | Lost trace | Dropped transport |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for k, r in summary["profiles"].items():
        c, p = r["counter_totals"], r["pcm_totals"]
        intro.append(
            f"| {k} | {r['source_blocks']:,} | {p['all_zero']} | {p['near_silence']} | "
            f"{c['safety_missing']} | {c['trace_lost']} | {c['tx_drops']} |"
        )
    intro.extend(["", f"Incomplete attempts before the 16 verified recordings numbered {len(failures)}."])
    for failure in failures:
        intro.append(f"* {failure['attempt']} at {failure['utc']} ended with {failure['reason']}.")
    intro.extend(
        [
            "",
            "[All timestamps](ticks.json.gz) · [Per-boot data, signals and method](results.json) · [Verifier](../../../../qnx/schedule_results.py)",
            "",
            (
                "Each compressed record includes guest rows in the order finish time, source sequence, lane (0 RAW, 1 SMALL, 2 BIG) and hold flag. "
                "Host rows contain send and receive times. Every time column starts with an absolute value in nanoseconds, then signed differences. "
                "Accumulate each independently. The two clocks have unrelated origins. The signal and acknowledgement arrays retain absolute guest timestamps. "
                "The offline verifier rebuilds timing, counts and windows. PCM checks were made on the original files, identified by their hashes. Regenerating audio needs the appliance."
            ),
            "",
        ]
    )
    return "\n".join(intro)


def check(folder):
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    encoded = (folder / "ticks.json.gz").read_bytes()
    data = read(folder / "results.json")
    assert data["ticks_sha256"] == digest(encoded)
    plan = data["setup"]
    assert tuple(plan["order"]) == ORDER and plan["blocks"] == 20000
    for name in ("qnx/schedule_trial.py", "infra/hvf/README.md", RECORD):
        assert plan["files"][name] == digest((ROOT / name).read_bytes())
    assert plan["files"]["infra/vm/a64-appliance/output/ifs.bin"] == read(ROOT / RECORD)["appliance_ifs"]
    receipt = data["local_build"]
    assert digest(receipt.encode()) == plan["files"]["infra/hvf/out/receipt.sha256"]
    local = "infra/hvf/out/qemu-system-aarch64"
    stock = "infra/qnx-hvf-runtime/install/bin/qemu-system-aarch64"
    for line, name in zip(
        receipt.splitlines(),
        ("build.sh", "insert.py", "earshot-policy.h", "out/qemu-system-aarch64"),
        strict=True,
    ):
        h = (
            plan["files"][local]
            if name.startswith("out/")
            else digest((ROOT / "infra/hvf" / name).read_bytes())
        )
        assert line == f"{h}  {name}"
    for r in data["series"]:
        assert r["emulator_sha256"] == plan["files"][stock if r["stock"] else local]
    assert [f["attempt"] for f in data["incomplete"]] == [
        r["attempt"].removesuffix("-second") for r in data["series"] if r["attempt"].endswith("-second")
    ]
    calculated = aggregate(data["series"], json.loads(gzip.decompress(encoded)))
    assert calculated == data["aggregate"]
    assert (folder / "README.md").read_text() == report(data)
    print("Verified 16 boots, 320,000 source blocks and 640 kill windows")
    for k, r in calculated["profiles"].items():
        print(k, r["late_by_round"], r["windows_over_12ms"], round(r["cpu_cores"], 3))


def publish(src):
    import tempfile

    if OUT.exists():
        raise FileExistsError("Keep existing clock evidence. Use --check to verify it.")
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    series = read(src / "series.json")
    failures = read(src / "failures.json") if (src / "failures.json").exists() else []
    if any(not re.fullmatch(r"[1-4]-[1-4]-[A-D](-second)?", r["attempt"]) for r in series):
        raise ValueError("Invalid slot")
    packets = [packet(src / r["attempt"], r) for r in series]
    encoded = gzip.compress(json.dumps(packets, separators=(",", ":"), allow_nan=False).encode(), mtime=0)
    data = {
        "setup": read(src / "setup.json"),
        "local_build": (ROOT / "infra/hvf/out/receipt.sha256").read_text(),
        "incomplete": [{k: r[k] for k in ("attempt", "utc", "reason")} for r in failures],
        "ticks_sha256": digest(encoded),
        "series": series,
        "aggregate": aggregate(series, packets),
    }
    with tempfile.TemporaryDirectory(dir=OUT.parent) as d:
        stage = Path(d) / "new"
        stage.mkdir()
        (stage / "ticks.json.gz").write_bytes(encoded)
        (stage / "results.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
        (stage / "README.md").write_text(report(data))
        check(stage)
        stage.rename(OUT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--publish", type=Path)
    group.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        check(OUT)
    else:
        publish(args.publish)
