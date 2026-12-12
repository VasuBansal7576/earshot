"""All LibriSpeech clean dev/test readers in the unchanged, offline QNX mute probe."""

import argparse
import io
import json
import os
import re
import secrets
import struct
import sys
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import report as r

ROOT = r.ROOT
BASE = r.OUT / "readers"
PROOF = r.FIELD / "readers"
SPLITS = {
    "dev-clean": ROOT / "direction/out/dev-clean",
    "test-clean": ROOT / "world/assets/librispeech/LibriSpeech/test-clean",
}
EXPECTED = {"dev-clean": (2703, 310337932, 9), "test-clean": (2620, 311239690, 6)}
LIMIT = 31 * 16000
PLAN = BASE / "plan.json"
FMT = struct.Struct("<II")
FIRST = 10_000_000
DIGEST = r.sha


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    assert path.resolve() == path
    if not isinstance(data, bytes):
        data = (
            json.dumps(data, ensure_ascii=True, allow_nan=False, separators=(",", ":")) + "\n"
        ).encode()
    r.record(path, data)


def identity():
    return {
        str(f.relative_to(ROOT)): DIGEST(f.read_bytes())
        for f in [
            HERE / "PROTOCOL.md",
            HERE / "study.py",
            HERE.parent / "report.py",
            ROOT / "docs/evidence/field/build.json",
            ROOT / "phone/index.html",
        ]
    }


def parts(n):
    assert 0 < n <= 2 * LIMIT
    return [(0, n)] if n <= LIMIT else [(0, n // 2), (n // 2, n - n // 2)]


def pcm(path):
    assert path.resolve() == path
    source = path.read_bytes()
    with sf.SoundFile(io.BytesIO(source)) as fd:
        assert (
            fd.format == "FLAC"
            and fd.subtype == "PCM_16"
            and fd.samplerate == 16000
            and fd.channels == 1
        )
        data = fd.read(dtype="int16").astype("float64")
    peak = int(abs(data).max())
    if peak:
        data *= 8192.0 / peak
    x = np.rint(data).astype("<i2")
    assert len(x) and abs(x).max() == (8192 if peak else 0)
    return x, DIGEST(source), peak


def path_for(split, name):
    assert split in SPLITS and re.fullmatch(r"[0-9]+-[0-9]+-[0-9]{4}", name)
    base = SPLITS[split]
    if split == "test-clean":
        speaker, chapter, _ = name.split("-")
        base = base / speaker / chapter
    return base / (name + ".flac")


def batch(split, names, first):
    out = bytearray()
    files = []
    idx = first
    for name in names:
        x, digest, peak = pcm(path_for(split, name))
        samples = []
        for at, n in parts(len(x)):
            chunk = x[at : at + n]
            idx += 1
            values = chunk.astype("int64")
            samples.append(
                {
                    "at": at,
                    "frames": n,
                    "id": idx,
                    "pcm_sha256": DIGEST(chunk),
                    "sum_squares": int(values @ values),
                }
            )
            out.extend(FMT.pack(idx, n))
            out.extend(chunk.tobytes())
        files.append({"name": name, "sha256": digest, "peak": peak, "frames": len(x), "parts": samples})
    return bytes(out), {
        "split": split,
        "reader": names[0].split("-")[0],
        "files": files,
        "first": first + 1,
        "last": idx,
        "payload_sha256": DIGEST(out),
    }


def segments(b):
    for f in b["files"]:
        for part in f["parts"]:
            yield f, part


def validate(plan):
    assert plan["files"] == identity()
    live = set()
    checkpoint = FIRST
    readers = plan["readers"]
    assert len(readers) == 80
    assert [k["split"] for k in readers] == [s for s in SPLITS for _ in range(40)]
    for split, limits in EXPECTED.items():
        names = set()
        total = extra = 0
        ordered = []
        for item in readers:
            if item["split"] != split:
                continue
            who = item["reader"]
            assert who not in live and re.fullmatch(r"\d+", who)
            live.add(who)
            assert (
                item["files"]
                and item["first"] == checkpoint + 1
                and re.fullmatch("[0-9a-f]{64}", item["payload_sha256"])
            )
            for f in item["files"]:
                name = f["name"]
                path_for(split, name)
                assert name not in names and name.split("-")[0] == who and 0 <= f["peak"] <= 32768
                assert re.fullmatch("[0-9a-f]{64}", f["sha256"])
                names.add(name)
                ordered.append(name)
                n = f["frames"]
                total += n
                extra += len(f["parts"]) - 1
                for part, (at, size) in zip(f["parts"], parts(n), strict=True):
                    checkpoint += 1
                    assert (part["id"], part["at"], part["frames"]) == (checkpoint, at, size)
                    assert re.fullmatch("[0-9a-f]{64}", part["pcm_sha256"])
                    assert 0 <= part["sum_squares"] <= 8192**2 * size
            assert checkpoint == item["last"]
        assert ordered == sorted(names)
        assert (len(names), total, extra) == limits
    assert checkpoint == FIRST + 5338


def prepare():
    batches = []
    last = FIRST
    for split, base in SPLITS.items():
        groups = defaultdict(list)
        for path in sorted(base.rglob("*.flac"), key=lambda p: p.name):
            assert path == path_for(split, path.stem)
            groups[path.stem.split("-")[0]].append(path.stem)
        assert len(groups) == 40
        for names in groups.values():
            _, b = batch(split, names, last)
            batches.append(b)
            last = b["last"]
        print(split, "files, frames, additional parts", EXPECTED[split], flush=True)
    plan = {"files": identity(), "readers": batches}
    validate(plan)
    put(PLAN, plan)
    print("Inputs", DIGEST(PLAN.read_bytes()), flush=True)


def confirm(raw, entry):
    stream = io.BytesIO(raw)
    assert stream.read(4) == b"EAR1"
    for _, part in segments(entry):
        for j in range(3):
            r.trial(stream, part, j)
    assert not stream.read(1)


@contextmanager
def probe(m):
    data = m.GUEST.read_bytes()
    d = "/tmp/earshot-books-" + secrets.token_hex(10)
    program = d + "/run"
    m.remote('test "$(uname -sm)" = "QNX QEMU_virt" && umask 077 && mkdir ' + d)
    try:
        m.remote("cat >" + program + " && chmod 700 " + program, input=data)
        assert m.remote("cat " + program).stdout == data
        yield program
    finally:
        m.remote("rm -f " + program + " && rmdir " + d)


def capture():
    import measure as m

    plan = r.read(PLAN)
    validate(plan)
    app = r.read(m.SEALED)
    assert app == m.seal()
    assert app["binary"] == r.read(r.REPORT)["probe_sha256"]
    original = m.prepared()
    proof = {
        "plan": DIGEST(PLAN.read_bytes()),
        "probe": app,
        "guest": original,
        "role": m.HEADER.decode(),
    }
    put(BASE / "before.json", proof)
    with probe(m) as program:
        for i, b in enumerate(plan["readers"], 1):
            root = BASE / b["reader"]
            target = root / "guest.bin"
            if target.exists():
                confirm(target.read_bytes(), b)
                continue
            audio, copy = batch(b["split"], [f["name"] for f in b["files"]], b["first"] - 1)
            assert copy == b
            root.mkdir(exist_ok=True)
            attempt = root / ("attempt-" + secrets.token_hex(8))
            attempt.mkdir()
            put(attempt / "request.json", {"payload": b["payload_sha256"], "reader": b["reader"]})
            try:
                reply = m.remote(program, input=audio, timeout=360)
                assert reply.stderr.strip() == m.HEADER
                raw = reply.stdout
                confirm(raw, b)
                put(attempt / "complete.bin", raw)
                # A same-directory, no-replacement link preserves original response bytes.
                os.link(attempt / "complete.bin", target)
            except BaseException as exc:
                put(attempt / "failed.json", {"error": type(exc).__name__})
                raise
            print(
                i,
                "/80",
                b["split"],
                b["reader"],
                len(b["files"]),
                "files",
                DIGEST(raw)[:12],
                flush=True,
            )
    assert m.prepared() == original and app == m.seal()
    put(BASE / "after.json", proof)
    print("All 80 reader batches returned and installed program hashes agree.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("which", choices=["prepare", "record"])
    if not __debug__:
        parser.error("Keep assertions enabled.")
    if parser.parse_args().which == "prepare":
        prepare()
    else:
        capture()
