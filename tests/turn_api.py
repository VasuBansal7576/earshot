"""No guest required. Validate the two stereo segments and the private API's failure paths."""

import asyncio
import struct
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import numpy as np
from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import clips
import follow_clip as follow
import live
from listening_room import Room

R = 16000
A = R * 4
B = R * 6
rng = np.random.default_rng(42)
audio = rng.uniform(-0.28, 0.28, (A + B, 2)).astype("<f4")


def encode(x=audio, n=A):
    return struct.pack("<I", n) + x.astype("<f4").tobytes()


def check_parse():
    controls = [
        b"",
        b"123",
        encode()[:-1],
        encode(n=A + 1),
        encode(n=0),
        encode(n=R * 6),
        encode(audio[: A + 96]),
        encode(np.tile(audio, (2, 1))),
        encode(audio * -20),
    ]
    for region in (slice(None, A), slice(A, None)):
        for gain in (0, 1, -1, 0.8):
            x = audio.copy()
            x[region, 1] = gain * x[region, 0]
            controls.append(encode(x))
    for idx in (0, A - 1, A, len(audio) - 1):
        for value in (np.nan, np.inf, -1.5):
            x = audio.copy()
            x[idx, 0] = value
            controls.append(encode(x))
    for data in controls:
        try:
            follow.parse(data)
        except ValueError:
            continue
        raise AssertionError("Expected invalid stereo data")
    for n in (3 * R, 4 * R, 5 * R):
        x = rng.uniform(-0.3, 0.3, (n + 12 * R, 2)).astype("<f4")
        a, b = follow.parse(encode(x, n))
        assert len(a) == n and np.array_equal(np.vstack((a, b)), x)
    print("PASS", len(controls), "bad stereo inputs, both turn segments checked")


def estimate():
    parts = follow.parse(encode())
    ref = audio[:A].mean(axis=1)
    voice = audio[A:, 0] * 0.7

    with (
        patch.object(follow, "checker", return_value=nullcontext("restricted")),
        patch.object(follow, "check_voice", return_value=((ref, voice), {})) as run,
    ):
        source, estimate = follow.estimate(parts)
        assert run.call_args.args[0] == "restricted"
        assert np.array_equal(run.call_args.args[1], audio[:A])
        assert np.array_equal(run.call_args.args[2], audio[A:])
        x = np.frombuffer(source, "<f4").reshape(-1, 2)
        y = np.frombuffer(estimate, "<f4")
        assert len(x) == len(y) and 0 <= len(x) - A - B < 96 and not len(x) % 96
        assert np.array_equal(x[: A + B], audio) and not np.any(x[A + B :])
        assert (
            not np.any(y[:64])
            and np.array_equal(y[64 : 64 + A], ref)
            and np.array_equal(y[A + 64 :], voice[: len(y) - A - 64])
        )
        for result, expected in [
            (None, clips.Uncertain),
            ((ref, voice[:-1]), ValueError),
            ((ref, voice * 30), ValueError),
            ((ref, np.full(B, np.nan, "<f4")), ValueError),
        ]:
            run.return_value = (result, {})
            try:
                follow.estimate(parts)
            except expected:
                continue
            raise AssertionError("Expected invalid response")
    # Exercise the actual transport parser without network access.
    from direction.talker import guest_voice

    for code, blob, err, typ in [
        (3, b"", b"", RuntimeError),
        (1, b"", guest_voice.HEADER, RuntimeError),
        (0, b"abcd", guest_voice.HEADER, ValueError),
        (3, b"abcd", guest_voice.HEADER, ValueError),
        (0, np.full(A + B, np.nan, "<f4").tobytes(), guest_voice.HEADER, ValueError),
    ]:
        answer = subprocess.CompletedProcess([], code, stdout=blob, stderr=err)
        with patch.object(guest_voice.subprocess, "run", return_value=answer):
            try:
                guest_voice.check_voice("/tmp/earshot-turn-" + "a" * 24, *parts)
            except typ:
                continue
            raise AssertionError("Unexpected native response accepted")
    print("PASS no delay lost at the turn, error and no-match cases")
    return source, estimate


async def application(pair):
    app = Room()
    async with TestClient(TestServer(app.application())) as client:
        app.authority = "127.0.0.1:" + str(client.port)
        headers = {"Origin": "http://" + app.authority, "Content-Type": "application/octet-stream"}
        post = lambda: client.post("/follow", data=encode(), headers=headers)
        assert (await client.post("/follow", data=encode())).status == 403
        assert (await client.post("/follow", data=encode()[:-1], headers=headers)).status == 400
        async with app.busy:
            assert (await post()).status == 409
        with (
            patch.object(live, "ready", return_value={"profile": "normal"}),
            patch.object(follow, "estimate", side_effect=clips.Uncertain) as run,
            patch.object(clips, "render", return_value=(pair[0], 0)) as render,
        ):
            response = await post()
            assert response.status == 422 and response.headers["Cache-Control"] == "no-store"
            render.assert_not_called()
            run.side_effect = RuntimeError("No helper")
            assert (await post()).status == 503
            render.assert_not_called()
            run.side_effect = None
            run.return_value = pair
            response = await post()
            assert response.status == 200 and await response.read() == pair[0]
            assert response.headers["Cache-Control"] == "no-store"
            render.assert_called_once_with(*pair)
    print("PASS loopback, origin, locking, no matches, helper unavailable and aligned return")


if __name__ == "__main__":
    check_parse()
    asyncio.run(application(estimate()))
