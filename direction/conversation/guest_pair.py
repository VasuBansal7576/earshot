"""Run a single, sealed QNX helper on a stereo recording held in memory."""

import argparse
import json
import re
import secrets
import struct
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from direction.guest import HEADER, SSH, digest, remote

BIN = ROOT / "qnx/build/direction/earshot-conversation"
HOST = ROOT / "direction/out/conversation/reference"
SEAL = BIN.with_suffix(".json")
SOURCES = (
    "direction/conversation/main.c",
    "direction/conversation/build.sh",
    "direction/front.c",
    "direction/front.h",
    "direction/parameters.inc",
    "qnx/include/ai_engine.h",
    "qnx/src/ai_ort.c",
    "models/agc.h",
)


def manifest(data):
    if data[:6] != b"\x7fELF\x02\x01" or data[18:20] != b"\xb7\x00":
        raise ValueError("Expected an AArch64 helper")
    return {"app": digest(data), "sources": {k: digest((ROOT / k).read_bytes()) for k in SOURCES}}


@contextmanager
def helper():
    data = BIN.read_bytes()
    if json.loads(SEAL.read_text()) != manifest(data):
        raise ValueError("Rebuild the speech-in-front processor")
    folder = "/tmp/earshot-conversation-" + secrets.token_hex(12)
    app = folder + "/prepare"
    remote(
        'test "$(uname -sm)" = "QNX QEMU_virt" && test -r /dev/earshot/stats && '
        "test -r /data/earshot/lib/libai_engine_ort.so && umask 077 && mkdir " + folder
    )
    try:
        remote(f"cat >{app} && chmod 700 {app}", input=data)
        if remote("cat " + app).stdout != data:
            raise RuntimeError("Guest helper does not match the local executable")
        yield app
    finally:
        remote(f"rm -f {app} && rmdir {folder}")


def encode(room):
    a = np.ascontiguousarray(room, dtype="<f4")
    if (
        a.ndim != 2
        or a.shape[1] != 2
        or len(a) % 96
        or not 96 <= len(a) <= 960000
        or not np.isfinite(a).all()
        or np.max(abs(a)) > 1
    ):
        raise ValueError("Expected finite 16 kHz stereo blocks, at most 60 seconds")
    return struct.pack("<I", len(a) // 96) + a.tobytes()


def unpack(result, n, host=False):
    lines = result.stderr.splitlines()
    header = b"Host reference" if host else HEADER
    match = lines and re.fullmatch(rb"blocks=(\d+) front_ns=(\d+) speech_ns=(\d+)", lines[-1])
    if not match or header not in lines or int(match[1]) * 96 != n:
        raise RuntimeError("No confirmation of execution mode and frame count")
    out = np.frombuffer(result.stdout, "<f4")
    if len(out) != 2 * n or not np.isfinite(out).all() or abs(out).max() > 1:
        raise ValueError("Invalid estimate returned")
    front, speech = out.reshape(2, n)
    if np.any(front[:64]) or np.any(speech[:64]):
        raise ValueError("Unexpected audio delay")
    return front, speech, {"front_ns": int(match[2]), "speech_ns": int(match[3])}


class Preparation:
    """Let the asyncio controller stop its own worker's blocking SSH call."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cancelled = False
        self._child = None

    def set(self):
        with self._lock:
            self._cancelled = True
            if self._child is not None and self._child.poll() is None:
                self._child.terminate()

    def is_set(self):
        with self._lock:
            return self._cancelled

    @contextmanager
    def bind(self, child):
        with self._lock:
            if self._cancelled:
                raise InterruptedError("Preparation cancelled")
            self._child = child
        try:
            yield
        finally:
            with self._lock:
                self._child = None


def communicate(command, data, cancel):
    if cancel is None:
        return remote(command, input=data, timeout=90)
    if cancel.is_set():
        raise InterruptedError("Preparation cancelled")
    with subprocess.Popen(
        [*SSH, command], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
    ) as child:
        try:
            # A timeout followed by communicate(None) can lose the unwritten
            # suffix on Python 3.11. Always submit the entire payload once.
            with cancel.bind(child):
                stdout, stderr = child.communicate(input=data, timeout=90)
            if cancel.is_set():
                raise InterruptedError("Preparation cancelled")
            if child.returncode:
                raise subprocess.CalledProcessError(child.returncode, command)
            return subprocess.CompletedProcess(command, 0, stdout, stderr)
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate()


def infer(program, room, cancel=None):
    if not re.fullmatch(r"/tmp/earshot-conversation-[a-f0-9]{24}/prepare", program):
        raise ValueError("Unknown speech-in-front session")
    stream = encode(room)
    started = time.monotonic_ns()
    result = communicate(
        "export LD_LIBRARY_PATH=/data/earshot/lib:/proc/boot:/system/lib; exec " + program,
        stream,
        cancel,
    )
    elapsed = time.monotonic_ns() - started
    front, speech, record = unpack(result, len(room))
    return front, speech, dict(record, request_ns=elapsed)


def reference(room):
    result = subprocess.run(
        [HOST], cwd=ROOT, check=True, timeout=90, input=encode(room), capture_output=True
    )
    return unpack(result, len(room), host=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seal", action="store_true")
    if p.parse_args().seal:
        SEAL.write_text(json.dumps(manifest(BIN.read_bytes()), indent=2) + "\n")
    else:
        stereo = np.random.default_rng(911).normal(0, 0.03, (96 * 300, 2)).astype("<f4")
        with helper() as program:
            front, speech, times = infer(program, stereo)
        a, b, _ = reference(stereo)
        for x, y in [(front, a), (speech, b)]:
            error = float(abs(x - y).max())
            ratio = 10 * np.log10(np.sum(y**2) / (np.sum((x - y) ** 2) + 1e-20))
            print("error", error, "SNR", ratio)
            assert error < 1e-4 and ratio > 60 and np.any(x)
        print(times)
