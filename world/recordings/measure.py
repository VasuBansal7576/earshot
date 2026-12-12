"""Collect the three mute conditions without changing the installed application."""

import argparse
import io
import json
import secrets
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import soxr
from sources import ASSETS, LOCK, OUT, ROOT, dump, sha

sys.path[:0] = [str(ROOT), str(ROOT / "qnx"), str(ROOT / "tests")]
from detector_identity import identity
from fader_trial import prepared

from direction.guest import HEADER, remote

HERE = Path(__file__).resolve().parent
PCM = OUT / "inputs.bin"
INPUTS = OUT / "inputs.json"
GUEST = OUT / "probe.qnx"
SEALED = OUT / "probe.json"
WASM = ROOT / "site/listen/earshot.wasm"


def read(path):
    return json.loads(path.read_bytes())


def record(file, raw):
    if file.exists():
        if raw != file.read_bytes():
            raise ValueError(f"Retaining the existing {file}. Compare it before starting another run.")
    else:
        with file.open("xb") as f:
            f.write(raw)


def sources():
    detector = identity()
    assert detector == read(ROOT / "docs/evidence/field/alarm_plan.json")["source"]
    files = [
        LOCK,
        HERE / "PROTOCOL.md",
        HERE / "build.sh",
        HERE / "probe.c",
        HERE / "measure.py",
        HERE / "replay.cjs",
        HERE / "sources.py",
        ROOT / "web/core.c",
        WASM,
        ROOT / "site/listen/recorded-core.js",
        ROOT / "site/listen/dsp.js",
    ]
    return detector | {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in files}


def seal():
    binary = GUEST.read_bytes()
    assert binary[:6] == b"\x7fELF\x02\x01" and binary[18:20] == b"\xb7\x00"
    return {"binary": sha(binary), "source": sources()}


def normalize(raw):
    data, rate = sf.read(io.BytesIO(raw), dtype="float64")
    assert data.ndim == 1 and rate == 44100 and 0 < data.size <= 31 * rate
    assert np.isfinite(data).all()
    converted = soxr.resample(data, rate, 16000, quality="HQ")
    peak = float(np.max(np.abs(converted)))
    if peak:
        converted *= 8192.0 / peak
    x = np.rint(converted).astype("<i2")
    assert np.abs(x).max() == (8192 if peak else 0)
    return x


def prepare():
    selection = read(LOCK)["selection"]
    files = read(OUT / "downloads.json")
    binary = bytearray()
    rows = []
    for row, downloaded in zip(selection, files, strict=True):
        sid = row["id"]
        raw = (ASSETS / f"clips/eval/{sid}.wav").read_bytes()
        assert downloaded == {"id": sid, "bytes": len(raw), "sha256": sha(raw)}
        data = normalize(raw)
        samples = data.tobytes()
        binary.extend(struct.pack("<II", sid, data.size))
        binary.extend(samples)
        rows.append(
            {
                "id": sid,
                "original_sha256": sha(raw),
                "pcm_sha256": sha(samples),
                "frames": data.size,
                "sum_squares": int(np.dot(data.astype(np.int64), data.astype(np.int64))),
            }
        )
    summary = {
        "input_sha256": sha(binary),
        "soxr": soxr.__version__,
        "soundfile": sf.__version__,
        "clips": rows,
    }
    record(PCM, binary)
    record(INPUTS, dump(summary).encode())
    print(len(rows), "whole files", sum(x["frames"] for x in rows) / 16000, "seconds", sha(binary))


def guest():
    app = GUEST.read_bytes()
    receipt = read(SEALED)
    assert receipt == seal()
    payload = PCM.read_bytes()
    assert sha(payload) == read(INPUTS)["input_sha256"]
    before = prepared()
    folder = "/tmp/earshot-recordings-" + secrets.token_hex(12)
    program = folder + "/play"
    remote("umask 077 && mkdir " + folder)
    try:
        remote(f"cat >{program} && chmod 700 {program}", input=app)
        assert remote("cat " + program).stdout == app
        result = remote(program, input=payload, timeout=420)
        assert result.stderr.strip() == HEADER, result.stderr[:100]
        assert result.stdout[:4] == b"EAR1"
        record(OUT / "guest.bin", result.stdout)
    finally:
        remote(f"rm -f {program} && rmdir {folder}")
    assert prepared() == before
    proof = {
        "deployment": before,
        "probe": receipt,
        "role": HEADER.decode(),
        "input_sha256": sha(payload),
        "responses_sha256": sha(result.stdout),
    }
    record(OUT / "guest.json", dump(proof).encode())
    print("Verified QNX measurement", proof["role"], before["count"], "application files unchanged")


def wasm():
    raw = PCM.read_bytes()
    assert sha(raw) == read(INPUTS)["input_sha256"]
    generated = subprocess.check_output(["node", HERE / "replay.cjs", PCM], cwd=ROOT, timeout=420)
    assert generated[:4] == b"EAR1"
    record(OUT / "web.bin", generated)
    print("Completed WebAssembly replay", sha(generated))


def controls():
    runner = OUT / "probe"
    signal = struct.pack("<II", 1, 129) + b"\x00\x00" * 129
    expected = b"EAR1" + b"".join(
        struct.pack("<4I4d2B", 1, 129, 2, m, 0, 0, 0, 0, 0, 0) for m in range(3)
    )
    control = OUT / "silence.bin"
    control.write_bytes(signal)
    assert subprocess.check_output(["node", HERE / "replay.cjs", control], cwd=ROOT) == expected
    result = subprocess.run([runner], input=signal, check=True, capture_output=True)
    assert result.stdout == expected
    for bad in (b"", b"\x00", signal[:-1], signal * 2, signal[:-2] + b"\x01\x20"):
        assert subprocess.run([runner], input=bad, check=False, capture_output=True).returncode > 0
    assert sources()
    print("PASS finite length, partial block, silence, truncation, level and order controls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=("prepare", "seal", "guest", "wasm", "controls"))
    opts = parser.parse_args()
    if not __debug__:
        parser.error("Assertions are required")
    if opts.task == "seal":
        record(SEALED, dump(seal()).encode())
    else:
        {"prepare": prepare, "guest": guest, "wasm": wasm, "controls": controls}[opts.task]()
