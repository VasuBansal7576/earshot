"""Independent room construction and numerical checks. Only the known speech assets are used."""

import gzip
import itertools
import json
import math
import os
import subprocess
import tempfile
import zlib
from contextlib import contextmanager
from pathlib import Path

import numpy as np
from assets import DEST, ROOT, N, sha, verify

HERE = Path(__file__).resolve().parent
FIELD = ROOT / "docs/evidence/field/table"
RAW = ROOT / "direction/out/table-study"
ORDERS = tuple("".join(x) for x in itertools.permutations("012"))
KEYS = [f"{order}_{db}" for order in ORDERS for db in (-6, 0, 6)]
FRAMES = N - 64
STEPS = N // 96
PER = 3 * N * 4
RIG = (
    "direction/TABLE.md",
    "direction/guest.py",
    "direction/table/render.cjs",
    "direction/table/capture.py",
    "site/listen/table/inputs.json",
    "site/listen/front-core.js",
    "site/listen/front.wasm",
    "site/listen/table-core.js",
    "direction/front.c",
    "direction/front.h",
    "direction/parameters.inc",
    "direction/runner.c",
    "direction/build.sh",
)


def files():
    return {x: sha((ROOT / x).read_bytes()) for x in RIG}


def load(path):
    return json.loads(path.read_bytes())


@contextmanager
def fixture(key=None):
    verify()
    assert key is None or key in KEYS
    with tempfile.TemporaryDirectory(prefix="earshot-table-") as directory:
        subprocess.run(
            ["node", HERE / "render.cjs", directory, *([key] if key else [])],
            check=True,
            timeout=120,
            env={**os.environ, "NODE_OPTIONS": ""},
        )
        yield Path(directory)


def arrays(src, key):
    assert key in KEYS
    data = []
    for suffix, size in [("stereo", 2), ("ref", 2), ("estimate", 1)]:
        raw = (src / (key + "." + suffix)).read_bytes()
        x = np.frombuffer(raw, "<f4")
        assert len(raw) == PER * size and np.isfinite(x).all() and np.max(abs(x)) <= 1
        data.append(x.reshape((3, N, size) if size > 1 else (3, N)))
    return tuple(data)


def sources():
    return np.stack(
        [np.frombuffer((DEST / f"{i}.pcm").read_bytes(), "<i2").astype("d") / 32768 for i in range(3)]
    )


def simulate(order, db, source, ir):
    dry = source - source.mean(axis=1, keepdims=True)
    fade = np.arange(160) / 160
    dry[:, :160] *= fade
    dry[:, -160:] *= fade[::-1]
    dry /= np.sqrt((dry**2).mean(axis=1, keepdims=True))
    dry[0] *= 10 ** (db / 20)
    # Convolve independently of the JavaScript implementation. Index by
    # source identity first, unlike the running sum in seating order.
    table = np.zeros((3, 3, N, 2))
    for i in range(3):
        for j in range(3):
            relative = order.index(str(i)) - j
            for ear in range(2):
                table[i, j, :, ear] = np.convolve(dry[i], ir[relative + 2, ear])[:N]
    full = table.sum(axis=0)
    gain = 0.44 / np.max(abs(full))
    return full * gain, table[0] * gain


def sisnr(x, y):
    a, b = (v - v.mean() for v in (x, y))
    projection = a * np.sum(a * b) / np.sum(a * a)
    return 10 * math.log10(np.sum(projection**2) / np.sum((b - projection) ** 2))


def metrics(room, target, front):
    scores = []
    for mixed, isolated, voice in zip(room, target, front, strict=True):
        ref = isolated[:FRAMES].astype("d").mean(axis=1)
        a = sisnr(ref, mixed[:FRAMES].astype("d").mean(axis=1))
        b = sisnr(ref, voice[64:].astype("d"))
        scores.append({"room": a, "forward": b, "change": b - a})
    return scores


def verify_room(src, key, voices, ir):
    order, level = key.split("_")
    room, ref, tab = arrays(src, key)
    check_room, check_ref = simulate(order, int(level), voices, ir)
    error = float(max(np.max(abs(a - b)) for a, b in ((room, check_room), (ref, check_ref))))
    assert error < 1e-6 and abs(np.max(abs(room)) - 0.44) < 1e-7
    report = load(src / (key + ".json"))
    assert 0 < report["level"] <= 0.065
    for a, b in zip(report["scores"], metrics(room, ref, tab), strict=True):
        assert all(abs(a[k] - b[k]) < 1e-6 for k in b)
    return room, ref, tab, error


def verify_front(browser, native):
    assert native.dtype == np.dtype("<f4") and native.shape == browser.shape == (3, N)
    assert np.isfinite(native).all() and np.max(abs(native)) <= 1
    assert not np.any(native[:, :64]) and not np.any(browser[:, :64])
    diff = browser.astype("d") - native
    peak = float(np.max(abs(diff)))
    s = float(np.sum(native.astype("d") ** 2))
    e = float(np.sum(diff**2))
    assert s > 0 and peak < 0.0001 and s > e * 1e8
    return peak, s, e


def delta(browser, native):
    return gzip.compress(
        np.bitwise_xor(browser.view("<u4"), native.view("<u4")).tobytes(), compresslevel=6, mtime=0
    )


def recover(blob, browser):
    if len(blob) > 2 * PER:
        raise ValueError("Oversized capture")
    expand = zlib.decompressobj(16 + zlib.MAX_WBITS)
    mask = expand.decompress(blob, PER + 1)
    if len(mask) != PER or not expand.eof or expand.unused_data or expand.unconsumed_tail:
        raise ValueError("Unexpected residual frame")
    operands = np.frombuffer(mask, "<u4").reshape(3, N)
    return np.bitwise_xor(operands, browser.view("<u4")).view("<f4")


def inputs():
    return sources(), np.asarray(verify()["ir"], dtype="d")
