"""Run only on a prepared single Mac. A new disk clone, one stream, four muted monitors."""

import argparse
import asyncio
import json
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime

import plan as p
from aiohttp import web

sys.path.insert(0, str(p.NATIVE))
import session
from complete_trials import finish
from endurance import stats, wait_for
from fault_session import FaultSession


def requests(child, folder, size):
    deadline = time.monotonic() + 75
    while not (folder / "started").exists():
        if child.poll() is not None or time.monotonic() > deadline:
            raise RuntimeError("No browser stream")
        time.sleep(0.02)
    base = time.monotonic()
    control = FaultSession(7101)
    attempts = []
    info = stats()
    assert info["streaming"] and info["engine"] == "neon-speech"
    try:
        due = base + 3
        with (folder / "requests.jsonl").open("x") as f:
            for index, (action, pause, gap) in enumerate(p.schedule(size)):
                due += gap
                wait_for(child, due)
                previous = stats()
                stop = time.monotonic() + 12
                while (
                    previous["ai_pid"] <= 1 or previous["ai_pid"] != previous["ai_ready_pid"]
                ) and time.monotonic() < stop:
                    time.sleep(0.1)
                    previous = stats()
                assert previous["streaming"] and previous["engine"] == "neon-speech"
                started = time.monotonic()
                if previous["ai_pid"] <= 1 or previous["ai_pid"] != previous["ai_ready_pid"]:
                    row = {
                        "action": action,
                        "error": "worker unavailable",
                        "requested_s": pause,
                        "rc": 125,
                    }
                else:
                    row = control.request(action, pause, previous)
                row.update(i=index, host_s=started - base)
                print(json.dumps(row), file=f, flush=True)
                attempts.append(row)
                due += pause
                if index % 50 == 0:
                    print(
                        index,
                        previous["source_blocks"],
                        "source blocks",
                        previous["intervals_over_12ms"],
                        "long guest intervals",
                        flush=True,
                    )
        finish(folder, attempts, stats, control, child, base)
        if child.wait(timeout=180 if size == p.SAMPLE else 1600):
            raise RuntimeError("Browser recording incomplete")
    finally:
        control.close()


async def record(folder, size):
    room = session.room.Room(session.live.Guest.ARM)
    runner = web.AppRunner(room.application(), access_log=None, shutdown_timeout=3)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        room.authority = "127.0.0.1:" + str(runner.addresses[0][1])
        origin = f"http://{room.authority}/"
        child = await asyncio.to_thread(
            subprocess.Popen, ["node", p.HERE / "listener.cjs", origin, folder, str(size)], cwd=p.ROOT
        )
        try:
            await asyncio.to_thread(requests, child, folder, size)
        finally:
            if child.poll() is None:
                child.terminate()
                await asyncio.to_thread(child.wait, timeout=15)
    finally:
        await runner.cleanup()


def execute(size):
    tag = "smoke" if size == p.SAMPLE else "full"
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ") + "-" + tag
    folder = p.BASE / stamp
    folder.mkdir(parents=True)
    print("Long browser trial", folder, flush=True)
    p.put(folder / "inputs.json", p.identity())
    try:
        with session.appliance() as identity:
            before = stats()
            assert before["engine"] == "neon-speech"
            assert not before["streaming"] and not before["tracks"] and not before["horn"]
            assert before["preset"] == "cafe" and before["profile"] == "normal"
            assert before["action_serial"] == before["source_blocks"] == 0
            p.put(folder / "start.json", {"count": size, "identity": identity, "stats": before})
            try:
                asyncio.run(record(folder, size))
            finally:
                for _ in range(20):
                    after = stats()
                    if not after["streaming"]:
                        break
                    time.sleep(0.1)
                signals = session.m.remote("cat logs/earshot-chaos.log")
                (folder / "signals.log").write_bytes(signals)
                p.put(folder / "finish.json", after)
            expected = p.read(session.m.RECORD)["deployed"] | identity["files"]
            assert session.m.verify_guest(session.m.SSH, expected) == identity["boot"]["guest"]
        assert p.read(folder / "inputs.json") == p.identity()
        p.put(folder / "closed.json", {"size": size, "verified": True})
    except BaseException as error:
        p.put(folder / "interrupted.json", {"type": type(error).__name__, "reason": str(error)[:300]})
        raise
    subprocess.run(
        [sys.executable, p.HERE / "verify.py", "--trial", folder.name], check=True, cwd=p.ROOT
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    stage = parser.add_mutually_exclusive_group(required=True)
    stage.add_argument("--smoke", action="store_true")
    stage.add_argument("--full", action="store_true")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run with assertions enabled.")
    signal.signal(signal.SIGTERM, session.interrupted)
    execute(p.FULL if args.full else p.SAMPLE)
