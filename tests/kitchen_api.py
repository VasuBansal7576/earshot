"""Acceptance of a prepared six-second mix. No microphone, guest or SSH required."""

import asyncio
import json
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
from aiohttp import WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import kitchen as k
import live
import phrase_trace
from listening_room import Room

SETTING = {
    "engine": "onnxruntime",
    "preset": "cafe",
    "profile": "normal",
    "g_voice_db": 6,
    "g_rest_db": -20,
    "horn": 0,
    "tracks": 0,
    "stopped_pid": 0,
}
STATE = dict(
    SETTING,
    streaming=0,
    source_sessions=32,
    tx_drops=4,
    trace_lost=0,
    source_blocks=2048,
    blocks=2048,
    host_repeats=0,
    action_serial=7,
)
URL = "/listen?source=recording&take=kitchen"


def invalid(f):
    try:
        f()
    except ValueError:
        return
    raise AssertionError("invalid session accepted")


def checks():
    assert k.settings(SETTING)
    for key in SETTING:
        invalid(lambda key=key: k.Kitchen({**STATE, key: None}))
    done = dict(STATE, source_sessions=33, source_blocks=3048, blocks=3049, host_repeats=1)
    take = k.Log(STATE, k.SCENE, False)
    messages = []
    for i in range(1001):
        p = i - int(i > 800)
        hold = int(i == 801)
        if not hold:
            take.append(p, 0.25)
        messages.append(
            json.dumps(
                {
                    "id": 2049 + i,
                    "session": 33,
                    "seq": p,
                    "ladder": 2,
                    "safety": 0,
                    "finish_ns": 100 + 6000000 * i,
                    "peak": 0.25,
                    "host_repeat": hold,
                }
            ).encode()
        )
    for bad in ("inspect 900", "inspect 999", "inspect 1001", "stop", "inspect 1000\n"):
        invalid(lambda bad=bad: take.stop(bad))
    take.stop("inspect 1000")
    invalid(lambda: take.stop("inspect 1000"))
    result = take.parse(done, messages)
    assert result["scene"] == "kitchen_mix" and result["blocks"] == 1000 and "notices" not in result
    assert len(result["ticks"]) == 1001 and result["ticks"][801][0] == 800
    invalid(lambda: take.parse(dict(done, tracks=1), messages))
    invalid(lambda: take.parse(dict(done, source_sessions=34), messages))
    invalid(lambda: take.parse(done, messages[-995:]))
    invalid(lambda: take.parse(done, [*messages[:-1], messages[-1].replace(b"0.25", b"0.125")]))


async def routes(target):
    room = Room(target)
    async with TestClient(TestServer(room.application(), host="127.0.0.1")) as client:
        origin = str(client.make_url("/"))[:-1]
        room.authority = origin.split("//")[1]

        async def refused(status, path=URL, sender=origin, **kw):
            try:
                async with client.ws_connect(path, origin=sender, **kw):
                    raise AssertionError("unwanted stream")
            except WSServerHandshakeError as e:
                assert e.status == status, (e.status, status)

        data = np.full(1000 * 192, 0.25, dtype="<f4")
        received = []

        async def playback(stream, ws):
            assert stream.room == data.tobytes()
            assert room.busy.locked() and stream.take.source == k.SCENE
            received.append(stream)
            await ws.send_json({"received": True})

        with (
            patch.object(live, "ready", return_value=dict(STATE)) as ready,
            patch.object(phrase_trace, "available", return_value=True) as available,
            patch.object(live.Stream, "playback", playback),
        ):
            if target is live.Guest.ARM:
                await refused(503)
                assert not ready.called
                return
            await refused(403, sender="http://example.invalid")
            await refused(403, headers={"Host": "other.invalid"})
            for bad in (
                "cafe&take=kitchen",
                "recording&take=unknown",
                "microphone&take=kitchen",
                "recording&take=kitchen&forward=1",
                "recording&take=kitchen&take=0",
                "recording&take=kitchen&path=x",
            ):
                await refused(400, "/listen?source=" + bad)
            available.return_value = False
            await refused(503)
            available.return_value = True
            async with room.busy:
                await refused(409)
            assert not ready.called
            ready.return_value["profile"] = "mild"
            await refused(409)
            ready.return_value.update(SETTING)
            for raw in (
                data[:-192].tobytes(),
                data.tobytes() + bytes(768),
                bytes(data.nbytes),
                (data * 2.1).tobytes(),
                (data * np.nan).tobytes(),
            ):
                async with client.ws_connect(URL, origin=origin) as ws:
                    await ws.send_bytes(raw)
                    assert "error" in await ws.receive_json(timeout=2)
                    await ws.receive(timeout=2)
            assert not received
            async with client.ws_connect(URL, origin=origin) as ws:
                await ws.send_bytes(data.tobytes())
                assert (await ws.receive_json(timeout=2))["received"]
                await ws.receive(timeout=2)
            assert len(received) == 1
    assert not room.busy.locked()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions.")
    checks()
    for mode in (live.Guest.NORMAL, live.Guest.ARM):
        asyncio.run(routes(mode))
    print("PASS six-second framing, local session, consent boundaries, preset and trace checks.")
