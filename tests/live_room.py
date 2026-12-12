"""Loopback tests. --guest adds a muted QNX round trip with generated audio."""
import argparse
import asyncio
import io
from pathlib import Path
import struct
import sys
from unittest.mock import patch

from aiohttp import WSMsgType, WSServerHandshakeError
from aiohttp.test_utils import TestClient, TestServer
import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"bridge"))
from listening_room import Room
import clips
import live
from earshot_world import read_loop


def validation():
    for n in (1,7,48,95,96,99,2048):
        sample=np.arange(n*2,dtype='float32').reshape(n,2)/4096
        f=io.BytesIO()
        sf.write(f,sample,16000,format='WAV',subtype='FLOAT')
        f.seek(0)
        counts={'source_loops':0}
        with sf.SoundFile(f) as sound:
            output=np.vstack([read_loop(sound,counts) for _ in range(7)])
        assert np.array_equal(output,sample[np.arange(7*96)%n]) and counts['source_loops']==(7*96-1)//n
    print('Exact 96-frame packets for short files and partial tails.')
    samples = np.full((96 * 250, 2), .02, "<f4")
    for bad in (samples[:1], samples[:96], samples[1:]):
        try:
            clips.parse(bad.tobytes(), False)
        except ValueError:
            continue
        raise AssertionError("incomplete clip")
    raw = samples.tobytes()
    for value in (float("nan"), float("inf"), -1.5):
        samples[200, 0] = value
        try:
            clips.parse(samples.tobytes(), False)
        except ValueError:
            continue
        raise AssertionError("invalid audio accepted")
    ref = np.zeros(32000, "<f4").tobytes()
    both = struct.pack("<III", 24000, 32000, 0) + raw + ref
    assert clips.parse(both, True) == raw
    for invalid in (raw, b"", both[:-1], both + b"\0" * 4):
        try:
            clips.parse(invalid, True)
        except ValueError:
            continue
        raise AssertionError("expected invalid voice request")
    if (live.READER / "focus-a.wav").is_file():
        mixer = live.ReaderMix(live.READER)
        assert not any(mixer.block(0)[:256])
        mixer.selected = "b"
        assert mixer.block(2) != mixer.block(2)
        assert mixer.block(2) == mixer.block(1002)
    print("PASS stereo bounds, voice request lengths and alignment")


async def checks(guest):
    room = Room()
    async with TestClient(TestServer(room.application())) as client:
        room.authority = "127.0.0.1:" + str(client.port)
        origin = "http://" + room.authority
        headers = {"Origin": origin, "Content-Type": "application/octet-stream"}
        for path in ("/", "/studio.html", "/docs/evidence/field/benchmark.json",
                     "/docs/evidence/field/982451/alarm_route.csv", "/listen/room.js"):
            async with client.get(path) as response:
                assert response.status == 200, path
                if path == "/":
                    assert 'data-local="1"' in await response.text()
        for path in ("/.env", "/docs/evidence/", "/listen/", "/infra/state", "/qnx/src/ai.c"):
            assert (await client.get(path)).status == 404
        assert (await client.get("/model/small")).status == 403
        outside = {"X-Earshot-Model":"1"}
        for path in ("/model/big5", "/model/weights", "/model/small/last.pt"):
            assert (await client.get(path, headers=outside)).status == 404
        for name in ("small", "big"):
            file = ROOT / "models/downloads" / name / "checkpoints/last.pt"
            async with client.get("/model/"+name, headers=outside) as r:
                if file.is_file():
                    assert r.status == 200 and await r.read() == file.read_bytes()
                else:
                    assert r.status == 404
        for path in ("/focus", "/process", "/studio", "/delay"):
            assert (await client.post(path, data=b"short")).status == 403
            assert (await client.post(path, data=b"short", headers=headers)).status == 400
        assert (await client.get("/status", headers={"Host": "other.invalid"})).status == 403
        for path in ("/control", "/listen?source=cafe"):
            try:
                await client.ws_connect(path, origin="http://example.invalid")
            except WSServerHandshakeError as exc:
                assert exc.status == 403
            else:
                raise AssertionError("Expected local origin")
        assert (await client.get("/listen?source=unknown", headers=headers)).status == 400
        data = live.read_pcm(ROOT/"site/listen/kitchen.wav", 2).astype("<f4").tobytes()
        async with room.busy:
            assert (await client.post("/process", data=data, headers=headers)).status == 409
            assert (await client.get("/listen?source=cafe", headers=headers)).status == 409
        with patch.object(live, "guest_stats", side_effect=ConnectionRefusedError()):
            assert not (await (await client.get("/status")).json())["available"]
            assert (await client.post("/process", data=data, headers=headers)).status == 503
        print("PASS web files, guest offline and busy states, request validation and origin checks")
        if not guest:
            return
        assert (await (await client.get("/status")).json())["available"]
        async with client.ws_connect("/control", origin=origin) as remote:
            status = await remote.receive_json(timeout=2)
            assert status["t"] == "stats" and status["engine"] == "onnxruntime"
            for source in ("kitchen", "recording", "microphone", "readers", *live.MEETING):
                if source in live.MEETING:
                    room_pcm=live.read_pcm(live.MEETING[source],2).astype('<f4').tobytes()
                async with client.ws_connect("/listen?source=" + source, origin=origin) as ws:
                    if source == "recording":
                        await ws.send_bytes(data)
                    start = await ws.receive_json(timeout=2)
                    assert start["source"] == source and start["frames"] == 96 and start["rate"] == 16000
                    def mic_block(i):
                        return data[768*i:768*(i+1)]
                    if source == "microphone":
                        for i in range(10):
                            await ws.send_bytes(mic_block(i))
                    peaks = []
                    for seq in range(250):
                        msg = await ws.receive(timeout=3)
                        assert msg.type == WSMsgType.BINARY and len(msg.data) == 1544
                        index, rtt = live.RETURN.unpack_from(msg.data)
                        assert seq == index and 0 < rtt < 2000
                        if source == "microphone":
                            await ws.send_bytes(mic_block(seq+10))
                        if source in ("recording", "microphone"):
                            assert msg.data[8:776] == mic_block(seq)
                        if source in live.MEETING:
                            assert msg.data[8:776] == room_pcm[seq*768:(seq+1)*768]
                        if source == "readers" and seq in (32, 80, 150):
                            await ws.send_str({32:"b", 80:"auto", 150:"both"}[seq])
                        y = np.frombuffer(msg.data[776:], "<f4")
                        assert np.isfinite(y).all() and np.max(abs(y)) < .501188
                        peaks.append(np.max(abs(y)))
                    assert max(peaks) > 0
                    print(f"PASS {source}, 250 verified QNX blocks")
                await asyncio.sleep(.1)
        async with client.post("/process", data=data[:768 * 180], headers=headers) as response:
            assert response.status == 200 and response.headers["X-Blocks"] == "180"
            assert len(await response.read()) == 180 * 768
        print("PASS finite audio over HTTP")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--guest", action="store_true")
    validation()
    asyncio.run(checks(parser.parse_args().guest))
