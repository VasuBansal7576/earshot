"""Inputs and private capture for the six-second kitchen. Never reads a personal recording."""

import argparse
import asyncio
import gzip
import hashlib
import io
import json
import os
import struct
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "out/kitchen"
FIELD = ROOT / "docs/evidence/field"
INPUT = WORK / "input"
PUBLIC = FIELD / "kitchen"
SITE = ROOT / "site/audio/kitchen"
N = 96000
OTHER = (0, 1, 2, 3, 4, 8, 9, 10, 11, 12, 13, 15)
LEVELS = (-6, 0, 6)
TIMES = (0, 200, 400, 600)
KITCHEN = "scene_0014_kitchen"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def as_json(obj):
    return (json.dumps(obj, separators=(",", ":"), allow_nan=False) + "\n").encode()


def put(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        if path.is_symlink() or path.read_bytes() != raw:
            raise ValueError(f"Retaining earlier {path}")
    else:
        with path.open("xb") as f:
            f.write(raw)


def wave(samples):
    x = np.asarray(samples, dtype="<f4")
    assert x.shape == (N, 2) and abs(x).max() <= 1
    return (
        struct.pack(
            "<4sI8sIHHIIHH4sI",
            b"RIFF",
            36 + x.nbytes,
            b"WAVEfmt ",
            16,
            3,
            2,
            16000,
            128000,
            8,
            32,
            b"data",
            x.nbytes,
        )
        + x.tobytes()
    )


def pcm(raw):
    with sf.SoundFile(io.BytesIO(raw)) as f:
        assert f.channels == 2 and f.samplerate == 16000 and len(f) == N
        x = f.read(dtype="float32")
    assert abs(x).max() <= 1
    return x


def slots():
    for level in LEVELS:
        for tick in TIMES:
            yield 14, level, tick
    for j, speaker in enumerate(OTHER):
        for tick in (400, 0) if j % 2 else (0, 400):
            yield speaker, 0, tick


def name(index, level, tick):
    assert (index, level, tick) in slots()
    return f"r{index:02d}-{('soft', 'even', 'loud')[LEVELS.index(level)]}-{tick}"


def ledger():
    phrases = json.loads((FIELD / "phrases.json").read_bytes())
    readers = {"2094", "1320"}
    chosen = []
    for i, entry in enumerate(phrases):
        speaker = entry["utterance"].split("-")[0]
        if speaker not in readers:
            readers.add(speaker)
            chosen.append(i)
    assert tuple(chosen[:12]) == OTHER
    rows = {
        r["scene"]["scene_id"]: r
        for r in map(json.loads, gzip.decompress((FIELD / "scenes.jsonl.gz").read_bytes()).splitlines())
    }
    assert len(rows) == 206 and phrases[14]["scene"] == KITCHEN
    return {n: rows[phrases[n]["scene"]] for n in (14, *OTHER)}


def identity():
    names = [
        "web/kitchen/PROTOCOL.md",
        "site/listen/kitchen-core.js",
        "site/listen/kitchen-capture.js",
        "web/kitchen/study.py",
        "web/kitchen/record.cjs",
        "bridge/kitchen.py",
        "bridge/live.py",
        "bridge/phrase_trace.py",
        "docs/evidence/field/build.json",
        "phone/index.html",
    ]
    return {name: sha((ROOT / name).read_bytes()) for name in names}


def source(row, name):
    path = ROOT / "world/out/eval" / row["scene"]["scene_id"] / name
    assert path.resolve() == path
    data = path.read_bytes()
    assert sha(data) == row["wav_sha256"][name]
    return data


def prepare():
    rows = ledger()
    example = rows[14]
    scene = example["scene"]
    mix = pcm(source(example, scene["mix_file"]))
    target = pcm(source(example, "stems/target_speech.wav"))
    bed = mix - target
    assert np.array_equal(bed + target, mix) and abs(bed).max() <= 1
    others = [s for s in scene["sources"] if s["id"] != "target_speech"]
    assert any(s["source_info"].get("speaker_id") == "1320" for s in others)
    stems = sum(pcm(source(example, s["stem_file"])).astype(float) for s in others)
    residual = float(abs(stems - bed).max() * 32768)
    assert residual <= len(scene["sources"])
    put(INPUT / "bed.wav", wave(bed))
    put(INPUT / "before.wav", source(example, scene["mix_file"]))
    put(INPUT / "target.wav", source(example, "stems/target_speech.wav"))
    for index, row in rows.items():
        voice = source(row, row["scene"]["target_dry_stem"])
        samples = pcm(voice)
        assert np.var(samples.mean(axis=1, dtype=float)) >= 1e-7
        put(INPUT / f"line-{index}.wav", voice)
    plan = [{"name": name(*job), "index": job[0], "level": job[1], "tick": job[2]} for job in slots()]
    assert len({s["name"] for s in plan}) == 36
    put(INPUT / "plan.json", as_json(plan))
    print(f"Verified 13 dry recordings and one kitchen bed, residual {residual:g} PCM16 steps.")


async def record():
    from aiohttp import web

    sys.path[:0] = [str(ROOT / "bridge"), str(ROOT / "qnx")]
    import fader_trial
    from listening_room import Room
    from low_delay import audio_network

    prepare()
    app = Room()
    # A synthetic page provided by the automation driver has no loopback
    # address space. Serve it here so the browser enforces its normal controls.
    @web.middleware
    async def harness(request, handler):
        if request.method == "GET" and request.path == "/kitchen-harness":
            return web.Response(
                text='<!doctype html><body data-local="1"></body>', content_type="text/html"
            )
        return await handler(request)

    server = app.application()
    server.middlewares.append(harness)
    runner = web.AppRunner(server, access_log=None, shutdown_timeout=3)
    await runner.setup()
    try:
        await web.TCPSite(runner, "127.0.0.1", 0).start()
        app.authority = "127.0.0.1:" + str(runner.addresses[0][1])
        with audio_network():
            before = fader_trial.prepared()
            put(WORK / "start.json", as_json({"guest": before, "files": identity()}))
            proc = await asyncio.create_subprocess_exec(
                "node",
                HERE / "record.cjs",
                "http://" + app.authority,
                WORK,
                cwd=ROOT,
                env={**os.environ, "EARSHOT_KITCHEN": "record"},
            )
            try:
                if (await proc.wait()) != 0:
                    raise RuntimeError("Check the interrupted kitchen capture")
            finally:
                if proc.returncode is None:
                    proc.terminate()
                    await proc.wait()
            assert before == fader_trial.prepared()
            put(WORK / "finish.json", as_json({"guest": before, "files": identity()}))
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("prepare", "record"))
    args = p.parse_args()
    if not __debug__:
        p.error("Enable integrity checks.")
    if args.mode == "record":
        asyncio.run(record())
    else:
        prepare()
