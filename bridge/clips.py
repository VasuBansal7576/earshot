"""Finite, RAM-only stereo clips for the loopback listening room."""
import json
import socket
import struct
import subprocess
import time

import numpy as np

from earshot_world import receive
from live import FILE_WINDOW, DATA_SIZE, FRAMES, HEADER, PACKET_BYTES, PEAK, RATE, ROOT, check_frames


class Uncertain(Exception):
    pass


def parse(data, focus):
    if not focus:
        return check_frames(data, 80 * DATA_SIZE, 12 * RATE * 8)
    if len(data) < 12:
        raise ValueError("Missing speaker sample")
    n, ref, turns = struct.unpack_from("<III", data)
    if (n % FRAMES or not 1.5 * RATE <= n <= 12 * RATE or
            not 2 * RATE <= ref <= 5 * RATE or turns > 24 * RATE or
            len(data) != 12 + 4 * (2 * n + ref + turns)):
        raise ValueError("Check the length of each recording")
    samples = np.frombuffer(data, dtype="<f4", offset=12)
    if not np.isfinite(samples).all() or np.max(np.abs(samples)) > 1:
        raise ValueError("Invalid input samples")
    return data[12:12 + n * 8]


def focus_estimate(data, frames):
    result = subprocess.run(
        [ROOT / "models/.venv/bin/python", ROOT / "models/voice_pipe.py"],
        input=data, capture_output=True, timeout=60
    )
    if result.returncode == 3:
        raise Uncertain
    result.check_returncode()
    line, audio = result.stdout.split(b"\n", 1)
    voice = np.frombuffer(audio, dtype="<f4")
    if len(voice) != frames or not np.isfinite(voice).all() or np.max(abs(voice)) > 1:
        raise ValueError("Invalid voice result")
    shifted = np.zeros_like(voice)
    shifted[64:] = voice[:-64]
    return shifted.tobytes(), json.loads(line)["links"]


def render(data, voice=None):
    """Read ahead on a finite source. Verify the timestamp and order of every reply."""
    blocks = len(data) // DATA_SIZE
    if len(data) % DATA_SIZE or not blocks or (voice is not None and len(voice) != len(data)//2):
        raise ValueError("Incomplete audio")
    pending = {}
    zero = 0
    out = bytearray()
    port = 7002 if voice is not None else 7000
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        def send(seq):
            stamp = time.monotonic_ns()
            pending[seq] = stamp
            start, end = seq * DATA_SIZE, (seq + 1) * DATA_SIZE
            extra = voice[start//2:end//2] if voice is not None else b""
            sock.sendall(HEADER.pack(seq, stamp) + data[start:end] + extra)

        for i in range(min(blocks, FILE_WINDOW)):
            send(i)
        for i in range(blocks):
            packet = receive(sock, PACKET_BYTES)
            if HEADER.unpack_from(packet) != (i, pending.pop(i)):
                raise ValueError("Timing mismatch")
            audio = packet[HEADER.size:]
            out.extend(audio)
            x = np.frombuffer(audio, dtype="<f4")
            if not np.isfinite(x).all() or np.max(abs(x)) > PEAK:
                raise ValueError("Unexpected output level")
            zero += int(not np.any(x))
            if i + FILE_WINDOW < blocks:
                send(i + FILE_WINDOW)
    return bytes(out), zero
