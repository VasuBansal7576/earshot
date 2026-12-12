"""One disposable, paced appliance boot per clock condition. Never signals the developer VM."""

import argparse
import gzip
import json
import os
import platform
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import traceback
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from audio.backend import Monitor
from build_record import RECORD, check, sha, verify_guest
from cold_boot import EXE, ROOT, SSH, VM, stats
from delivery import host_delivery, late_intervals, percentiles
from fault_session import FaultSession
from low_delay import audio_network
from source_trace import current
from verify_endurance import audit_pcm, verified_trials

EXPERIMENT = ROOT / "infra/hvf"
LOCAL = EXPERIMENT / "out/qemu-system-aarch64"
PROFILES = {
    "A": (EXE, 250, False),
    "B": (EXE, 1000, False),
    "C": (LOCAL, 160, False),
    "D": (LOCAL, 160, True),
}
# Balanced crossover. Each condition occurs once in every ordinal position.
ORDER = ("ABDC", "BCAD", "CDBA", "DACB")
NETWORK = "user,id=net0,restrict=on,hostfwd=tcp:127.0.0.1:2233-:22,hostfwd=tcp:127.0.0.1:7100-:7000,hostfwd=tcp:127.0.0.1:7101-:7001"
SOURCE = ROOT / "world/out/talk_with_friend/mix_binaural.wav"


def save(path, data):
    staged = path.with_suffix(".tmp")
    staged.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    staged.replace(path)


def remote(script):
    return subprocess.check_output(SSH + ["cd /data/earshot && { " + script + "; }"], timeout=50)


def ready(child):
    time.sleep(5)
    for attempt in range(80):
        if child.poll() is not None:
            raise RuntimeError("Test guest exited during boot. See emulator.log")
        try:
            row = stats()
            if (
                not row["streaming"]
                and row["ai_ready_pid"] == row["ai_pid"] > 1
                and row["small_pid"] == row["small_ready_pid"] > 1
                and row["engine"] == "onnxruntime"
            ):
                assert row["source_blocks"] == 0 and row["high_res_timer"] and row["action_serial"] == 0
                return
        except (OSError, ValueError):
            pass
        time.sleep(0.25)
    raise TimeoutError("Cannot verify both inference workers")


@contextmanager
def isolated(path, profile):
    manifest = json.loads(RECORD.read_text())
    binary, spin, request = PROFILES[profile]
    if binary == LOCAL:
        subprocess.run(["shasum", "-a", "256", "-c", "out/receipt.sha256"], cwd=EXPERIMENT, check=True)
        subprocess.run(["codesign", "--verify", binary], check=True)
    if (
        not __debug__
        or SSH[2] != "2233"
        or check()
        or sha((VM / "ifs.bin").read_bytes()) != manifest["appliance_ifs"]
    ):
        raise RuntimeError("Use the verified build and appliance with checks enabled")
    disk = VM / "disk-qemu"
    if any(
        str(disk) in line and "qemu-system-aarch64" in line
        for line in subprocess.check_output(["ps", "-axo", "command="], text=True).splitlines()
    ):
        raise RuntimeError("Stop the appliance before taking a private copy")
    for port in (2233, 7100, 7101):
        with socket.socket() as sock:
            # Do not confuse a previous boot's closed connection in TIME_WAIT
            # with a listening server. An existing listener must still fail.
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("127.0.0.1", port))
            sock.listen(1)
    with tempfile.TemporaryDirectory(prefix="es-clock-", dir="/tmp") as name:
        temp = Path(name)
        clone = temp / "private.raw"
        shutil.copyfile(disk, clone)
        assert not clone.samefile(disk) and clone.stat().st_size == disk.stat().st_size
        qmp = temp / "qmp"
        cmd = [
            binary,
            "-M",
            "virt,gic-version=3",
            "-accel",
            "hvf,kernel-irqchip=off",
            "-cpu",
            "host",
            "-smp",
            "4",
            "-m",
            "2G",
            "-display",
            "none",
            "-no-reboot",
            "-qmp",
            f"unix:{qmp},server=on,wait=off",
            "-serial",
            f"file:{path}/console.log",
            "-kernel",
            VM / "ifs.bin",
            "-drive",
            f"file={clone},format=raw,if=none,id=drv0",
            "-device",
            "virtio-blk-device,drive=drv0",
            "-netdev",
            NETWORK,
            "-device",
            "virtio-net-device,netdev=net0",
            "-object",
            "rng-random,filename=/dev/urandom,id=rng0",
            "-device",
            "virtio-rng-device,rng=rng0",
        ]
        env = {k: v for k, v in os.environ.items() if not k.startswith("QEMU_HVF_")}
        env.update(QEMU_HVF_LATENCY_QOS="1", QEMU_HVF_VCPU_QOS="1", QEMU_HVF_WFI_SPIN_US=str(spin))
        if request:
            env["QEMU_HVF_EARSHOT_AUDIO"] = "1"
        start = time.monotonic()
        with (path / "emulator.log").open("wb") as log:
            child = subprocess.Popen(
                cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env, start_new_session=True
            )
        monitor = None
        try:
            monitor = Monitor(qmp, child)
            ready(child)
            uname = verify_guest(SSH, manifest["deployed"])
            time.sleep(max(0, 16 - (time.monotonic() - start)))
            assert child.poll() is None
            yield {
                "profile": profile,
                "stock": binary == EXE,
                "spin_us": spin,
                "requested": request,
                "emulator_sha256": sha(binary.read_bytes()),
                "build_sha256": sha(RECORD.read_bytes()),
                "verified_files": len(manifest["deployed"]),
                "guest": uname,
                "pid": child.pid,
            }
        finally:
            if monitor:
                try:
                    monitor.send("quit")
                except (OSError, ValueError, RuntimeError):
                    pass
                monitor.close()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.terminate()
                try:
                    child.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


def cpu_seconds(pid):
    # Cumulative CPU of this emulator process only. Includes all vCPUs.
    value = subprocess.check_output(["ps", "-p", str(pid), "-o", "time="], text=True)
    fields = value.strip().split(":")
    return sum(float(v) * 60**i for i, v in enumerate(reversed(fields)))


def capture(path, identity, n, seed):
    assert n in (5000, 20000)
    control = FaultSession(7101)
    before = stats()
    assert not before["streaming"] and before["source_blocks"] == 0
    save(path / "before.json", before)
    rng = random.Random(seed)
    # One signal per 500-block band. Compare the same scheduled positions in a row.
    schedule = [250 + 500 * i + rng.randrange(-100, 101) for i in range(n // 500)]
    save(path / "positions.json", schedule)
    events = []
    start = cpu_seconds(identity["pid"])
    with (path / "bridge.log").open("w") as log:
        stream = subprocess.Popen(
            [
                sys.executable,
                ROOT / "bridge/earshot_world.py",
                "--port",
                "7100",
                "--no-play",
                "--in-flight",
                "4",
                "--seconds",
                str(n * 6 // 1000),
                "--capture",
                path,
            ],
            stdout=log,
            stderr=log,
        )
        try:
            limit = time.monotonic() + n * 0.006 + 45
            with (path / "events.jsonl").open("x") as sink:
                for i, target in enumerate(schedule):
                    while True:
                        if stream.poll() is not None or time.monotonic() > limit:
                            raise RuntimeError("Capture ended before the scheduled faults")
                        st = stats()
                        delta = target - st["source_blocks"]
                        if delta <= 0:
                            break
                        time.sleep(min(0.5, max(0.005, (delta - 3) * 0.006)))
                    event = control.request("kill", 0, st)
                    event.update(i=i, scheduled=target, observed=st["source_blocks"])
                    events.append(event)
                    print(json.dumps(event), file=sink, flush=True)
            if stream.wait(timeout=20):
                raise RuntimeError("Bridge capture failed")
        finally:
            control.close()
            if stream.poll() is None:
                stream.terminate()
                stream.wait()
    cpu = cpu_seconds(identity["pid"]) - start
    time.sleep(0.35)
    after = stats()
    save(path / "after.json", after)
    assert not after["streaming"]
    width = after["blocks"] - before["blocks"]
    assert n <= width < 2 * n
    # Rotation may straddle a measurement. Do not include earlier generations.
    data = gzip.decompress(
        remote(
            f"(if test -s trace.jsonl.previous; then tail -n {width} trace.jsonl.previous; fi; "
            f"tail -n {width} trace.jsonl) | gzip -1c"
        )
    )
    rows = current([json.loads(s) for s in data.splitlines()])[-width:]
    assert [r["id"] for r in rows] == list(range(before["blocks"] + 1, after["blocks"] + 1))
    (path / "trace.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    raw = remote("cat logs/earshot-chaos.log")
    (path / "actions.log").write_bytes(raw)
    signals = [json.loads(r) for r in raw.splitlines() if r.startswith(b"{")]
    valid = list(verified_trials(events, signals))
    if len(valid) != len(schedule) or len({r["pid"] for r in valid}) != len(valid):
        raise RuntimeError("A signal or replacement was not confirmed")
    return dict(cpu_seconds=round(cpu, 3), blocks=n, seed=seed, **identity)


def summarize(path, record):
    read = lambda name: json.loads((path / name).read_text())
    rows = [json.loads(r) for r in (path / "trace.jsonl").read_text().splitlines()]
    events = [json.loads(r) for r in (path / "events.jsonl").read_text().splitlines()]
    before, after, bridge = map(read, ["before.json", "after.json", "summary.json"])
    n = record["blocks"]
    assert bridge["sent"] == bridge["received"] == n and not bridge["seq_errors"]
    raw = audit_pcm(path, SOURCE, n)
    host = host_delivery(path / "timing.csv", n)
    counters = {
        k: after[k] - before[k]
        for k in (
            "source_blocks",
            "intervals_over_12ms",
            "trace_lost",
            "tx_drops",
            "blocked_ticks",
            "invalid_input",
            "safety_missing",
            "silent_blocks",
            "restarts",
        )
    }
    assert counters["source_blocks"] == n and counters["trace_lost"] == 0
    col = lambda key: np.asarray([r[key] for r in rows])
    stamps, arrival, monitor, steps, seq = map(
        col, ["finish_ns", "arrival_ns", "safety_ready_ns", "ladder", "seq"]
    )
    held = col("host_repeat").astype(bool)
    assert np.array_equal(seq[~held], np.arange(n)) and len(set(col("session"))) == 1
    delta = np.diff(stamps)
    counts = int((delta > 12000000).sum())
    assert np.all(delta > 0) and counts == counters["intervals_over_12ms"]
    late = late_intervals(arrival, stamps, held, steps, monitor, 1000 * (6 - col("slack_ms")), seq)
    assert len(late) == counts
    delay = monitor[~held] - arrival[~held]
    mask = monitor[~held] > 0
    kills = []
    for event in events:
        stamp = event["guest_ns"]
        a = max(0, int(stamps.searchsorted(stamp)) - 1)
        b = min(len(delta), int(stamps.searchsorted(stamp + 500000000)))
        assert a < b and stamps[0] < stamp < stamps[-1]
        kills.append(
            {
                "start": a,
                "end": b,
                "stamp_ns": stamp,
                "max_ms": float(delta[a:b].max() / 1e6),
                "scheduled": event["scheduled"],
                "observed": event["observed"],
                "old": event["pid"],
                "new": event["after"],
            }
        )
    log = (path / "emulator.log").read_text(errors="replace")
    readings = [int(s) for s in re.findall(r"Earshot vCPU0 observed=(\d)", log)]
    request = re.search(r"Earshot vCPU0 request=(\d+)", log)
    states = [line for line in log.splitlines() if line.startswith("Earshot vCPU0")]
    return dict(
        **record,
        first_ns=int(stamps[0]),
        pcm=raw,
        host=host,
        counters=counters,
        late=late,
        kills=kills,
        ticks=len(rows),
        held_ticks=int(held.sum()),
        over_12ms=counts,
        kill_windows_over_12ms=sum(r["max_ms"] > 12 for r in kills),
        interval_ms=percentiles(delta),
        abs_jitter_ms=percentiles(abs(delta - 6000000)),
        safety_ms=percentiles(delay[mask]),
        safety_without_stamp=int((~mask).sum()),
        ladders=dict(zip(("RAW", "SMALL", "BIG"), np.bincount(steps[~held], minlength=3).tolist())),
        policy_log=states,
        policy_rc=int(request[1]) if request else None,
        readbacks=readings,
        cpu_cores=record["cpu_seconds"] / host["sent_first_to_last_return_s"],
        files={
            name: sha((path / name).read_bytes())
            for name in ("trace.jsonl", "events.jsonl", "actions.log", "before.json", "after.json")
        },
    )


def setup(order, blocks):
    paths = [
        Path(__file__).resolve(),
        EXPERIMENT / "README.md",
        RECORD,
        SOURCE,
        VM / "ifs.bin",
        LOCAL,
        EXE,
        EXPERIMENT / "out/receipt.sha256",
    ]
    return {
        "order": list(order),
        "blocks": blocks,
        "os": platform.mac_ver()[0],
        "model": subprocess.check_output(["sysctl", "-n", "hw.model"], text=True).strip(),
        "cpu": subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip(),
        "files": {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in paths},
    }


def once(path, profile, blocks, seed):
    if path.is_dir() and (path / "result.json").is_file():
        r = json.loads((path / "result.json").read_text())
        if not (r["profile"] == profile and r["seed"] == seed and r["blocks"] == blocks):
            raise ValueError("Conflicting completed attempt")
        return r
    if path.exists():
        # A recording with a completed capture can be analyzed again. Never
        # replace it with a new boot just because reporting was interrupted.
        if (path / "identity.json").is_file():
            rec = json.loads((path / "identity.json").read_text())
        else:
            raise RuntimeError("Incomplete earlier capture")
    else:
        path.mkdir()
        print(datetime.now(UTC).isoformat(), path.name, flush=True)
        with isolated(path, profile) as identity, audio_network(appliance=True):
            rec = capture(path, identity, blocks, seed)
        save(path / "identity.json", rec)
    r = summarize(path, rec)
    save(path / "result.json", r)
    return r


def run(folder, order, blocks, resume=False):
    plan = setup(order, blocks)
    if resume:
        if json.loads((folder / "setup.json").read_text()) != plan:
            raise RuntimeError("Cannot resume under changed conditions")
    else:
        folder.mkdir(exist_ok=False, parents=True)
        save(folder / "setup.json", plan)
    rows = []
    failures = []
    for j, line in enumerate(order):
        for i, profile in enumerate(line):
            slot = f"{j + 1}-{i + 1}-{profile}"
            for attempt in (1, 2):
                path = folder / (slot if attempt == 1 else slot + "-second")
                try:
                    r = once(path, profile, blocks, 77021 + j)
                except (
                    OSError,
                    RuntimeError,
                    AssertionError,
                    ValueError,
                    subprocess.SubprocessError,
                ) as exc:
                    # Post-capture reporting errors stop the run for diagnosis.
                    # They cannot authorize discarding a completed recording.
                    if (path / "identity.json").exists() or not path.is_dir():
                        raise
                    error = path / "failure.json"
                    if not error.exists():
                        save(
                            error,
                            {
                                "attempt": path.name,
                                "reason": type(exc).__name__,
                                "message": str(exc)[:300],
                                "utc": datetime.now(UTC).isoformat(),
                            },
                        )
                    failures.append(json.loads(error.read_text()))
                    save(folder / "failures.json", failures)
                    traceback.print_exc()
                    if attempt == 2:
                        raise
                    continue
                rows.append(dict(attempt=path.name, **r))
                save(folder / "series.json", rows)
                print(
                    "Intervals",
                    r["interval_ms"],
                    "over 12",
                    r["over_12ms"],
                    "kill windows",
                    r["kill_windows_over_12ms"],
                    "held",
                    r["held_ticks"],
                    "CPUs",
                    round(r["cpu_cores"], 2),
                    "policy",
                    r["readbacks"],
                    flush=True,
                )
                break


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    opt = p.add_mutually_exclusive_group()
    opt.add_argument("--smoke", choices=PROFILES)
    opt.add_argument("--resume", type=Path)
    a = p.parse_args()
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")
    collection = ROOT / "bridge/out/schedule"
    dest = a.resume.resolve() if a.resume else collection / stamp
    if dest.parent != collection.resolve():
        raise SystemExit("Use an existing local series directory")
    print(dest, flush=True)
    run(dest, [a.smoke] if a.smoke else ORDER, 5000 if a.smoke else 20000, bool(a.resume))
