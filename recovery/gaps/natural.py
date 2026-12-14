"""Four uninterrupted Arm streams: reset, catch-up, catch-up, reset. No injected gaps. See NATURAL.md."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "models/c_infer/accelerate"))
import measure as m
from endurance_trial import paired

BUILD = ROOT / "qnx/build/gaps"
OUT = ROOT / "out/gaps-natural"
PUBLIC = ROOT / "docs/evidence/field/gaps/natural"
ORDER = ("neon", "fill", "fill", "neon")
PAIRS = ((2, 1), (3, 4))
# Digest of the clean worker recorded by the paired kitchen study (run.json "clean").
CLEAN = "bbd5104f5573dbc5ac84a781aa4147120bd9002a937c372decf3fabcb416ef0a"
SOURCES = ("NATURAL.md", "natural.py", "fill.h", "variant.py", "build.sh")


def sources():
    files = [HERE / n for n in SOURCES] + [BUILD / "fill.c", ROOT / "models/c_infer/accelerate/measure.py"]
    return {p.relative_to(ROOT).as_posix(): m.digest(p) for p in files}


def worker():
    fill = BUILD / "fill"
    if m.digest(fill) != CLEAN:
        raise ValueError("qnx/build/gaps/fill is not the clean worker from the paired study")
    return {name: fill for name in ("earshot-ai-big", "earshot-ai-small")}


def record(top):
    for i, variant in enumerate(ORDER, 1):
        folder = top / f"{i}-{variant}"
        if (folder / "identity.json").is_file():
            continue
        if folder.exists():
            folder.rename(top / f"interrupted-{i}-{variant}-{datetime.now(UTC):%Y%m%dT%H%M%S}")
        folder.mkdir()
        print("Boot", i, variant, flush=True)
        with m.isolated(folder, "A") as identity:
            assert identity["stock"] and identity["spin_us"] == 250
            m.capture(folder, variant, identity, extra=worker() if variant == "fill" else None)
    for i, variant in enumerate(ORDER, 1):
        folder = top / f"{i}-{variant}"
        if not (folder / "comparison.json").is_file():
            m.analyze(folder)


def row(report, native):
    trial, pcm, streams = report["run"], report["pcm"], report["arrival_to_output_finish"]
    files = trial["files"]
    expected = dict(native)
    if trial["variant"] == "fill":
        expected |= {k: CLEAN for k in ("earshot-ai-big", "earshot-ai-small")}
    assert files == expected, "installed files differ from the protocol"
    s = {
        "variant": trial["variant"],
        "main_ms": report["model_compute"]["BIG"]["p99_ms"],
        "backup_ms": report["model_compute"]["SMALL"]["p99_ms"],
        "main_missing": report["without_worker_result"]["BIG"],
        "backup_missing": report["without_worker_result"]["SMALL"],
        "main_selected": streams["BIG"]["n"],
        "backup_selected": streams["SMALL"]["n"],
        "raw_selected": streams["RAW"]["n"],
        "held": report["held_ticks"],
        "guest_gaps": report["intervals_over_12ms"],
        "host_gaps": report["host_delivery"]["over_12ms"],
        "max_interval_ms": report["finish_interval"]["max_ms"],
        "cores": trial["mean_cores"],
        "zero": pcm["all_zero"],
        "near_silence": pcm["near_silence"],
        "monitor_missing": report["unstamped_safety"],
    }
    s["non_main"] = s["backup_selected"] + s["raw_selected"]
    s["safe"] = bool(
        pcm["identical_input"]
        and report["source_blocks"] == m.BLOCKS
        and s["main_selected"] + s["non_main"] == m.BLOCKS
        and not s["zero"]
        and not s["monitor_missing"]
        and not report["stream"]["silent_blocks"]
    )
    return s


def summarize(top):
    run = m.read(top / "run.json")
    rows = [row(m.read(top / f"{i}-{v}" / "comparison.json"), run["native"]) for i, v in enumerate(ORDER, 1)]
    changes = []
    for a, b in PAIRS:
        fill, reset = rows[a - 1], rows[b - 1]
        changes.append({k: fill[k] - reset[k] for k in fill if k not in ("variant", "safe")})
    criteria = {
        "all_safe": all(r["safe"] for r in rows),
        "fewer_non_main_both": all(c["non_main"] < 0 for c in changes),
        "fewer_missing_main_both": all(c["main_missing"] < 0 for c in changes),
    }
    result = {"recordings": rows, "paired_changes": changes, "criteria": criteria,
              "recommend_opt_in": all(criteria.values())}
    m.save(top / "summary.json", result)
    print(json.dumps(result, indent=2))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", action="store_true")
    group.add_argument("--resume", type=Path)
    group.add_argument("--summarize", type=Path)
    args = parser.parse_args()
    if not __debug__ or m.SSH[2] != "2233":
        raise SystemExit("Use the private appliance with assertions enabled.")
    if args.summarize:
        summarize(args.summarize.resolve())
        return
    if args.resume:
        top = args.resume.resolve()
        assert top.parent == OUT and m.read(top / "run.json")["sources"] == sources()
    else:
        worker()
        top = OUT / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ") + "-natural")
        top.mkdir(parents=True)
        m.save(top / "run.json", {"sources": sources(), "native": paired()["files"], "clean": CLEAN,
                                  "order": ORDER})
    print(top, flush=True)
    record(top)
    summarize(top)


if __name__ == "__main__":
    main()
