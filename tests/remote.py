"""Read-only check of the real phone path. Never open a LAN interface here."""
import asyncio
from pathlib import Path
import sys
import socket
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


async def run():
    host = "127.0.0.1"
    with socket.socket() as listener:
        listener.bind((host, 0))
        port = str(listener.getsockname()[1])
    proc = await asyncio.create_subprocess_exec(sys.executable, ROOT/"bridge/phone.py",
        "--host", host, "--port", port, stdout=asyncio.subprocess.PIPE)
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
            assert await stream(client, direct + "/ws", direct) == await stream(client, path + "ws", relay)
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
    print("PASS real guest and phone relay on loopback, same worker, 20 live meters and origin restrictions")


if __name__ == "__main__":
    asyncio.run(run())
