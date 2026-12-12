"""A private appliance per run. No development endpoint, sound device or user inputs."""

import argparse
import asyncio
import signal
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout, WSMsgType

from sources import ROOT, ALL, PILOT, ORDER, FLAG, k, fingerprint, originals

sys.path[:0] = [str(ROOT / "bridge"), str(ROOT / "models/c_infer/accelerate")]
import live
import phrase_trace
import measure as arm
import endurance_trial as checks

OUT = ROOT / "out/recovery"
BUILD = ROOT / "qnx/build/recovery"
TARGET = live.Guest.ARM
EXTRA = {"earshot-ai-big": "earshot-ai-big", "earshot-supervisor": "earshot-supervisor",
         "lib/libai_context.so": "libai_context.so"}


def stamp():
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")


def save(path, obj):
    k.put(path, k.as_json(obj))


def settings(x):
    assert x["engine"] == "neon-speech" and x["preset"] == "cafe" and x["profile"] == "normal"
    assert not x["tracks"] and not x["horn"] and not x["stopped_pid"]
    assert x["g_voice_db"] == 6 and x["g_rest_db"] == -20
    assert x["ai_pid"] == x["ai_ready_pid"] > 1 and x["small_pid"] == x["small_ready_pid"] > 1


class Finished(Exception):
    pass


class Return:
    def __init__(self, control, audio, tick):
        self.control = control
        self.room = audio
        self.mark = tick
        self.pcm = bytearray()
        self.sent = False
        self.latest = None

    async def watch(self):
        async for msg in self.control:
            if msg.type != WSMsgType.TEXT:
                break
            item = msg.json()
            if item.get("t") == "stats":
                self.latest = item
        raise RuntimeError("Lost control connection during private run")

    async def send_bytes(self, block):
        pos, _ = live.RETURN.unpack_from(block)
        a = pos * live.DATA_SIZE
        b = a + live.DATA_SIZE
        assert a == len(self.pcm) and b <= len(self.room)
        inputs = block[live.RETURN.size:live.RETURN.size + live.DATA_SIZE]
        assert self.room[a:b] == inputs and len(block) == live.RETURN.size + 2 * live.DATA_SIZE
        self.pcm.extend(block[live.RETURN.size + live.DATA_SIZE:])
        if pos + 1 == self.mark:
            assert not self.sent and self.latest and self.latest["streaming"] == 1
            settings(self.latest)
            self.sent = True
            await self.control.send_json({"t": "chaos", "action": "kill_ai"})
        if pos + 1 == 1000:
            raise Finished()


async def run_take(client, mix, tick):
    async def state():
        return await live.guest_stats(client, TARGET)

    before = await live.ready(client, TARGET)
    settings(before)
    shot = phrase_trace.Take(before, "kitchen_mix", True)
    stream = live.Stream("recording", target=TARGET)
    stream.room = mix.tobytes()
    stream.take = shot
    async with client.ws_connect(TARGET.control + "/ws", max_msg_size=8192) as controller:
        sink = Return(controller, stream.room, tick)
        reader, writer = await asyncio.open_connection("127.0.0.1", TARGET.audio)
        listener = asyncio.create_task(sink.watch())
        try:
            await asyncio.wait_for(stream.pump(sink, reader, writer), 23)
        except Finished:
            shot.stop("inspect 1000")
        finally:
            writer.close()
            listener.cancel()
            await asyncio.gather(listener, return_exceptions=True)
            await writer.wait_closed()
        if not listener.cancelled():
            listener.result()
        assert shot.seen == 1000 and sink.sent == bool(tick)
    take = await shot.collect(state)
    take.pop("notices")
    after = await state()
    settings(after)
    assert before["small_pid"] == after["small_pid"]
    assert 0 <= after["action_serial"] - before["action_serial"] <= int(bool(tick))
    fields = ("source_sessions", "action_serial", "ai_pid", "small_pid", "restarts", "blocks",
              "tx_drops", "trace_lost", "invalid_input", "source_blocks", "host_repeats")
    assert before["invalid_input"] == after["invalid_input"]
    return bytes(sink.pcm), dict(take=take, replacement=shot.replacement,
                                 before={f: before[f] for f in fields},
                                 after={f: after[f] for f in fields})


async def record(boot, jobs, pairs, index):
    async with ClientSession(timeout=ClientTimeout(total=10)) as client:
        for number, job in enumerate(jobs, 1):
            key = k.name(*job)
            _, mix = pairs[key]
            path = boot / key
            if (path / "take.json").exists():
                previous = arm.read(path / "take.json")
                assert previous["name"] == key
                assert previous["input"] == k.sha(pairs[key][1].tobytes())
                assert previous["output"] == arm.digest(path / "output.f32")
                continue
            if path.exists():
                assert path.resolve() == path and not (path / "take.json").exists()
                path.rename(boot / ("incomplete-" + key + "-" + stamp()))
            path.mkdir()
            try:
                raw, proof = await run_take(client, mix, job[2])
                k.put(path / "output.f32", raw)
                save(path / "take.json", dict(name=key, input=k.sha(mix.tobytes()),
                                               output=k.sha(raw), **proof))
            except BaseException as exc:
                save(path / "failure.json", {"type": type(exc).__name__})
                raise
            print(index, number, "/", len(jobs), key, "verified replacement",
                  bool(proof["replacement"]), flush=True)


def boot_run(boot, trial, index, enabled, jobs, pairs, native):
    with arm.isolated(trial, "A") as who:
        assert who["stock"] and who["spin_us"] == 250
        assert arm.stats()["blocks"] == 0
        arm.remote("sh stop.sh")
        installed = arm.replace_speech()
        assert installed == native
        flag = trial / "continuation"
        k.put(flag, b"1" if enabled else b"0")
        extra = arm.package({**{key: BUILD / name for key, name in EXTRA.items()}, FLAG: flag})
        installed.update(extra)
        expected = arm.read(arm.RECORD)["deployed"] | installed
        assert arm.verify_guest(arm.SSH, expected) == who["guest"]
        k.put(trial / "boot.log", arm.remote("sh start.sh"))
        arm.remote("echo off >/dev/earshot/tracks && echo cafe >/dev/earshot/preset && echo normal >/dev/earshot/fit")
        with arm.audio_network(appliance=True):
            start = checks.state()
            assert not start["action_serial"] and not start["source_blocks"]
            probes = checks.probes(start)
            before = dict(boot=who, files=installed, probes=probes, enabled=enabled, start=start,
                          first=[k.name(*j) for j in jobs if not (boot / k.name(*j) / "take.json").exists()][0])
            save(trial / "start.json", before)
            t0, u0 = time.monotonic(), arm.cpu_seconds(who["pid"])
            try:
                asyncio.run(record(boot, jobs, pairs, index))
            finally:
                u1, t1 = arm.cpu_seconds(who["pid"]), time.monotonic()
                k.put(trial / "worker.log", arm.remote("cat logs/earshot-supervisor.log"))
                k.put(trial / "backup.log", arm.remote("cat logs/earshot-supervisor-small.log"))
            end = checks.state()
            assert arm.verify_guest(arm.SSH, expected) == who["guest"]
            save(trial / "end.json", dict(end=end, probes=checks.probes(end),
                                          cpu_s=u1-u0, wall_s=t1-t0, files=installed))


def run(kind, resume):
    if (not __debug__ or TARGET.audio != 7100 or arm.SSH[2] != "2233" or live.FILE_WINDOW != 10
            or any(not (BUILD / f).is_file() for f in EXTRA.values())):
        raise ValueError("Expected the private QNX appliance and experimental build.")
    if resume:
        if resume.resolve().parent != OUT or not resume.name.endswith("-" + kind):
            raise ValueError("Choose a local recovery run")
        top = resume.resolve()
    else:
        top = OUT / (stamp() + "-" + kind)
        top.mkdir(parents=True)
    print("Recovery study", top, flush=True)
    native = checks.paired()["files"]
    pairs = originals()
    flags, jobs = ((True,), PILOT) if kind == "pilot" else (ORDER, ALL)
    record_id = dict(kind=kind, sources=fingerprint(), binaries={key: arm.digest(BUILD / file)
                      for key, file in EXTRA.items()}, native=native)
    save(top / "run.json", record_id)
    for i, enabled in enumerate(flags, 1):
        boot = top / str(i)
        boot.mkdir(exist_ok=True)
        if (boot / "complete.json").exists():
            continue
        trial = boot / ("boot-" + stamp())
        trial.mkdir()
        try:
            boot_run(boot, trial, i, enabled, jobs, pairs, native)
        except BaseException as exc:
            save(trial / "interrupted.json", dict(type=type(exc).__name__))
            raise
        save(boot / "complete.json", {"final": trial.name, "feature": enabled})
    assert fingerprint() == record_id["sources"]
    print("All recovery captures complete", top, flush=True)


def interrupted(*_):
    raise KeyboardInterrupt()


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("kind", choices=("pilot", "paired"))
    args.add_argument("--resume", type=Path)
    options = args.parse_args()
    signal.signal(signal.SIGTERM, interrupted)
    run(options.kind, options.resume)
