"""No model or guest access. Check the stopped-replay boundary and request lifetime."""

import asyncio
import sys
import threading
from pathlib import Path
from unittest.mock import patch

import numpy as np
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))

import live
import word_replay as words
from listening_room import Room


async def test(target):
    room = Room(target)
    async with TestClient(TestServer(room.application(), host="127.0.0.1")) as client:
        origin = str(client.make_url("/"))[:-1]
        room.authority = origin.split("//")[1]
        pair = np.full((2, words.MIN * 96, 2), 0.1, dtype="<f4")
        pair[1] = -0.25
        data = pair.tobytes()
        calls = []
        entered, finish = threading.Event(), threading.Event()

        def decode(x):
            assert room.busy.locked()
            assert x.tobytes() == data
            calls.append(len(x))
            entered.set()
            assert finish.wait(8)
            return {"room": [], "speech": []}

        async def send(status, body=data, url="/words", **extra):
            headers = {"Origin": origin, "Content-Type": "application/octet-stream",
                       "X-Earshot-Words": "compare", **extra}
            async with client.post(url, data=body, headers={k: v for k, v in headers.items() if v is not None}) as r:
                assert r.status == status, (status, r.status)
                if status == 200:
                    assert r.headers["Cache-Control"] == "no-store"
                    assert await r.json() == {"blocks": words.MIN, "room": [], "speech": []}

        with (
            patch.object(live, "ready") as ready,
            patch.object(words, "available", return_value=True) as present,
            patch.object(words, "decode", side_effect=decode) as helper,
        ):
            async with client.get("/live.html") as page:
                text = await page.text()
                assert ('data-words="1"' in text) is (target is live.Guest.NORMAL)
            if target is live.Guest.ARM:
                await send(405)
                assert not helper.called and not ready.called
                return
            await send(403, Origin="http://other.invalid")
            await send(403, Host="untrusted.invalid")
            await send(403, Origin=None)
            await send(403, **{"X-Earshot-Words": None})
            await send(403, **{"X-Earshot-Words": "no"})
            await send(415, **{"Content-Type": "text/plain"})
            await send(415, **{"Content-Encoding": "identity"})
            await send(404, url="/words?name=example")
            for short in (b"", data[:-1], data[:-words.PAIR], bytes((words.MAX+1)*words.PAIR)):
                await send(400, short)
            for v in (np.nan, np.inf, -np.inf, 1.01, -1.01):
                bad = pair.copy()
                bad[-1, -1, -1] = v
                await send(400, bad.tobytes())
            room.sharing = object()
            try:
                await send(409)
            finally:
                room.sharing = None
            present.return_value = False
            await send(503)
            async with client.get("/live.html") as page:
                assert 'data-words="1"' not in await page.text()
            present.return_value = True
            assert not ready.called and not helper.called
            task = asyncio.create_task(send(200))
            try:
                assert await asyncio.to_thread(entered.wait, 5)
                assert room.busy.locked()
                await send(409)
            finally:
                finish.set()
                await task
            assert calls == [2] and not room.busy.locked()
            helper.side_effect = ValueError("incomplete")
            await send(503)
            assert not room.busy.locked()
            print("PASS origin, host, explicit action, stopped stereo framing, range, pairing, exclusivity and unavailable model")


if __name__ == "__main__":
    asyncio.run(test(live.Guest.ARM))
    asyncio.run(test(live.Guest.NORMAL))
