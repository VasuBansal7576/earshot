"""Replay the region assignments from the compressed counter records and all output ticks."""

import argparse
import gzip
import itertools
import json
import re
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import observe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
import schedule_results as clocks

OUT = ROOT / "docs/evidence/field/virtual-clock"
EXPECTED = [
    ["off", 20000, 641710],
    ["on", 20000, 641710],
    ["on", 20000, 641711],
    ["off", 20000, 641711],
]
FILES = {
    "infra/ticks/" + name for name in ("README.md", "build.sh", "observer.h", "insert.py", "record.py")
} | {"qnx/schedule_trial.py", "qnx/src/clock.c", "bridge/earshot_world.py", clocks.RECORD}
LABELS = {
    "timer": "Sleep or spin beyond the requested wait",
    "wake_lock": "Reacquiring the emulator lock after waiting",
    "hypervisor": "In or around the hypervisor call",
    "exit_lock": "Reacquiring the emulator lock on exit",
    "other": "Other virtual CPU work",
    "unassigned": "No qualifying overlap",
}


def encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False, indent=2) + "\n").encode()


def verify(bundle):
    plan = bundle["plan"]
    assert plan["steps"] == EXPECTED and plan["schema"] == 1 and len(bundle["boots"]) == 4
    assert plan["files"] == {p: observe.digest((ROOT / p).read_bytes()) for p in FILES}
    assert plan["ifs"] == clocks.read(ROOT / clocks.RECORD)["appliance_ifs"]
    assert all(re.fullmatch("[0-9a-f]{64}", plan[k]) for k in ["emulator", "scene"])
    receipt = bundle["build"]
    for line, name in zip(
        receipt.splitlines(),
        ("build.sh", "insert.py", "observer.h", "../hvf/build.sh", "out/qemu-system-aarch64"),
        strict=True,
    ):
        sha = (
            plan["emulator"] if name.startswith("out/") else observe.digest((HERE / name).read_bytes())
        )
        assert line == f"{sha}  {name}"
    assert len({boot["run"]["files"]["trace.jsonl"] for boot in bundle["boots"]}) == 4
    assert len({boot["run"]["pcm"]["sent_pcm_sha256"] for boot in bundle["boots"]}) == 1
    counts = Counter()
    sensitive = 0
    table = []
    for i, ((mode, n, seed), boot) in enumerate(zip(EXPECTED, bundle["boots"], strict=True), 1):
        run = boot["run"]
        packets = boot["packets"]
        assert (run["profile"], run["blocks"], run["seed"]) == (mode, n, seed)
        assert run["verified_files"] == 123 and run["emulator_sha256"] == plan["emulator"]
        assert run["build_sha256"] == plan["files"][clocks.RECORD]
        assert not run["stock"] and not run["requested"] and run["spin_us"] == 250
        assert run["counters"]["restarts"] == 40
        assert not any(
            run["counters"][k] for k in ("tx_drops", "trace_lost", "safety_missing", "invalid_input")
        )
        assert not run["pcm"]["near_silence"] and not run["pcm"]["unexpected_zero"]
        clocks.verify(run, packets)
        stamps = list(itertools.accumulate(int(r[0]) for r in packets["guest"]))
        assert (
            len(boot["anchors"]) == 2
            and boot["anchors"][0]["guest"]["ns"]
            < stamps[0]
            < stamps[-1]
            < boot["anchors"][1]["guest"]["ns"]
        )
        if mode == "on":
            matched = observe.join(boot["observations"], boot["anchors"], stamps)
            assert [x["tick"] for x in matched["gaps"]] == [x["tick"] for x in run["late"]]
            counts.update(matched["counts"])
            sensitive += matched["sensitive"]
        else:
            assert boot["observations"] is None
            matched = None
        table.append(
            {
                "boot": i,
                "mode": mode,
                "blocks": n,
                "late": run["over_12ms"],
                "worst_ms": run["interval_ms"][-1],
                "mean_cores": run["cpu_cores"],
                "host_late": run["host"]["over_12ms"],
                "windows_late": run["kill_windows_over_12ms"],
                "held": run["held_ticks"],
                "matches": matched,
            }
        )
    assert sum(counts.values()) == sum(row["late"] for row in table if row["mode"] == "on")
    return {
        "boots": table,
        "counts": dict(counts),
        "sensitive": sensitive,
        "os": plan["os"],
        "model": plan["host"],
    }


def report(data):
    rows = data["boots"]
    off = [r for r in rows if r["mode"] == "off"]
    on = [r for r in rows if r["mode"] == "on"]
    late = sum(r["late"] for r in on)
    control = sum(r["late"] for r in off)
    lines = [
        "# Where the virtual CPU spent time",
        "",
        "[Question and method](../../../../infra/ticks/README.md) · [All clocks](regions.json.gz) · [Every match](summary.json) · [Calculation](../../../../infra/ticks/report.py)",
        "",
        f"{data['model']}, macOS {data['os']}, QNX 8.0 on four virtual CPUs. Each fresh boot processed 20,000 six-millisecond stereo blocks and replaced the main worker 40 times. All 80,000 inputs returned in sequence. The guest reported no dropped output, missing monitor decision or unexpected exact silence.",
        "",
        "## With the observer off and on",
        "",
        "A late interval exceeds 12 ms between two successive outputs. The host column counts gaps in received packets separately. A restart window covers the half second beginning with the confirmed signal.",
        "",
        "| Boot | Observer | Guest late | Worst guest gap (ms) | Restart windows with gaps / 40 | Held ticks | Host late | Mean CPU cores |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in rows:
        lines.append(
            f"| {r['boot']} | {r['mode']} | {r['late']} | {r['worst_ms']:.3f} | {r['windows_late']} | {r['held']} | {r['host_late']} | {r['mean_cores']:.2f} |"
        )
    lines.extend(
        [
            "",
            f"The instrumented boots had {late} late intervals and the two controls had {control}. Both modes contain the compiled hooks. Only the instrumented runs read clocks and record spans.",
            "",
            "## During the instrumented gaps",
            "",
            "For each long output interval, locate the longest single overlap of at least 3 ms with a region of the virtual CPU 0 thread. For the timer, first subtract the programmed wait. The trace keeps every span lasting at least 2 ms. Small waits can add up without an assignment.",
            "",
            "| Longest qualifying overlap | Count |",
            "| --- | ---: |",
        ]
    )
    for label, name in LABELS.items():
        lines.append(f"| {name} | {data['counts'].get(label, 0)} |")
    lines.extend(
        [
            "",
            f"Moving the conversion to the ends of the measured calibration brackets changed the chosen span or label in {data['sensitive']} intervals. A host thread can be descheduled in any region. A long lock call cannot by itself establish what kept the caller from progressing. These measurements do not separate the guest, emulator and macOS contributions within a region.",
            "",
            "## Reproduce",
            "",
            "On the provisioned Mac, use an idle appliance image and run each command in order. Keep the pilot separate. The last command works in the public checkout using only Python and NumPy.",
            "",
            "```sh",
            "bash infra/ticks/build.sh",
            "world/.venv/bin/python infra/ticks/controls.py --writer",
            "world/.venv/bin/python infra/ticks/record.py pilot",
            "world/.venv/bin/python infra/ticks/record.py paired",
            "world/.venv/bin/python infra/ticks/report.py --check",
            "```",
            "",
            "Pass the new paired folder to `report.py --inspect PATH` to compute the same comparison without changing these records. The compressed file contains the exact recorder headers, retained counter spans, clock brackets, guest intervals, packet clocks and guest confirmations. The [verifier](../../../../qnx/schedule_results.py) also checks every sequence, hold, lane, signal and replacement against the per-boot totals.",
            "",
        ]
    )
    return "\n".join(lines).encode()


def extract(path):
    plan = clocks.read(path / "plan.json")
    assert plan["steps"] == EXPECTED
    boots = []
    for i, (mode, _, _) in enumerate(EXPECTED, 1):
        folder = path / f"{i}-{mode}"
        row = clocks.read(folder / "result.json")
        anchors = clocks.read(folder / "clocks.json")
        assert anchors[0] == clocks.read(folder / "first.json")
        for key in ["before.json", "after.json"]:
            assert row["files"][key] == observe.digest((folder / key).read_bytes())
        packets = clocks.packet(folder, row)
        raw = folder / "regions.bin"
        assert raw.is_file() == (mode == "on")
        observations = observe.unpack(raw.read_bytes()) if mode == "on" else None
        boots.append({"run": row, "packets": packets, "anchors": anchors, "observations": observations})
    return {"plan": plan, "build": (HERE / "out/receipt.sha256").read_text(), "boots": boots}


def check(folder):
    raw = (folder / "regions.json.gz").read_bytes()
    result = verify(json.loads(gzip.decompress(raw)))
    result["stream_sha256"] = observe.digest(raw)
    assert (folder / "summary.json").read_bytes() == encode(result)
    assert (folder / "README.md").read_bytes() == report(result)
    print(
        "PASS 4 paired boots, 80,000 source blocks, 160 replacements, matched counter brackets and gaps",
        result["counts"],
    )


def write(bundle):
    result = verify(bundle)
    raw = gzip.compress(
        json.dumps(bundle, separators=(",", ":"), sort_keys=True, allow_nan=False).encode(), mtime=0
    )
    result["stream_sha256"] = observe.digest(raw)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() or OUT.is_symlink():
        raise FileExistsError("Existing public clock measurements preserved")
    with TemporaryDirectory(dir=OUT.parent) as temporary:
        folder = Path(temporary) / "files"
        folder.mkdir()
        (folder / "regions.json.gz").write_bytes(raw)
        (folder / "summary.json").write_bytes(encode(result))
        (folder / "README.md").write_bytes(report(result))
        check(folder)
        folder.rename(OUT)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true")
    group.add_argument("--inspect", type=Path)
    group.add_argument("--publish", type=Path)
    args = parser.parse_args()
    if args.check:
        check(OUT)
    elif args.inspect:
        print(report(verify(extract(args.inspect))).decode())
    else:
        write(extract(args.publish))
