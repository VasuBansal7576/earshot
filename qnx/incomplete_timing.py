"""Preserve an incomplete worker capture without qualifying it as a complete model trial."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np
from delivery import host_delivery
from timing_run import BLOCKS, OUTPUT, WORKERS, digest, join, read, require, write
from verify_endurance import audit_pcm


def inspect(src):
    def sequence(name):
        for end in (".previous", ""):
            with gzip.open(src / (name + end + ".gz"), "rb") as f:
                for line in f:
                    yield json.loads(line)

    info = read(src / "after.json")
    bridge = read(src / "summary.json")
    require(
        bridge["sent"] == bridge["received"] == BLOCKS == info["source_blocks"]
        and not bridge["seq_errors"],
        "Incomplete source capture",
    )
    require(not info["trace_lost"] and not info["tx_drops"], "Incomplete output trace")
    ticks = list(sequence(OUTPUT))
    markers = []

    def collect():
        for event in sequence(WORKERS):
            if event.get("observer_overrun"):
                markers.append(event)
            else:
                yield event

    partial = join(ticks, collect(), BLOCKS, info["blocks"])
    require(markers, "Use timing_run.py --analyze on a complete recording")
    audio = [r for r in ticks if not r["host_repeat"]]
    for gap in markers:
        # Worker IDs index *source inputs*. A large change between published
        # IDs can include skipped or warming frames. It is not a count of
        # lost samples or proof that every intermediate ID ever completed.
        a, b = gap["from_id"], gap["to_id"]
        require(0 < a < b <= BLOCKS and b - a > 64, "Unexpected observer marker")
        key = gap["worker"].lower() + "_status"
        ahead = audio[a : b - 1]
        gap["intervening_inputs"] = len(ahead)
        gap["intervening_worker_available_at_output"] = sum(r[key] != 0 for r in ahead)
        gap["ladder"] = np.bincount([r["ladder"] for r in ahead], minlength=3).tolist()
    root = Path(__file__).resolve().parents[1]
    require(partial["intervals_over_12ms"] == info["intervals_over_12ms"], "Wrong interval count")
    return {
        "complete_worker_record": False,
        "eligible_for_timing_acceptance": False,
        "overruns": markers,
        "explanation": "The independent output trace is continuous. Two worker observer markers preclude complete worker timing. Warm-up and skipped inputs do not produce records. Counts include only observed model completions.",
        "source_blocks": BLOCKS,
        "observed": partial["model_compute_all"],
        "peak": float(max(r["peak"] for r in ticks)),
        "lanes": partial["arrival_to_output_finish"],
        "monitor": partial["safety"],
        "late": partial["late"],
        "intervals_over_12ms": partial["intervals_over_12ms"],
        "finish": partial["finish_interval"],
        "held_ticks": partial["held_ticks"],
        "trace_lost": info["trace_lost"],
        "host": host_delivery(src / "timing.csv", BLOCKS),
        "pcm": audit_pcm(src, root / "world/out/talk_with_friend/mix_binaural.wav", BLOCKS),
        "files": {
            p.name: digest(p)
            for p in sorted(src.iterdir())
            if p.suffix in (".json", ".csv", ".wav", ".gz", ".kev")
        },
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("capture", type=Path)
    p.add_argument("report", type=Path)
    args = p.parse_args()
    result = inspect(args.capture)
    print(result["overruns"], result["observed"])
    if args.report.exists():
        require(read(args.report) == result, "Incomplete recording changed")
    else:
        write(args.report, result)
