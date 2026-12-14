"""One-core speech parity and throughput, then crossover trials on private QNX disk copies."""

import argparse
import gzip
import hashlib
import io
import json
import struct
import subprocess
import sys
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent
ROOT = NATIVE.parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
import timing_archive
from build_record import RECORD, verify_guest
from cold_boot import SSH, stats
from low_delay import audio_network
from schedule_trial import SOURCE, audit_pcm, cpu_seconds, isolated, remote, save
from timing_run import BLOCKS, OUTPUT, WORKERS, analyze_capture, digest

BIN = ROOT / "qnx/build/native"
DATA = ROOT / "bridge/out/native"
REF = ROOT / "models/ref_vectors"
EVIDENCE = ROOT / "docs/evidence/field/native"
ORDER = ("ort", "neon", "neon", "ort")
ENGINES = {"ort": "onnxruntime", "neon": "neon-speech", "fill": "neon-speech"}
MODELS = ("small", "big")


def read(path):
    return json.loads(path.read_text())


def fingerprint():
    source = [
        NATIVE / name
        for name in (
            "earshot.c",
            "earshot.h",
            "ai_engine.c",
            "ai_engine.h",
            "native_cells.h",
            "accelerate/capture.c",
            "accelerate/build.sh",
            "accelerate/PROTOCOL.md",
        )
    ]
    return {str(f.relative_to(ROOT)): digest(f) for f in source}


def check_sources(name):
    model = NATIVE / (name + ".weights")
    meta = read(model.with_suffix(".weights.json"))
    assert digest(model) == meta["blob_sha256"]
    ref = REF / (name + "-last")
    return model, ref / "network_input.f32"


def package(mapping):
    """Use only fixed guest paths on a newly started scratch VM."""
    assert SSH[2] == "2233" and SSH[-1] == "root@127.0.0.1"
    payload = io.BytesIO()
    with tarfile.open(fileobj=payload, mode="w", format=tarfile.USTAR_FORMAT, dereference=True) as tar:
        for target, local in mapping.items():
            assert local.is_file() and not local.is_symlink()
            assert not target.startswith("/") and ".." not in target.split("/")
            entry = tar.gettarinfo(str(local), arcname=target)
            entry.mode = 0o755 if target.startswith("earshot-") else 0o644
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            with local.open("rb") as f:
                tar.addfile(entry, f)
    subprocess.run(
        SSH + ["cd /data/earshot && tar -xf -"], input=payload.getvalue(), timeout=45, check=True
    )
    expected = {target: digest(p) for target, p in mapping.items()}
    verify_guest(SSH, expected)
    return expected


def validation(result, name, steps):
    magic, n, states, model_bytes, work_bytes = struct.unpack_from("<5I", result)
    meta = read(NATIVE / (name + ".weights.json"))
    assert magic == 0x41524D31 and n == steps and states == meta["state_floats"]
    times = np.frombuffer(result, dtype="<u8", offset=20, count=n)
    assert (times > 0).all()
    y = np.frombuffer(result, dtype="<f4", offset=20 + 8 * n, count=96 * n)
    state = np.frombuffer(result, dtype="<f4", offset=20 + 8 * n + 384 * n)
    assert len(state) == states and np.isfinite(y).all() and np.isfinite(state).all()
    ref = REF / (name + ("-last-long" if steps == 10000 else "-last"))
    fixed = np.fromfile(ref / "neural_output.f32", dtype="<f4")[: steps * 96]
    assert fixed.shape == y.shape
    diff = np.subtract(fixed, y, dtype=np.float64)
    snr = float(
        10 * np.log10(np.linalg.norm(fixed.astype(np.float64)) ** 2 / max(1e-30, np.dot(diff, diff)))
    )
    peak = float(np.max(np.abs(diff)))
    report = {
        "steps": n,
        "model_bytes_excluding_weights": model_bytes,
        "work_bytes": work_bytes,
        "state_count": states,
        "peak_audio_error": peak,
        "snr_db": snr,
        "audio_pass": peak <= 1e-4 and snr >= 60.0,
        "reset_identical": min(n, 100),
        "first_ms": float(times[0]) / 1e6,
        "step_p50_p99_max_ms": (np.percentile(times, [50, 99, 100]) / 1e6).tolist(),
        "mean_ms": float(np.mean(times) / 1e6),
        "exceeded_6_ms": int((times > 6000000).sum()),
        "audio_sha256": hashlib.sha256(y).hexdigest(),
        "reference_sha256": hashlib.sha256(fixed).hexdigest(),
        "timing_sha256": hashlib.sha256(times).hexdigest(),
    }
    if n in (2000, 10000):
        truth = np.fromfile(ref / "final_state.f32", dtype="<f4")
        assert truth.shape == state.shape
        report["final_state_error"] = float(np.max(np.abs(state - truth)))
    return report, times


def isolated_steps(path, guest, steps):
    files = {}
    for name in MODELS:
        weights, pcm = check_sources(name)
        files[name + ".weights"] = weights
        files[name + ".f32"] = pcm
    for key in ("original", "native"):
        files["earshot-test-" + key] = BIN / (key + (".qnx" if guest else ""))
    if guest:
        package(files)
    times_dir = path / "measurements"
    times_dir.mkdir()
    collection = {}
    for name in MODELS:
        runs = collection[name] = {}
        for key in ("original", "native"):
            program = "earshot-test-" + key
            weights = name + ".weights"
            x = name + ".f32"
            if guest:
                core, priority = (3, 21) if name == "small" else (1, 20)
                command = (
                    f"cd /data/earshot && on -C {core} -p {priority}f ./{program} {weights} {x} {steps}"
                )
                run = SSH + [command]
            else:
                run = [files[program], files[weights], files[x], str(steps)]
            raw = subprocess.check_output(run, timeout=300)
            (path / (name + "-" + key + ".bin")).write_bytes(raw)
            report, times = validation(raw, name, steps)
            runs[key] = report
            (times_dir / (name + "-" + key + ".ns.gz")).write_bytes(
                gzip.compress(times.tobytes(), mtime=0)
            )
            print(name, key, json.dumps(report), flush=True)
    save(
        times_dir / "steps.json",
        {
            "guest": guest,
            "source": fingerprint(),
            "inputs": {k: digest(v) for k, v in files.items()},
            "results": collection,
        },
    )
    if any(not case["audio_pass"] for cases in collection.values() for case in cases.values()):
        raise RuntimeError("At least one trajectory failed audio parity. Keep the measurements.")


def replace_speech():
    """Called only after stopping Earshot inside a verified, disposable VM."""
    objects = {
        "lib/libai_neon.so": BIN / "libai_neon.so",
        "earshot-ctl": BIN / "earshot-ctl",
        **{"earshot-" + p: BIN / "earshot-ai" for p in ("ai", "ai-big", "ai-small")},
    }
    for name in MODELS:
        objects[f"models/{name}/{name}.weights"] = check_sources(name)[0]
    return package(objects)


def capture(folder, variant, identity, *, smoke=False, extra=None):
    """extra: guest path -> local file, installed over the Arm files (catch-up worker only)."""
    assert not stats()["streaming"] and stats()["blocks"] == 0
    assert (variant == "fill") == bool(extra)
    remote("sh stop.sh")
    installed = replace_speech() if variant in ("neon", "fill") else {}
    if extra:
        installed |= package(extra)
    verify_guest(SSH, read(RECORD)["deployed"] | installed)
    (folder / "boot.log").write_bytes(remote("sh start.sh"))
    remote(
        "echo off >/dev/earshot/tracks && echo cafe >/dev/earshot/preset && echo normal >/dev/earshot/fit"
    )
    with audio_network(appliance=True):
        before = stats()
        assert (
            before["engine"] == ENGINES[variant] and before["high_res_timer"] and not before["tracks"]
        )
        assert before["blocks"] == 0 and not before["streaming"]
        for pid, ready, suffix in (
            ("ai_pid", "ai_ready_pid", ""),
            ("small_pid", "small_ready_pid", "-small"),
        ):
            assert before[pid] == before[ready] > 1
            log = remote(f"cat logs/earshot-supervisor{suffix}.log").decode()
            (folder / f"probes{suffix}.log").write_text(log)
            assert f"probe_summary pid={before[pid]} " in log and "secured=1 uid=65534 gid=65534" in log
            assert "controls=2" in log
        before["guest_delacktime_ms"] = int(remote("sysctl -n net.inet.tcp.delacktime"))
        assert before["guest_delacktime_ms"] == 1
        save(folder / "before.json", before)
        start_cpu = cpu_seconds(identity["pid"])
        start = time.monotonic()
        seconds = 30 if smoke else 630
        with (folder / "bridge.log").open("w") as log:
            subprocess.run(
                [
                    sys.executable,
                    ROOT / "bridge/earshot_world.py",
                    "--port",
                    "7100",
                    "--scene",
                    "talk_with_friend",
                    "--seconds",
                    str(seconds),
                    "--in-flight",
                    "4",
                    "--no-play",
                    "--capture",
                    folder,
                ],
                stdout=log,
                stderr=log,
                check=True,
                timeout=seconds + 65,
            )
        duration = time.monotonic() - start
        process_cpu = cpu_seconds(identity["pid"]) - start_cpu
        time.sleep(0.5)
        after = stats()
        save(folder / "after.json", after)
        assert after["engine"] == before["engine"] and after["source_blocks"] == seconds * 1000 // 6
        assert not after["streaming"] and not after["trace_lost"] and not after["tx_drops"]
        assert after["ai_pid"] == before["ai_pid"] and after["small_pid"] == before["small_pid"]
    run = {
        "variant": variant,
        "files": installed,
        "verified": len(read(RECORD)["deployed"] | installed),
        "elapsed_s": duration,
        "emulator_cpu_s": process_cpu,
        "mean_cores": process_cpu / duration,
        "identity": {k: v for k, v in identity.items() if k != "pid"},
    }
    save(folder / "identity.json", run)
    print(
        variant,
        "source blocks",
        after["source_blocks"],
        "over 12 ms",
        after["intervals_over_12ms"],
        "cores",
        round(run["mean_cores"], 3),
        flush=True,
    )
    if smoke:
        pcm = audit_pcm(folder, SOURCE, 5000)
        assert not pcm["all_zero"] and not pcm["near_silence"]
        save(folder / "smoke.json", pcm)
        return
    for name in (OUTPUT, WORKERS):
        for suffix in (".previous", ""):
            target = name + suffix
            part = remote("cat " + target)
            (folder / (target + ".gz")).write_bytes(gzip.compress(part, compresslevel=2, mtime=0))


def analyze(folder):
    trial = read(folder / "identity.json")
    report = analyze_capture(folder)
    for name in ("comparison.json", "capture.ns.gz"):
        report["capture_sha256"].pop(name, None)
    archive = timing_archive.pack(report, folder)
    timing_archive.replay(gzip.decompress(archive), report)
    report["run"] = trial
    report["pcm"] = audit_pcm(folder, SOURCE, BLOCKS)
    report["replay"] = {"format": timing_archive.FORMAT, "sha256": hashlib.sha256(archive).hexdigest()}
    assert report["source_blocks"] == BLOCKS
    save(folder / "comparison.json", report)
    (folder / "capture.ns.gz").write_bytes(archive)
    print(
        trial["variant"],
        "main",
        report["model_compute"]["BIG"],
        "missing",
        report["without_worker_result"],
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("host", "steps", "smoke", "compare", "analyze"))
    parser.add_argument("--count", choices=(200, 2000, 10000), type=int, default=10000)
    parser.add_argument("--folder", type=Path)
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Enable assertions")
    if args.action == "analyze":
        if not args.folder:
            parser.error("--folder is required")
        for i, choice in enumerate(ORDER):
            analyze(args.folder / f"{i + 1}-{choice}")
        return
    if args.folder:
        parser.error("--folder is only used for analysis")
    path = DATA / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ") + "-" + args.action)
    path.mkdir(parents=True)
    print(path, flush=True)
    if args.action == "host":
        isolated_steps(path, False, args.count)
    elif args.action in ("steps", "smoke"):
        with isolated(path, "A") as identity:
            if args.action == "steps":
                isolated_steps(path, True, args.count)
            else:
                capture(path, "neon", identity, smoke=True)
    else:
        save(path / "sources.json", fingerprint())
        for i, choice in enumerate(ORDER):
            folder = path / f"{i + 1}-{choice}"
            folder.mkdir()
            with isolated(folder, "A") as identity:
                capture(folder, choice, identity)
        for i, choice in enumerate(ORDER):
            analyze(path / f"{i + 1}-{choice}")


if __name__ == "__main__":
    main()
