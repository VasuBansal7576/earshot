"""Run the finite, one-shot cue comparison inside the private development VM.

Only this host supplies the executable, model, command and destination. The two
segments travel over stdin. The helper has no file containing the recording.
"""

import json
import re
import secrets
import struct
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from direction.guest import HEADER, SSH, digest, remote
from models.fetch_voice import DEST, FILES

APP = ROOT / "qnx/build/talker/earshot-follow"
MODEL = DEST / "speaker.onnx"
WEIGHTS = FILES["speaker.onnx"][1]
SOURCES = (
    "direction/front.h",
    "direction/front.c",
    "direction/parameters.inc",
    *(
        "direction/talker/" + n
        for n in (
            "main.c",
            "features.c",
            "features.h",
            "speaker.c",
            "speaker.h",
            "thresholds.h",
            "build.sh",
        )
    ),
)


def manifest(data):
    if data[:6] != b"\x7fELF\x02\x01" or data[18:20] != b"\xb7\x00":
        raise ValueError("Expected a 64-bit ARM ELF")
    return {
        "app": digest(data),
        "model": WEIGHTS,
        "sources": {k: digest((ROOT / k).read_bytes()) for k in SOURCES},
    }


def install(path, data, permissions):
    cmd = f"umask 077 && cat >{path} && chmod {permissions} {path} && openssl dgst -sha256 {path}"
    output = remote(cmd, input=data, timeout=60).stdout.decode()
    if output.split()[-1] != digest(data):
        raise RuntimeError("Guest copy differs")


@contextmanager
def checker():
    program = APP.read_bytes()
    if manifest(program) != json.loads(APP.with_suffix(".json").read_bytes()):
        raise RuntimeError("Rebuild the voice helper")
    model = MODEL.read_bytes()
    if digest(model) != WEIGHTS:
        raise RuntimeError("Verify the local WeSpeaker checkpoint")
    folder = "/tmp/earshot-turn-" + secrets.token_hex(12)
    remote(
        'test "$(uname -sm)" = "QNX QEMU_virt" && test -r /dev/earshot/stats && '
        "test -r /data/earshot/lib/libonnxruntime.so.1.24.4 && umask 077 && mkdir " + folder
    )
    try:
        install(folder + "/verify", program, "700")
        install(folder + "/speaker", model, "400")
        yield folder
    finally:
        remote(f"rm -f {folder}/verify {folder}/speaker && rmdir {folder}")


def check_voice(folder, first, after, measure=False):
    if not re.fullmatch("/tmp/earshot-turn-[0-9a-f]{24}", folder):
        raise ValueError("Unknown session")
    n, m = len(first), len(after)
    if not (48000 <= n <= 80000 and not n % 2 and 24000 <= m <= 192000 and not m % 96):
        raise ValueError("Invalid frame counts")
    pieces = [struct.pack("<II", n, m)]
    for x in (first, after):
        if x.shape != (len(x), 2) or not np.isfinite(x).all() or abs(x).max() > 1:
            raise ValueError("Invalid stereo")
        pieces.append(x.astype("<f4", copy=False).tobytes())
    command = f"export LD_LIBRARY_PATH=/data/earshot/lib:/proc/boot:/system/lib; exec {folder}/verify "
    command += ("measure" if measure else "match") + f" {folder}/speaker"
    begin = time.monotonic()
    result = subprocess.run(
        SSH + [command], input=b"".join(pieces), capture_output=True, timeout=65, check=False
    )
    elapsed = time.monotonic() - begin
    lines = result.stderr.splitlines()
    if HEADER not in lines or result.returncode not in (0, 3):
        raise RuntimeError(f"Voice worker unavailable ({result.returncode})")
    meta = {}
    if measure:
        (record,) = [json.loads(v) for v in lines if v.startswith(b'{"scores"')]
        (loading,) = [int(v[8:]) for v in lines if v.startswith(b"load_ns=")]
        assert record["pick"] in (0, 2, 3) and bool(record["pick"]) == (result.returncode == 0)
        meta = dict(**record, host_s=elapsed, load_ns=loading)
    if result.returncode == 3:
        if result.stdout:
            raise ValueError("Audio on a declined request")
        return None, meta
    signal = np.frombuffer(result.stdout, dtype="<f4")
    if (
        len(signal) != n + m
        or not np.isfinite(signal).all()
        or abs(signal).max() > 1
        or abs(signal[n:]).max() > 0.490001
    ):
        raise ValueError("Invalid voice response")
    return (signal[:n], signal[n:]), meta


if __name__ == "__main__":
    if sys.argv[1:] != ["--seal"]:
        raise SystemExit("Use the project build script")
    APP.with_suffix(".json").write_text(json.dumps(manifest(APP.read_bytes()), indent=2) + "\n")
