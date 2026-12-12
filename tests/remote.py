"""Use a loopback phone relay. --comparison also tries and restores the Fit switches."""

import argparse
import asyncio
import socket
import sys
from pathlib import Path

import aiohttp

ROOT = Path(__file__).resolve().parents[1]


async def stream(client, path, authority):
    async with client.ws_connect(path, origin=authority, timeout=4) as sock:
        one = await sock.receive_json(timeout=3)
        two = await sock.receive_json(timeout=3)
        for data in one, two:
            assert data["t"] == "stats"
            assert data["engine"] == "onnxruntime"
            assert len(data["meter"]) == 20
        return one["ai_pid"]


async def comparison(client, path, authority):
    sys.path.insert(0, str(ROOT / "bridge"))
    import comparison as monitor
    import numpy as np

    player = monitor.Comparison("cafe")
    block = np.empty((192, 2), np.float32)
    async with client.ws_connect(path, origin=authority, timeout=4) as sock:
        before = await sock.receive_json(timeout=3)
        if before["streaming"]:
            raise RuntimeError("Wait for the development guest to be idle")
        initial = before["empathy"]
        assert initial in monitor.MODES

        async def select(mode):
            await sock.send_json({"t": "empathy", "mode": mode})
            for _ in range(30):
                state = await sock.receive_json(timeout=2)
                if state.get("empathy") == mode:
                    break
            else:
                raise AssertionError("No QNX confirmation for " + mode)
            await asyncio.to_thread(player.sync)
            assert monitor.MODES[player.mode] == mode
            for key in ("g_voice_db", "g_rest_db", "profile", "preset", "tracks", "gains"):
                assert state[key] == before[key]
            player.render(block)
            start = player.pos
            player.render(block)
            np.testing.assert_array_equal(block, player.x[player.mode, start : player.pos])

        try:
            for mode in monitor.MODES:
                await select(mode)
        finally:
            await select(initial)
    print("PASS three Fit switches on the QNX relay, aligned muted output and unchanged live gains")


async def run(try_comparison=False):
    host = "127.0.0.1"
    with socket.socket() as listener:
        listener.bind((host, 0))
        port = str(listener.getsockname()[1])
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        ROOT / "bridge/phone.py",
        "--host",
        host,
        "--port",
        port,
        stdout=asyncio.subprocess.PIPE,
    )
    try:
        path = (await asyncio.wait_for(proc.stdout.readline(), 10)).decode().strip()
        direct = "http://127.0.0.1:7001"
        relay = f"http://{host}:{port}"
        assert path.startswith(relay + "/") and path.endswith("/")
        async with aiohttp.ClientSession() as client:
            async with client.get(path) as page:
                assert page.status == 200 and "QNX live" in await page.text()
                assert page.headers["Referrer-Policy"] == "no-referrer"
            async with client.get(relay + "/") as page:
                assert page.status == 404
            assert await stream(client, direct + "/ws", direct) == await stream(
                client, path + "ws", relay
            )
            if try_comparison:
                await comparison(client, path + "ws", relay)
            for base in (direct + "/", path):
                try:
                    async with client.ws_connect(base + "ws", origin="http://example.invalid"):
                        raise AssertionError("Origin policy did not reject")
                except aiohttp.WSServerHandshakeError as exc:
                    assert exc.status == 403
    finally:
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()
    print(
        "PASS real guest and phone relay on loopback, same worker, 20 live meters and origin restrictions"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--comparison", action="store_true")
    asyncio.run(run(parser.parse_args().comparison))
