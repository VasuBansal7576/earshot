"""Run one pinned AArch64 process. Accept arrays only. No audio or transcript files."""

import argparse
import json
import re
import secrets
import struct
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from captions import assets as a
from direction.guest import HEADER, remote

BIN = a.OUT / "earshot-words"
SEAL = BIN.with_suffix(".json")
SOURCES = ("captions/words.cpp", "captions/build.sh", "captions/compiler.sh", "captions/assets.py")
PERIOD = 96
MAX_BLOCKS = 1333
MAX_BATCH = 16


def identity():
    return {
        "sources": {n: a.digest((ROOT / n).read_bytes()) for n in SOURCES},
        "source_commit": a.HEAD,
        "source_tree": a.TREE,
        "weights": a.HASH,
    }


def manifest(data):
    if (
        data[:6] != b"\x7fELF\x02\x01"
        or data[18:20] != b"\xb7\x00"
        or not 100_000 < len(data) < 8_000_000
    ):
        raise ValueError("Expected a QNX AArch64 executable")
    return {**identity(), "helper": a.digest(data)}


def material():
    if BIN.resolve() != BIN or SEAL.resolve() != SEAL:
        raise ValueError("Redirected helper")
    data = BIN.read_bytes()
    if json.loads(SEAL.read_bytes()) != manifest(data):
        raise ValueError("Rebuild the word helper")
    return data


@contextmanager
def helper():
    binary = material()
    folder = "/tmp/earshot-words-" + secrets.token_hex(12)
    program = folder + "/guess"
    remote(
        'test "$(uname -sm)" = "QNX QEMU_virt" && test -r /dev/earshot/stats && '
        "test -f /data/earshot/workers.plms && umask 077 && mkdir " + folder
    )
    try:
        remote(f"cat >{program} && chmod 700 {program}", input=binary)
        if remote("cat " + program).stdout != binary:
            raise RuntimeError("Temporary QNX helper differs from sealed binary")
        yield program
    finally:
        remote(f"rm -f {program} && rmdir {folder}")


def bounded(samples):
    x = np.ascontiguousarray(samples, dtype="<f4")
    if (
        x.ndim != 2
        or x.shape[1] != 2
        or not PERIOD <= len(x) <= MAX_BLOCKS * PERIOD
        or len(x) % PERIOD
        or not np.isfinite(x).all()
        or np.max(np.abs(x)) > 1
    ):
        raise ValueError("Expected complete 16 kHz stereo periods within eight seconds")
    return x


def parse(data, blocks):
    if len(data) > 4_500_000 or not data.endswith(b"complete\n"):
        raise ValueError("Incomplete QNX reply")
    lines = iter(data.decode("ascii").splitlines())

    def line(pattern):
        m = re.fullmatch(pattern, next(lines, ""))
        if m is None:
            raise ValueError("Invalid word data")
        return m.groups()

    def probability(raw):
        y = float(raw)
        if not 0 <= y <= 1:
            raise ValueError("Invalid token score")
        return y

    n, ns = line(r"model (\d{1,2}) (\d{1,12})")
    if int(n) != len(blocks) or not 1 <= len(blocks) <= MAX_BATCH or not int(ns):
        raise ValueError("Unexpected clip count")
    results = []
    for size in blocks:
        number, quiet = line(r"clip (\d{1,4}) ([01])")
        if int(number) != size:
            raise ValueError("Unexpected block count")
        segments = []
        budget = 448
        while True:
            tag, rest = line(r"(s|t|done) (.{1,640})")
            if tag == "done":
                if not re.fullmatch(r"\d{1,12}", rest):
                    raise ValueError("Invalid clip time")
                break
            if quiet == "1":
                raise ValueError("Quiet clips must be empty")
            if tag == "s" and len(segments) < 32:
                segments.append({"no_speech": probability(rest), "tokens": []})
            elif tag == "t" and segments and budget:
                t = re.fullmatch(r"(-?\d{1,5}) (-?\d{1,5}) (\S{1,16}) ((?:[a-f0-9]{2}){0,256})", rest)
                if not t:
                    raise ValueError("Invalid token")
                segments[-1]["tokens"].append([int(t[1]), int(t[2]), probability(t[3]), t[4]])
                budget -= 1
            else:
                raise ValueError("Invalid segment")
        results.append(
            {"blocks": size, "skipped": bool(int(quiet)), "segments": segments, "decode_ns": int(rest)}
        )
    line(r"complete")
    if next(lines, None) is not None:
        raise ValueError("Surplus word data")
    return {"init_ns": int(ns), "clips": results}


def run(program, xs, model):
    if not (1 <= len(xs) <= MAX_BATCH) or a.digest(model) != a.HASH:
        raise ValueError("Unexpected word request")
    clips = [bounded(x) for x in xs]
    blocks = [len(x) // PERIOD for x in clips]
    payload = [struct.pack("<I", len(xs)), model]
    for n, x in zip(blocks, clips, strict=True):
        payload.extend((struct.pack("<I", n), x.tobytes()))
    start = time.monotonic_ns()
    result = remote(program, timeout=min(200, 25 + len(clips) * 12), input=b"".join(payload))
    elapsed = time.monotonic_ns() - start
    if HEADER not in result.stderr.splitlines():
        raise RuntimeError("No proof of execution under the guest AI policy")
    return dict(host_ns=elapsed, **parse(result.stdout, blocks))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seal", action="store_true", required=True)
    p.parse_args()
    a.verify(a.VENDOR)
    a.weights()
    SEAL.write_text(json.dumps(manifest(BIN.read_bytes()), indent=2) + "\n")
    print("Sealed", a.digest(material()))
