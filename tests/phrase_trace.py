"""Host-only, no listening hardware. Try interrupted and mismatched guest logs."""

import asyncio
import json
import struct
import sys
from pathlib import Path
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import TestClient, TestServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bridge"))
import live
import phrase_trace as pt
from listening_room import Room


def refuse(call, *args):
    try:
        call(*args)
    except (KeyError, IndexError, OverflowError, TypeError, ValueError):
        return
    raise AssertionError("Mismatched take accepted")


def f32(number):
    return struct.unpack("<f", struct.pack("<f", number))[0]


def sample(count=1444, extra=4):
    config = {
        "engine": "onnxruntime",
        "streaming": 0,
        "blocks": 130,
        "tx_drops": 2,
        "trace_lost": 1,
        "source_sessions": 7,
        "host_repeats": 2,
        "source_blocks": 128,
        "action_serial": 2,
    }
    take = pt.Take(config, "talk_with_friend", False)
    ticks = []
    repeats = 0
    for seq in range(count + extra):
        peak = f32((seq % 441) / 1000)
        if seq < count:
            take.append(seq, peak)
        number = config["blocks"] + len(ticks) + 1
        block = {
            "id": number,
            "session": 11,
            "seq": seq,
            "ladder": 1 if seq < 9 else 2,
            "safety": 6 if seq == 55 else 0,
            "finish_ns": number * 6000000,
            "host_repeat": 0,
            "peak": round(peak, 10),
        }
        ticks.append(block)
        if seq % 82 == 0:
            repeats += 1
            ticks.append(
                dict(block, id=number + 1, host_repeat=1, peak=0.34, finish_ns=(number + 1) * 6000000)
            )
    after = dict(
        config,
        blocks=config["blocks"] + len(ticks),
        source_sessions=8,
        source_blocks=config["source_blocks"] + count + extra,
        host_repeats=2 + repeats,
        action_serial=3,
        action=2,
        action_pid=1304,
        action_rc=0,
        resume_rc=0,
        action_ns=ticks[-73]["finish_ns"] - 500,
        resume_ns=ticks[-15]["finish_ns"],
    )
    return take, after, ticks


def serialize(ticks):
    return [json.dumps(item).encode() for item in ticks]


def controls():
    start = dict(ai_pid=107, ai_ready_pid=107, action_serial=6, restarts=2)
    end = dict(ai_pid=321, ai_ready_pid=321, action_serial=7, action_pid=107, action_ns=400, restarts=3)
    killed = {"kind": "kill", "ns": 250}
    assert pt.replacement(start, end, end, killed) == {"serial": 7, "old": 107, "new": 321}
    assert pt.replacement(start, end, end, None) is None
    assert pt.replacement(start, end, end, dict(killed, kind="pause")) is None
    for field in end:
        newer = dict(end, **{field: end[field] + 1})
        assert pt.replacement(start, end, newer, killed) is None
        if field != "action_ns":
            assert pt.replacement(start, newer, newer, killed) is None
    old = dict(end, ai_pid=107, ai_ready_pid=107)
    assert pt.replacement(start, old, old, killed) is None
    assert pt.command(False)[pt.command(False).index("-p") + 1] == "2222"
    assert pt.command(True)[pt.command(True).index("-p") + 1] == "2233"
    refuse(pt.command, "2222")
    for size in (80, 200, 1333, 1334, 1444, 2449):
        take, after, ticks = sample(size + 3)
        for text in (
            "inspect",
            "inspect 0",
            "inspect 0040",
            "inspect 79",
            "inspect 87\n",
            "inspect 40.0",
            "inspect 9a",
            "inspect 1000000000",
            "inspect -1",
            f"inspect {size + 4}",
        ):
            refuse(take.stop, text)
        take.stop(f"inspect {size}")
        refuse(take.stop, f"inspect {size}")
        rows = serialize(ticks)[-pt.TAIL :]
        review = take.parse(after, [b"old rotation", *rows])
        assert review["first"] == max(size - 1333, 0)
        assert review["blocks"] == min(size, 1333)
        assert len(review["ticks"]) > review["blocks"]
        assert review["ticks"][0][:2] == [0, 0]
        assert (
            review["event"]["kind"] == "pause" and review["event"]["resume_ns"] > review["event"]["ns"]
        )
        assert "Regents" in review["notices"] and "LibriSpeech" in review["notices"]
        assert len(take.peaks) <= pt.CAPACITY + pt.LAG
        no_event = take.parse(dict(after, action=1, action_ns=ticks[-1]["finish_ns"]), rows)
        assert no_event["event"] is None
        killed = take.parse(dict(after, action=1), rows)
        assert killed["event"].keys() == {"ns", "kind"} and killed["event"]["kind"] == "kill"
    for key in ("source_sessions", "tx_drops", "trace_lost", "streaming", "blocks", "engine"):
        refuse(take.parse, dict(after, **{key: 9999}), rows)
    for change in (
        {"session": 9},
        {"seq": 3},
        {"id": 2},
        {"host_repeat": 1},
        {"safety": 8},
        {"finish_ns": 6},
        {"peak": float("nan")},
        {"peak": 0.84},
        {"peak": 0.00002},
        {"ladder": -1},
        {"safety": False},
    ):
        bad = rows.copy()
        bad[-20] = json.dumps(dict(json.loads(bad[-20]), **change)).encode()
        refuse(take.parse, after, bad)
    for bad in [
        rows[-1200:],
        rows[:-5],
        rows[:-22] + rows[-21:],
        rows + [rows[-1]],
        rows + rows + rows,
        rows[:-9] + [b"{}"] + rows[-8:],
    ]:
        refuse(take.parse, after, bad)
    stale, _, _ = sample(400)
    refuse(stale.stop, "inspect 100")
    print("PASS exact peaks, held ticks, lag, missing records, old rotations and action timing.")


async def routes():
    room = Room()
    async with TestClient(TestServer(room.application())) as client:
        room.authority = f"{client.host}:{client.port}"
        origin = "http://" + room.authority
        for s in (
            "readers",
            "recording",
            "microphone",
            *live.MEETING,
            *live.spatial.DEMOS,
            "cafe&forward=1",
            "kitchen&forward=speech",
            "cafe&take=1",
        ):
            assert (
                await client.get("/listen?take=1&source=" + s, headers={"Origin": origin})
            ).status == 400
        assert (
            await client.get("/listen?source=cafe&take=1", headers={"Origin": "https://example.org"})
        ).status == 403
        example, after, ticks = sample(143)
        started = asyncio.Event()
        ended = asyncio.Event()

        async def playback(self, ws):
            try:
                assert self.take.before == example.before and self.take.source == "cafe"
                for k, peak in enumerate(example.peaks):
                    self.take.append(k, peak)
                await ws.send_json({"listening": True})
                started.set()
                await asyncio.Future()
            finally:
                ended.set()

        async def tail(arm):
            assert started.is_set() and ended.is_set() and room.busy.locked() and not arm
            return serialize(ticks)

        with (
            patch.object(pt, "available", return_value=True),
            patch.object(pt, "tail", side_effect=tail) as logs,
            patch.object(live.Stream, "playback", playback),
            patch.object(
                live.Stream,
                "__init__",
                lambda s, *args: s.__dict__.update(
                    source="cafe", target=live.Guest.NORMAL, readers=None
                ),
            ),
            patch.object(live, "ready", AsyncMock(return_value=example.before)),
            patch.object(live, "guest_stats", AsyncMock(return_value=after)),
        ):
            for cmd in ("inspect 1000", "stop", "inspect 143"):
                async with client.ws_connect("/listen?source=cafe&take=1", origin=origin) as ws:
                    assert await ws.receive_json() == {"listening": True}
                    await ws.send_str(cmd)
                    payload = await ws.receive_json(timeout=3)
                    if cmd == "inspect 143":
                        assert payload["take"]["blocks"] == 143
                        assert payload["replacement"] is None
                    else:
                        assert "error" in payload
                await asyncio.wait_for(room.busy.acquire(), 1)
                room.busy.release()
            logs.assert_awaited_once_with(False)
    print("PASS same socket, origin, source scope and only after stream closure.")


if __name__ == "__main__":
    controls()
    asyncio.run(routes())
