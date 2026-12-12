"""Pack and recheck both the isolated ARM test and four complete paced recordings."""

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models/c_infer/accelerate"))
from measure import (
    BLOCKS,
    EVIDENCE,
    MODELS,
    NATIVE,
    ORDER,
    RECORD,
    digest,
    fingerprint,
    read,
    validation,
)
from timing_archive import FORMAT, replay


def check_steps(folder):
    refs = {v["model"]: v for v in read(RECORD.parent / "parity.json")}
    run = read(folder / "steps.json")
    assert run["guest"] and run["source"] == fingerprint()
    assert set(run["results"]) == set(MODELS)
    for name, group in run["results"].items():
        weight = read(NATIVE / (name + ".weights.json"))
        assert run["inputs"][name + ".weights"] == weight["blob_sha256"]
        assert set(group) == {"native", "original"}
        for version, record in group.items():
            assert record["steps"] == 10000 and record["reset_identical"] == 100
            assert record["audio_pass"] and 0 <= record["peak_audio_error"] <= 0.0001
            assert 60 <= record["snr_db"] < 500 and 0 <= record["final_state_error"] < 1
            assert record["reference_sha256"] == refs[name]["pytorch_sha256"]
            assert record["state_count"] == refs[name]["state_floats"] == weight["state_floats"]
            assert re.fullmatch("[a-f0-9]{64}", record["audio_sha256"])
            payload = gzip.decompress((folder / f"{name}-{version}.ns.gz").read_bytes())
            assert hashlib.sha256(payload).hexdigest() == record["timing_sha256"]
            ns = np.frombuffer(payload, dtype="<u8")
            assert len(ns) == 10000 and (ns > 0).all()
            assert (np.percentile(ns, [50, 99, 100]) / 1e6).tolist() == record["step_p50_p99_max_ms"]
            assert np.mean(ns) / 1e6 == record["mean_ms"] and ns[0] / 1e6 == record["first_ms"]
            assert np.count_nonzero(ns > 6_000_000) == record["exceeded_6_ms"]
        assert (
            group["native"]["model_bytes_excluding_weights"]
            > group["original"]["model_bytes_excluding_weights"]
        )
    return run


def check(folder):
    info = check_steps(folder)
    recordings = []
    controls = set()
    objects = []
    raw = []
    for i, variant in enumerate(ORDER, 1):
        key = f"{i}-{variant}"
        report = read(folder / (key + ".json"))
        inputs = report["pcm"]
        trial = report["run"]
        build = trial["identity"]
        assert build["build_sha256"] == digest(RECORD) and build["profile"] == "A"
        assert build["stock"] and build["spin_us"] == 250 and not build["requested"]
        assert build["guest"] == "QNX 8.0.0 QEMU_virt"
        assert build["verified_files"] == len(read(RECORD)["deployed"])
        assert (
            build["emulator_sha256"]
            == "31ffeb9f555d8ceee48643148ab4ea28f5b1a2a22ee2ecd87597284bfb4644c8"
        )
        assert trial["variant"] == variant
        assert 600 < trial["elapsed_s"] < 700 and 0 < trial["emulator_cpu_s"] < 4000
        assert trial["mean_cores"] == trial["emulator_cpu_s"] / trial["elapsed_s"]
        if variant == "neon":
            files = trial["files"]
            assert set(files) == {
                "lib/libai_neon.so",
                "earshot-ctl",
                "earshot-ai",
                "earshot-ai-big",
                "earshot-ai-small",
                "models/big/big.weights",
                "models/small/small.weights",
            }
            assert files["earshot-ai-big"] == files["earshot-ai-small"] == files["earshot-ai"]
            for name in MODELS:
                assert files[f"models/{name}/{name}.weights"] == info["inputs"][name + ".weights"]
            objects.append(files)
        else:
            assert not trial["files"]
        assert trial["verified"] == len(read(RECORD)["deployed"] | trial["files"])
        assert (
            inputs["identical_input"]
            and inputs["source_loops"] == 21
            and inputs["frames"] == BLOCKS * 96
        )
        assert inputs["reference"] == "talk_with_friend"
        assert inputs["all_zero"] == report["stream"]["silent_blocks"]
        assert report["guest_delacktime_ms"] == 1 and report["source_blocks"] == BLOCKS
        assert not report["host_delivery"]["physical_playback"]
        controls.add((inputs["reference_pcm_sha256"], inputs["sent_pcm_sha256"]))
        path = folder / (key + ".ns.gz")
        assert report["replay"] == {"format": FORMAT, "sha256": digest(path)}
        replay(gzip.decompress(path.read_bytes()), report)
        raw.append(report)
        streams = report["arrival_to_output_finish"]
        summary = {
            "trial": key,
            "variant": variant,
            "main_ms": report["model_compute"]["BIG"]["p99_ms"],
            "backup_ms": report["model_compute"]["SMALL"]["p99_ms"],
            "main_all_ms": report["model_compute_all"]["BIG"]["p99_ms"],
            "backup_all_ms": report["model_compute_all"]["SMALL"]["p99_ms"],
            "main_late": report["model_compute_all"]["BIG"]["over_6ms"],
            "backup_late": report["model_compute_all"]["SMALL"]["over_6ms"],
            "main_missing": report["without_worker_result"]["BIG"],
            "backup_missing": report["without_worker_result"]["SMALL"],
            "main_selected": streams["BIG"]["n"],
            "backup_selected": streams["SMALL"]["n"],
            "raw_selected": streams["RAW"]["n"],
            "zero": inputs["all_zero"],
            "near_silence": inputs["near_silence"],
            "held": report["held_ticks"],
            "monitor_missing": report["unstamped_safety"],
            "guest_gaps": report["intervals_over_12ms"],
            "host_gaps": report["host_delivery"]["over_12ms"],
            "max_interval_ms": report["finish_interval"]["max_ms"],
            "cores": trial["mean_cores"],
        }
        assert sum(summary[k] for k in ("main_selected", "backup_selected", "raw_selected")) == BLOCKS
        recordings.append(summary)
    assert len(controls) == 1 and objects[0] == objects[1]
    first, second, third, fourth = recordings
    changes = []
    for candidate, control in [(second, first), (third, fourth)]:
        changes.append({k: candidate[k] - control[k] for k in first if k not in ("trial", "variant")})
    outcomes = {
        "faster_both": all(p["main_ms"] < 0 for p in changes),
        "both_below_limit": max(second["main_ms"], third["main_ms"]) <= 4.5,
        "complete_steps": all(v["n"] == 100000 for r in raw for v in r["model_compute"].values()),
        "complete_source": all(not r["zero"] for r in recordings),
        "no_more_missing": sum(p["main_missing"] for p in changes) <= 0,
        "at_least_as_many_main": sum(p["main_selected"] for p in changes) >= 0,
    }
    return {
        "recordings": recordings,
        "paired_changes": changes,
        "criteria": outcomes,
        "favorable": all(outcomes.values()),
    }


def publish(steps, trials):
    assert read(trials / "sources.json") == fingerprint()
    measures = check_steps(steps / "measurements")
    for name in MODELS:
        for engine in ("original", "native"):
            row, _ = validation((steps / f"{name}-{engine}.bin").read_bytes(), name, 10000)
            assert row == measures["results"][name][engine]
    EVIDENCE.mkdir(exist_ok=False)
    for file in (steps / "measurements").iterdir():
        if file.name == "steps.json" or file.name.endswith(".ns.gz"):
            shutil.copyfile(file, EVIDENCE / file.name)
    for i, variant in enumerate(ORDER, 1):
        key = f"{i}-{variant}"
        for source, ext in (("capture.ns.gz", ".ns.gz"), ("comparison.json", ".json")):
            shutil.copyfile(trials / key / source, EVIDENCE / (key + ext))
    result = check(EVIDENCE)
    (EVIDENCE / "summary.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps(result["criteria"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", nargs=2, metavar=("STEPS", "COMPARISON"), type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run without -O")
    if args.publish:
        publish(*args.publish)
    else:
        assert read(EVIDENCE / "summary.json") == check(EVIDENCE)
        print("PASS optional ARM comparison, both one-core tests and all four paced sessions")
