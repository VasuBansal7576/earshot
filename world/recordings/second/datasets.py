"""The input recorder for the two detectors. All IDs use local, unsigned little endian."""

import hashlib
import struct

import collection as c
import numpy as np

WINDOW = 15600
STEP = 3840
ALLOW = 960
BUDGET = 60000000
RATE = 16000
FIELD = c.ROOT / "docs/evidence/field"
EVENTS = FIELD / "982451/alarm_route.json"
HOUR = FIELD / "negative-982451.json"
REFERENCE = c.OUT / "reference"
LEVELS = (1.0, 0.125)


def controls():
    # Ten consecutive, equal-length streams with a range of inputs. The
    # pseudo-random numbers are exact integers before scaling by powers of two.
    n = STEP * 8
    t = np.arange(n) / RATE
    noise = np.random.default_rng(9227).integers(-8192, 8192, n, dtype=np.int32) / 32768
    signals = np.array(
        [
            t * 0,
            noise,
            noise * 0.0078125,
            np.eye(1, n, 100).ravel() * 0.75,
            np.sin(t * (2 * np.pi * 440)) * 0.3,
            0.23 * np.sin(2 * np.pi * t * (500 + t * 480)) + 0.06 * noise,
            0.1 * np.cos(2 * np.pi * t * 360) + 0.14 * np.cos(2 * np.pi * t * 405),
            0.2 * np.sin(2 * np.pi * t * 1100) * (t < 0.094),
            0.15 * np.sin(2 * np.pi * t * 6200) + 0.1 * noise,
            0.3 * np.sin(2 * np.pi * t * 165) * (t > 0.35) + 0.01 * noise,
        ],
        dtype="<f8",
    )
    # Quantize controls to the same 20 fractional bits across libm variants.
    return (np.rint(signals * 1048576) / 1048576).astype("<f4")


def message(slot, audio):
    x = np.ascontiguousarray(audio, dtype="<f4")
    assert x.ndim == 1 and x.size > 0 and np.isfinite(x).all() and np.max(np.abs(x)) <= 16
    return struct.pack("<II", slot, len(x)) + x.tobytes()


def reference_input():
    return b"".join(message(i + 1, x) for i, x in enumerate(controls()))


def frames():
    for x in controls():
        p = np.pad(x, (WINDOW - STEP, 0))
        for start in range(0, len(x), STEP):
            w = p[start : start + WINDOW]
            assert len(w) == WINDOW
            yield w


def check_plan():
    # No tuning file is needed when collecting calibration clips.
    path = c.HERE / "thresholds.json"
    stamp = c.read(path)
    assert stamp["protocol"] == c.fs.sha((c.HERE / "PROTOCOL.md").read_bytes())
    assert stamp["dev"] == c.fs.sha(c.FROZEN.read_bytes())
    assert stamp["selection_code"] == c.fs.sha((c.HERE / "decision.py").read_bytes())
    assert stamp["tune"] == c.fs.sha((c.OUT / "tune/decisions.bin").read_bytes())
    return stamp


def clips(phase):
    import measure

    if phase != "tune":
        check_plan()
    if phase == "eval":
        assert c.fs.sha(measure.PCM.read_bytes()) == c.read(measure.INPUTS)["input_sha256"]
        return measure.PCM, c.read(measure.INPUTS)["clips"]
    folder = c.OUT / phase
    files = c.read(folder / "files.json")
    raw = bytearray()
    catalog = []
    for src, item in zip(c.subset(phase), files, strict=True):
        sid = src["id"]
        wav = (c.fs.ASSETS / f"clips/dev/{sid}.wav").read_bytes()
        assert item == {"id": sid, "bytes": len(wav), "sha256": c.fs.sha(wav)}
        data = measure.normalize(wav)
        pcm = data.tobytes()
        catalog.append(
            {
                "id": sid,
                "frames": len(data),
                "original_sha256": item["sha256"],
                "sum_squares": int(np.sum(data.astype("i8") ** 2)),
                "pcm_sha256": c.fs.sha(pcm),
            }
        )
        raw.extend(struct.pack("<II", sid, len(data)))
        raw.extend(pcm)
    c.save(folder / "inputs.bin", raw)
    c.lock(folder / "inputs.json", {"clips": catalog, "input_sha256": c.fs.sha(raw)})
    return folder / "inputs.bin", catalog


def entries(src, catalog):
    with src.open("rb") as stream:
        for record in catalog:
            sid, n = struct.unpack("<II", stream.read(8))
            pcm = stream.read(n * 2)
            assert (sid, n) == (record["id"], record["frames"])
            assert c.fs.sha(pcm) == record["pcm_sha256"]
            x = np.frombuffer(pcm, dtype="<i2").astype("<f4") / 32768.0
            for j, scale in enumerate(LEVELS):
                yield sid * 2 + j, x * scale
        assert not stream.read(1)


def feed(phase):
    if phase == "reference":
        yield from enumerate(controls(), 1)
    elif phase in ("tune", "check", "eval"):
        yield from entries(*clips(phase))
    else:
        check_plan()
        yield from synthetic(phase)


def constructed(folder, phase):
    """Replay the pinned recipes without the original tests' report writes.

    Kept in step with tests/decoys.py and tests/alarm_route.py by checking
    both the generators and the SHA-256 of every original stereo sample.
    """
    import sys

    import soundfile as sf

    sys.path.insert(0, str(c.ROOT / "world"))
    from synth import (
        apply_doppler,
        synthesize_co_alarm_t4,
        synthesize_music,
        synthesize_siren,
        synthesize_smoke_alarm_t3,
    )

    reference = c.read(HOUR if phase == "hour" else EVENTS)
    for name, digest in reference["source"].items():
        assert c.fs.sha((c.ROOT / name).read_bytes()) == digest

    rate = RATE
    rng = np.random.default_rng(982451)
    n = 96 * 1667
    t = np.arange(96000) / RATE
    bg = []
    for d in sorted((folder / "out/eval").glob("scene_*")):
        if any(
            (d / "stems" / x).is_file()
            for x in ("co_alarm_t4.wav", "siren_passing.wav", "smoke_alarm_t3.wav", "car_horn.wav")
        ):
            continue
        audio, sr = sf.read(d / "mix_binaural.wav", always_2d=True)
        assert sr == RATE and audio.shape == (96000, 2)
        bg.append((d.name, audio))
    assert len(bg) == reference["backgrounds"]
    rooms = [x for _, x in bg]
    birds, sr = sf.read(next((folder / "assets/freesound").glob("birds*.wav")), always_2d=True)
    assert sr == rate

    def negative(i):
        x = np.roll(rooms[rng.integers(len(rooms))], rng.integers(len(t)), axis=0)
        if i % 5 == 0:
            y = synthesize_music(6, rng)
        if i % 5 == 1:
            pos = rng.integers(len(birds))
            y = np.resize(np.roll(birds.mean(1), pos), len(t))
        if i % 5 == 2:
            # Two short whistled notes with vibrato and gaps.
            f = rng.uniform(800, 2200) + rng.uniform(4, 25) * np.sin(2 * np.pi * 5 * t)
            y = np.sin(2 * np.pi * np.cumsum(f) / rate) * np.maximum(0, np.sin(np.pi * t)) ** 2
        if i % 5 == 3:
            # A steady kettle-like whistle above broadband steam.
            y = np.sin(2 * np.pi * rng.uniform(1750, 2650) * t) + rng.normal(0, 0.25, len(t))
            y *= np.clip(t - 1, 0, 1) * np.clip(5 - t, 0, 1)
        if i % 5 == 4:
            return x
        return x + y[:, None] * np.std(x) * 10 ** (rng.uniform(-10, 10) / 20) / max(np.std(y), 1e-7)

    def scene(kind, snr):
        name, room = bg[rng.integers(len(bg))]
        offset = rng.integers(len(room))
        x = np.resize(np.roll(room, offset, axis=0), (n, 2))
        onset = int(rng.uniform(0.40, 0.88) * rate)
        seconds = (n - onset) / rate
        if kind == "T3":
            mono = synthesize_smoke_alarm_t3(seconds, rng)
        elif kind == "T4":
            mono = synthesize_co_alarm_t4(seconds, rng)
        else:
            wave = synthesize_siren(kind, seconds, rng)
            dist = np.hypot(
                rng.uniform(4, 12), rng.uniform(8, 24) * (np.arange(len(wave)) / rate - seconds / 2)
            )
            mono = apply_doppler(wave, dist)
        event = np.zeros_like(x)
        delay = rng.integers(-8, 9)
        for k in range(2):
            start = onset + max(0, delay if k else -delay)
            size = min(len(mono), n - start)
            event[start : start + size, k] = mono[:size] * (rng.uniform(0.6, 1.5) if k else 1.0)
        audible = np.max(abs(event), axis=1) > 0.04 * np.max(abs(event))
        event *= 10 ** (snr / 20) * np.sqrt(np.mean(x[audible] ** 2) / np.mean(event[audible] ** 2))
        mix = np.ascontiguousarray(x + event, dtype=np.float32)
        return name, mix, onset, audible, event

    return (negative if phase == "hour" else scene), reference


def synthetic(phase):
    assert phase in ("hour", "generated")
    function, ref = constructed(c.ROOT / "world", phase)
    source = hashlib.sha256()
    if phase == "hour":
        whole = np.empty(RATE * 3600, dtype="<f4")
        for i, row in enumerate(whole.reshape(600, -1)):
            original = np.ascontiguousarray(function(i), dtype="<f4")
            source.update(original)
            row[:] = original.mean(1)
        assert source.hexdigest() == ref["sha256"]
        yield 1, whole
        return
    metadata = []
    for kind in ["wail", "yelp", "hilo", "T3", "T4"]:
        for snr in np.linspace(-10, 10, 100):
            name, mix, onset, _, _ = function(kind, snr)
            source.update(mix)
            metadata.append({"kind": kind, "name": name, "onset": onset})
            yield len(metadata), mix.mean(1)
    assert source.hexdigest() == ref["input_sha256"]
    c.lock(c.OUT / phase / "onsets.json", metadata)
