"""Low-latency loopback audio for the listening room.

QNX owns the clock. A browser sends a microphone block only when it has
96 stereo samples, or chooses a local, deterministic sound scene. The live microphone
uses four in-flight packets. A recorded source can read further ahead without
waiting for the sound to arrive. PCM never goes to an application log or file.
"""
import asyncio
from contextlib import suppress
import json
from pathlib import Path
import socket
import struct
import subprocess
import time

from aiohttp import ClientError, web, WSMsgType
import numpy as np
import soundfile as sf

from earshot_world import HEADER, RATE, FRAMES, PACKET_BYTES
import spatial

ROOT = Path(__file__).resolve().parents[1]
CONTROL = "http://127.0.0.1:7001"
DATA_SIZE = PACKET_BYTES - HEADER.size
RETURN = struct.Struct("<If")
MIC_WINDOW = 4
FILE_WINDOW = 10
PEAK = 10 ** (-6 / 20) + 1e-7
SCENES = ("talk_with_friend", "cafe", "kitchen", "park", "street", "home_alone")
MEETING = {"meeting_"+name: ROOT / "site/listen/meeting" / (name+"-room.wav")
           for name in ("brief","finance","controls")}
SOURCES = (*SCENES, *MEETING, *spatial.DEMOS, "readers", "recording", "microphone")
STEREO = (*SCENES, *spatial.DEMOS, "recording")
READER = ROOT / "models/out/voice/demo"
LANES = ("both", "a", "b", "auto")
MAX_CLIP_BYTES = RATE * 8 * 30


def check_frames(payload, min_bytes=DATA_SIZE, max_bytes=DATA_SIZE):
    if len(payload) % DATA_SIZE or not min_bytes <= len(payload) <= max_bytes:
        raise ValueError("Expected complete 96-frame blocks")
    samples = np.frombuffer(payload, dtype="<f4")
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) > 1:
        raise ValueError("Invalid audio")
    return payload


def read_pcm(path, channels):
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    if sr != RATE or x.shape[1] != channels or not len(x) or len(x) % FRAMES:
        raise ValueError("Scene must be 16 kHz with complete 96-frame blocks")
    if not np.isfinite(x).all() or np.max(abs(x)) > 1:
        raise ValueError("Invalid scene")
    return x


class ReaderMix:
    """Select an offline voice estimate while streaming the untouched room.

    The model estimates precede the audition. QNX chooses the lane and
    mixes each new block. The 64-sample shift is the model contract.
    """
    def __init__(self, folder):
        self.tracks = {}
        for label in LANES:
            path = "mix.wav" if label == "both" else f"focus-{label}.wav"
            v = read_pcm(folder / path, 1)[:, 0]
            if label == "both":
                self.room = np.repeat(v[:, None], 2, axis=1).astype("<f4").tobytes()
            if len(v) * 8 != len(self.room):
                raise ValueError("Mismatched voice length")
            self.tracks[label] = np.roll(v, 64).reshape(-1, FRAMES)
        self.selected = self.previous = "a"
        self.fade = np.linspace(0, 1, FRAMES, dtype=np.float32)

    def block(self, seq):
        i = seq % len(self.tracks["both"])
        old, new = self.previous, self.selected
        value = self.tracks[new][i]
        if new != old:
            value = (1 - self.fade) * self.tracks[old][i] + self.fade * value
            self.previous = new
        if seq == 0:
            value = value.copy()
            value[:64] = 0
        return value.astype("<f4", copy=False).tobytes()


async def guest_stats(client):
    async with client.get(CONTROL + "/stats", timeout=2, allow_redirects=False) as response:
        response.raise_for_status()
        state = await response.json()
    if (state.get("engine") != "onnxruntime" or state.get("pipeline") != "core_real" or
            state.get("safety_engine") != "core_real" or not state.get("high_res_timer")):
        raise ValueError("Live service requires the real audio build")
    return state


async def ready(client):
    try:
        stats = await guest_stats(client)
    except (ClientError, ValueError, OSError, asyncio.TimeoutError) as exc:
        raise web.HTTPServiceUnavailable(text="Start the secure QNX audio service.") from exc
    if stats["streaming"]:
        raise web.HTTPConflict(text="QNX has an active audio stream.")
    return stats


async def first_finished(*jobs):
    tasks = [asyncio.create_task(job) for job in jobs]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            task.result()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def controller(request, client):
    browser = web.WebSocketResponse(max_msg_size=256, heartbeat=15)
    try:
        async with client.ws_connect(CONTROL + "/ws", max_msg_size=8192) as guest:
            await browser.prepare(request)

            async def copy(src, dest):
                async for msg in src:
                    if msg.type != WSMsgType.TEXT:
                        break
                    if src is browser:
                        cmd = json.loads(msg.data)
                        if not isinstance(cmd, dict) or cmd.get("t") not in (
                            "set", "fit", "preset", "empathy", "tracks", "horn", "chaos"
                        ):
                            raise ValueError("Unsupported control")
                        if cmd["t"] == "chaos" and cmd.get("action") not in ("kill_ai", "hang_ai", "inject_siren"):
                            raise ValueError("Unsupported trial")
                    await dest.send_str(msg.data)

            await first_finished(copy(browser, guest), copy(guest, browser))
    except (ClientError, ValueError, OSError, asyncio.TimeoutError):
        if not browser.prepared:
            raise web.HTTPServiceUnavailable(text="No QNX controls.")
    finally:
        if browser.prepared:
            await browser.close()
    return browser


class Stream:
    def __init__(self, source, forward=False):
        if forward and source not in STEREO:
            raise ValueError("Face forward requires a stereo scene or recording")
        self.source = source
        self.forward = forward
        self.direction = None
        self.mic = asyncio.Queue(maxsize=36)
        self.primed = asyncio.Event()
        self.room = None
        self.readers = None
        if source == "readers":
            self.readers = ReaderMix(READER)
            self.room = self.readers.room
        elif source in SCENES:
            audio = read_pcm(ROOT/"world/out"/source/"mix_binaural.wav", 2)
            self.room = audio.astype("<f4", copy=False).tobytes()
        elif source in MEETING:
            self.room = read_pcm(MEETING[source],2).astype("<f4", copy=False).tobytes()
        elif source in spatial.DEMOS:
            self.room = check_frames(spatial.example(source), 80 * DATA_SIZE, MAX_CLIP_BYTES)

    async def receive(self, ws):
        async for msg in ws:
            if self.readers and msg.type == WSMsgType.TEXT and msg.data in LANES:
                self.readers.selected = msg.data
            elif self.source == "microphone" and msg.type == WSMsgType.BINARY:
                # Bound browser latency rather than replaying a stale backlog.
                self.mic.put_nowait(check_frames(msg.data))
                if self.mic.qsize() >= MIC_WINDOW + 3:
                    self.primed.set()
            else:
                raise ValueError("Unexpected input")

    async def pump(self, ws, reader, writer):
        pending = {}
        sent = 0
        recv = 0

        async def send():
            nonlocal sent
            if self.room is not None:
                at = sent * DATA_SIZE % len(self.room)
                audio = self.room[at:at + DATA_SIZE]
            else:
                audio = await asyncio.wait_for(self.mic.get(), 3)
            estimate = self.readers or self.direction
            voice = estimate.block(sent) if estimate else b""
            stamp = time.monotonic_ns()
            pending[sent] = (stamp, audio)
            writer.write(HEADER.pack(sent, stamp) + audio + voice)
            await writer.drain()
            sent += 1

        # Wait for a small real input reserve before giving the guest the first packet.
        if self.room is None:
            await asyncio.wait_for(self.primed.wait(), 4)
        for _ in range(MIC_WINDOW if self.room is None else FILE_WINDOW):
            await send()
        while True:
            packet = await asyncio.wait_for(reader.readexactly(PACKET_BYTES), 3)
            now = time.monotonic_ns()
            seq, stamp = HEADER.unpack_from(packet)
            if seq != recv or pending[recv][0] != stamp:
                raise ValueError("PCM order or timestamp mismatch")
            data = packet[HEADER.size:]
            x = np.frombuffer(data, dtype="<f4")
            if not np.isfinite(x).all() or np.max(abs(x)) > PEAK:
                raise ValueError("Guest output outside the digital ceiling")
            _, original = pending.pop(recv)
            # Refill before sending to the browser. No dependency on animation timing.
            await send()
            payload = RETURN.pack(recv, (now - stamp) / 1e6) + original + data
            await asyncio.wait_for(ws.send_bytes(payload), 1)
            recv += 1

    async def run(self, request):
        # The aiohttp 3.14 frame reader rejects an uncompressed payload equal
        # to its size limit. check_frames also enforces the inclusive PCM cap.
        cap = MAX_CLIP_BYTES if self.source == "recording" else DATA_SIZE
        ws = web.WebSocketResponse(max_msg_size=cap + 1,
                                   heartbeat=10, compress=False, timeout=2)
        await ws.prepare(request)
        writer = None
        try:
            if self.source == "recording":
                msg = await asyncio.wait_for(ws.receive(), 8)
                if msg.type != WSMsgType.BINARY:
                    raise ValueError("Choose a recording")
                self.room = check_frames(msg.data, 80 * DATA_SIZE, MAX_CLIP_BYTES)
            if self.forward:
                try:
                    self.direction = await asyncio.to_thread(spatial.Spatial, self.room)
                except spatial.NeedsStereo as exc:
                    await ws.send_json({"error": str(exc)})
                    return ws
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                    await ws.send_json({"error":"Cannot prepare Face forward on QNX. Run make front-guest or turn it off."})
                    return ws
                if ws.closed or not request.transport or request.transport.is_closing():
                    return ws
            port = 7002 if self.readers or self.direction else 7000
            reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), 2)
            writer.get_extra_info("socket").setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            await ws.send_json({"source": self.source, "rate": RATE, "frames": FRAMES,
                                "forward": self.direction is not None,
                                "loop_frames": len(self.room) // 8 if self.room else None})
            await first_finished(self.receive(ws), self.pump(ws, reader, writer))
        except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, asyncio.QueueFull, ValueError):
            with suppress(OSError, RuntimeError, ClientError):
                await ws.send_json({"error": "The audio link stopped. Check the source and QNX service."})
        finally:
            if writer is not None:
                writer.close()
                with suppress(OSError, asyncio.TimeoutError):
                    await asyncio.wait_for(writer.wait_closed(), 1)
            await ws.close()
        return ws
