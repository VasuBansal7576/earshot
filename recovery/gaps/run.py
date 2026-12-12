"""Repeat the fixed 14 kitchen inputs with and without two denied model updates."""

import argparse
import asyncio
import signal
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sources import ROOT, ORDER, k, originals, fingerprint
from capture import ClientSession, ClientTimeout, run_take, arm, checks, save, stamp, interrupted, live

BUILD = ROOT / "qnx/build/gaps"
OUT = ROOT / "out/gaps"
PUBLIC = ROOT / "docs/evidence/field/gaps"
FLAG = "models/big/gaps"
JOBS = tuple(k.name(i, d, 0) for i, d in [(14, -6), (14, 0), *((i, 0) for i in k.OTHER)])
assert len(JOBS) == 14 and len(set(JOBS)) == 14


def trials(pilot):
    jobs = JOBS[:2] if pilot else JOBS
    return [(name, bool((i+j) % 2)) for i, name in enumerate(jobs) for j in (0, 1)]


def tag(i):
    return f"take-{i + 1:02d}"


def identity():
    return fingerprint() | {
        p.relative_to(ROOT).as_posix(): k.sha(p.read_bytes())
        for p in (HERE / n for n in (
            "PROTOCOL.md", "variant.py", "fill.h", "controls.c", "run.py", "build.sh"
        ))
    }


def setting(enabled, first):
    return bytes((48 + int(enabled), first))


async def record(boot, jobs, pairs, first):
    async with ClientSession(timeout=ClientTimeout(total=10)) as client:
        for i in range(first, len(jobs)):
            name, gap = jobs[i]
            path = boot / tag(i)
            if path.exists():
                assert path.resolve() == path and not (path / "take.json").exists()
                path.rename(boot / ("interrupted-" + tag(i) + "-" + stamp()))
            path.mkdir()
            try:
                mix = pairs[name][1]
                pcm, proof = await run_take(client, mix, 0)
                k.put(path / "output.f32", pcm)
                save(path / "take.json", dict(name=name, input=k.sha(mix.tobytes()),
                                               output=k.sha(pcm), gap=gap, **proof))
            except BaseException as ex:
                save(path / "failure.json", dict(type=type(ex).__name__))
                raise
            print(tag(i), name, "miss" if gap else "continuous", flush=True)


def start(boot, trial, enabled, jobs, pairs, first, native):
    with arm.isolated(trial, "A") as who:
        assert who["stock"] and who["spin_us"] == 250 and arm.stats()["blocks"] == 0
        arm.remote("sh stop.sh")
        installed = arm.replace_speech()
        assert installed == native
        flag = trial / "gaps"
        k.put(flag, setting(enabled, first))
        files = {key: BUILD / "test" for key in ("earshot-ai-big", "earshot-ai-small")}
        installed.update(arm.package(files | {FLAG: flag}))
        expected = arm.read(arm.RECORD)["deployed"] | installed
        assert arm.verify_guest(arm.SSH, expected) == who["guest"]
        k.put(trial / "boot.log", arm.remote("sh start.sh"))
        arm.remote("echo off >/dev/earshot/tracks && echo cafe >/dev/earshot/preset && echo normal >/dev/earshot/fit")
        with arm.audio_network(appliance=True):
            before = checks.state()
            assert not before["action_serial"] and not before["source_blocks"]
            save(trial / "start.json", dict(boot=who, files=installed, probes=checks.probes(before),
                                            enabled=enabled, start=before, first=first))
            t0, u0 = time.monotonic(), arm.cpu_seconds(who["pid"])
            try:
                asyncio.run(record(boot, jobs, pairs, first))
            finally:
                u1, t1 = arm.cpu_seconds(who["pid"]), time.monotonic()
                k.put(trial / "big.log", arm.remote("cat logs/earshot-supervisor.log"))
                k.put(trial / "small.log", arm.remote("cat logs/earshot-supervisor-small.log"))
            end = checks.state()
            assert arm.verify_guest(arm.SSH, expected) == who["guest"]
            save(trial / "end.json", dict(end=end, probes=checks.probes(end),
                                          cpu_s=u1-u0, wall_s=t1-t0, files=installed))


def run(kind, resume):
    if not __debug__ or arm.SSH[2] != "2233" or live.Guest.ARM.audio != 7100 or live.FILE_WINDOW != 10:
        raise RuntimeError("Use the private appliance with assertions enabled.")
    top = OUT / (stamp() + "-" + kind) if resume is None else resume.resolve()
    if top.resolve().parent != OUT or not top.name.endswith("-" + kind):
        raise ValueError("Not a local gap trial")
    top.mkdir(parents=True, exist_ok=bool(resume))
    print("Short gaps", top, flush=True)
    pilot = kind == "pilot"
    params = dict(kind=kind, sources=identity(), native=checks.paired()["files"],
                  binary=arm.digest(BUILD / "test"), clean=arm.digest(BUILD / "fill"))
    save(top / "run.json", params)
    pairs = originals()
    jobs = trials(pilot)
    for index, enabled in enumerate((True,) if pilot else ORDER, 1):
        boot = top / str(index)
        boot.mkdir(exist_ok=True)
        if (boot / "complete.json").is_file():
            continue
        print("Boot", index, "fill" if enabled else "reset", flush=True)
        first = 0
        for i in range(len(jobs)):
            p = boot / tag(i)
            if (p / "take.json").is_file():
                assert first == i and arm.read(p / "take.json")["output"] == arm.digest(p / "output.f32")
                first += 1
        if first == len(jobs):
            raise RuntimeError("Keep the complete recordings and verify the final guest checks manually.")
        trial = boot / ("boot-" + stamp())
        trial.mkdir()
        try:
            start(boot, trial, enabled, jobs, pairs, first, params["native"])
        except BaseException as ex:
            save(trial / "interrupted.json", dict(type=type(ex).__name__))
            raise
        save(boot / "complete.json", dict(final=trial.name, feature=enabled))
    assert identity() == params["sources"]
    print("All short gap captures complete", top, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=("pilot", "paired"))
    parser.add_argument("--resume", type=Path)
    opts = parser.parse_args()
    signal.signal(signal.SIGTERM, interrupted)
    run(opts.kind, opts.resume)
