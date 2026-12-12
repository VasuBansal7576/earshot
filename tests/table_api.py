"""Check the local three-view request on loopback, without a microphone, SSH or any guest."""

import asyncio
import hashlib
import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import numpy as np
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import live
import table_guest as t
from listening_room import Room


def data(blocks):
    n = blocks * t.BLOCK
    tracks = np.random.default_rng(413).uniform(-0.44, 0.44, (3, n, 2)).astype("<f4")
    tracks[0, 0, 1] = 0.44
    return tracks


def rejects(fn, exc=ValueError):
    try:
        fn()
    except exc:
        return
    raise AssertionError("Invalid data accepted")


def shape():
    for blocks in (333, 340, 1000):
        expected = data(blocks)
        assert np.array_equal(t.parse(expected.tobytes()), expected)
    for n in (332, 1001):
        rejects(lambda n=n: t.parse(data(n).tobytes()))
    x = data(360)
    raw = x.tobytes()
    for blob in (raw[:-1], raw[96 * 8 :], raw + bytes(4), bytes(len(raw)), (x * 0.5).tobytes()):
        rejects(lambda blob=blob: t.parse(blob))
    for marker in (np.nan, np.inf, -np.inf, 1.01):
        x[2, -1, 0] = marker
        rejects(lambda: t.parse(x.tobytes()))
    for gain in (0, 1, -1, 0.6):
        x = data(334)
        x[1, :, 1] = x[1, :, 0] * gain
        rejects(lambda x=x: t.parse(x.tobytes()))
    x = data(500)
    y = np.ones(500 * 96, dtype="f")
    clock = np.arange(1, 501, dtype=np.uint64)
    with patch.object(t, "helper", return_value=nullcontext("guest")):
        for result in [(y, clock[:-1]), (y[:-1], clock), (y, clock * 0), (y, clock + 2**32)]:
            with patch.object(t, "infer", return_value=result):
                rejects(lambda: t.process(x), RuntimeError)


async def check(target):
    room = Room(target)
    x = data(333)
    raw = x.tobytes()
    calls = []
    async with TestClient(TestServer(room.application(), host="127.0.0.1")) as c:
        origin = str(c.make_url("/"))[:-1]
        room.authority = origin.split("//")[1]

        async def post(
            expect, body=raw, url="/table", sender=origin, mime="application/octet-stream", **headers
        ):
            if sender:
                headers["Origin"] = sender
            headers["Content-Type"] = mime
            async with c.post(url, data=body, headers=headers) as r:
                payload = await r.read()
                assert r.status == expect, (expect, r.status, url)
                if expect == 200:
                    assert r.headers["Cache-Control"] == "no-store"
                    assert r.headers["X-Table-Output"] == hashlib.sha256(payload).hexdigest()
                    assert len(payload) == len(raw) // 2
                    assert r.headers["X-Table-Blocks"] == "999"
                    assert r.headers["X-Table-P99-Ns"] == "330"
                    assert r.headers["X-Table-Max-Ns"] == "333"
                    assert np.array_equal(np.frombuffer(payload, "<f4"), x[:, :, 0].flatten())

        def infer(name, view, *, measure):
            assert name == "test" and measure and room.busy.locked()
            assert np.array_equal(view, x[len(calls)])
            calls.append(len(view))
            return view[:, 0], np.arange(1, len(view) // 96 + 1, dtype=np.uint64)

        with (
            patch.object(live, "ready", return_value={"test": True}) as ready,
            patch.object(t, "helper", return_value=nullcontext("test")) as guest,
        ):
            if target is live.Guest.ARM:
                await post(404)
                assert not guest.called and not ready.called
                return
            await post(415, mime="text/plain")
            await post(403, sender="")
            await post(403, sender="http://localhost")
            await post(400, body=bytes(len(raw)))
            await post(400, body=raw[:-1])
            await post(400, url="/table?source=personal")
            await post(400, **{"Content-Encoding": "identity"})
            async with room.busy:
                await post(409)
            room.sharing = object()
            try:
                await post(409)
            finally:
                room.sharing = None
            assert not guest.called and not ready.called
            with patch.object(t, "infer", side_effect=OSError("Missing binary")):
                await post(503)
            assert not room.busy.locked()
            with patch.object(t, "infer", side_effect=infer):
                await post(200)
            assert len(calls) == 3 and not room.busy.locked()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Enable assertions.")
    shape()
    for target in (live.Guest.NORMAL, live.Guest.ARM):
        asyncio.run(check(target))
    print(
        "PASS local table request, guest selection, origin, contention, dimensions, stereo and verified return framing."
    )
