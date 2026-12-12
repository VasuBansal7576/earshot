"""Collect virtual CPU 0 activity on a temporary QNX 8 appliance. No speakers."""

import argparse
import ctypes
import json
import os
import platform
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import observe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "qnx"))
import schedule_results as clocks
import schedule_trial as trial

BINARY = HERE / "out/qemu-system-aarch64"
DATA = ROOT / "out/virtual-clock"
KEY = "EARSHOT_VIRTUAL_CLOCK"
PILOT = [("on", 5000, 641709)]
PAIRS = [("off", 20000, 641710), ("on", 20000, 641710), ("on", 20000, 641711), ("off", 20000, 641711)]


def plan(steps):
    paths = [
        "infra/ticks/" + file
        for file in ("README.md", "observer.h", "insert.py", "build.sh", "record.py")
    ]
    paths += [
        "qnx/schedule_trial.py",
        "qnx/src/clock.c",
        "bridge/earshot_world.py",
        "docs/evidence/field/build.json",
    ]
    files = {p: observe.digest((ROOT / p).read_bytes()) for p in paths}
    return {
        "schema": 1,
        "steps": [list(row) for row in steps],
        "files": files,
        "ifs": observe.digest((trial.VM / "ifs.bin").read_bytes()),
        "emulator": observe.digest(BINARY.read_bytes()),
        "scene": observe.digest(trial.SOURCE.read_bytes()),
        "host": subprocess.check_output(["sysctl", "-n", "hw.model"], text=True).strip(),
        "os": platform.mac_ver()[0],
    }


@contextmanager
def monitored(filename, mode):
    assert mode in ("on", "off") and KEY not in os.environ and mode not in trial.PROFILES
    assert filename.is_absolute() and not filename.exists() and not filename.is_symlink()
    trial.PROFILES[mode] = (BINARY, 250, False)
    if mode == "on":
        os.environ[KEY] = str(filename)
    try:
        yield
    finally:
        os.environ.pop(KEY, None)
        del trial.PROFILES[mode]


def anchor():
    now = ctypes.CDLL("/usr/lib/libSystem.B.dylib").mach_absolute_time
    now.argtypes = []
    now.restype = ctypes.c_uint64
    start = now()
    guest = trial.remote("./earshot-clock")
    end = now()
    return {"start": start, "guest": json.loads(guest), "end": end}


def analyze(folder):
    row = json.loads((folder / "identity.json").read_bytes())
    result = trial.summarize(folder, row)
    packets = clocks.packet(folder, result)
    clocks.verify(result, packets)
    assert result["verified_files"] == 123 and result["blocks"] == result["counters"]["source_blocks"]
    assert result["counters"]["restarts"] == len(result["kills"])
    assert not result["pcm"]["unexpected_zero"] and not result["pcm"]["near_silence"]
    assert not any(
        result["counters"][k] for k in ("tx_drops", "trace_lost", "safety_missing", "invalid_input")
    )
    print(
        folder.name,
        result["over_12ms"],
        "late gaps,",
        result["kill_windows_over_12ms"],
        "late windows,",
        round(result["cpu_cores"], 3),
        "CPU cores",
        flush=True,
    )
    path = folder / "regions.bin"
    if row["profile"] == "on":
        assert not path.is_symlink() and path.stat().st_mode & 0o777 == 0o600
        report = observe.unpack(path.read_bytes())
        calibration = json.loads((folder / "clocks.json").read_bytes())
        stamps = []
        t = 0
        for step, *_ in packets["guest"]:
            t += step
            stamps.append(t)
        findings = observe.join(report, calibration, stamps)
        print(findings["clocks"], findings["counts"], "sensitive", findings["sensitive"], flush=True)
        assert len(findings["gaps"]) == result["over_12ms"]
        trial.save(folder / "matches.json", findings)
    else:
        assert not path.exists()
    trial.save(folder / "result.json", result)


def collect(folder, mode, n, seed):
    if folder.exists():
        if not (folder / "identity.json").is_file():
            raise RuntimeError(
                f"Preserved incomplete capture in {folder}. Review it before proceeding."
            )
        analyze(folder)
        return
    folder.mkdir()
    path = folder / "regions.bin"
    print(datetime.now(UTC).isoformat(), folder.name, "starting", flush=True)
    with (
        monitored(path, mode),
        trial.isolated(folder, mode) as identity,
        trial.audio_network(appliance=True),
    ):
        assert not identity["stock"] and not identity["requested"] and identity["spin_us"] == 250
        assert identity["emulator_sha256"] == observe.digest(BINARY.read_bytes())
        assert path.exists() == (mode == "on")
        first = anchor()
        trial.save(folder / "first.json", first)
        rec = trial.capture(folder, identity, n, seed)
        trial.save(folder / "identity.json", rec)
        trial.save(folder / "clocks.json", [first, anchor()])
    analyze(folder)


def run(steps, label, resume=None):
    if not __debug__ or platform.system() != "Darwin" or platform.machine() != "arm64":
        raise RuntimeError("Use Apple Silicon with assertions enabled")
    if KEY in os.environ or trial.SSH[2] != "2233" or BINARY.is_symlink() or trial.check():
        raise RuntimeError("Verify the original appliance and use the private emulator binary")
    subprocess.run(["shasum", "-a", "256", "-c", "out/receipt.sha256"], cwd=HERE, check=True)
    subprocess.run(["codesign", "--verify", BINARY], check=True)
    setup = plan(steps)
    if resume:
        folder = Path(resume).resolve()
        if folder.parent != DATA or json.loads((folder / "plan.json").read_bytes()) != setup:
            raise ValueError("The requested continuation has a different measurement plan")
    else:
        folder = DATA / (datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ-") + label)
        folder.mkdir(parents=True, exist_ok=False)
        trial.save(folder / "plan.json", setup)
    print("Trial", folder, flush=True)
    for i, (mode, n, seed) in enumerate(steps, 1):
        path = folder / f"{i}-{mode}"
        collect(path, mode, n, seed)
        record = json.loads((path / "result.json").read_bytes())
        assert (record["profile"], record["blocks"], record["seed"]) == (mode, n, seed)
    assert plan(steps) == setup
    print("Complete", folder, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("series", choices=("pilot", "paired"))
    parser.add_argument("--resume", type=Path)
    args = parser.parse_args()
    run(PILOT if args.series == "pilot" else PAIRS, args.series, args.resume)
