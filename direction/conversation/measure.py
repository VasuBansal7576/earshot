"""Capture the prespecified speech-in-front trial. Only the interactive development guest."""

import argparse
import contextlib
import gzip
import json
import signal
import subprocess
import sys
import time

import cases as c
import guest_pair as g
import numpy as np
import soundfile as sf

sys.path[:0] = [str(c.ROOT / p) for p in ("qnx", "bridge", "direction")]
import challenge
import hearing_trial as h
from clips import render
from fader_trial import prepared
from low_delay import audio_network


def block_data(path, record):
    room, rate = sf.read(path / "mix_binaural.wav", dtype="float32")
    assert rate == c.RATE and room.shape == (c.FRAMES, 2) and c.digest(room) == record["input"]
    assert c.digest((path / "stems/target_speech_dry.wav").read_bytes()) == record["dry"]
    return room


def estimates(program, tag, x, app):
    folder = c.OUT / tag
    folder.mkdir(parents=True, exist_ok=True)
    record = folder / "processing.json"
    path = folder / "estimates.npy"
    identity = {"app": app, "room": c.digest(x)}
    if not record.exists():
        front, combined, times = g.infer(program, x)
        if path.exists():
            raise RuntimeError("Incomplete prepared signal retained")
        np.save(path, np.stack((front, combined)), allow_pickle=False)
        c.write_once(
            record,
            dict(
                **identity,
                **times,
                file=c.digest(path.read_bytes()),
                front=c.digest(front),
                combined=c.digest(combined),
            ),
        )
    meta = c.read(record)
    assert all(meta[k] == v for k, v in identity.items())
    assert c.digest(path.read_bytes()) == meta["file"]
    y = np.load(path, allow_pickle=False)
    assert y.shape == (2, c.FRAMES) and y.dtype == "<f4" and np.isfinite(y).all()
    assert np.max(abs(y)) <= 1 and not np.any(y[:, :64])
    tracks = {"front": y[0], "combined": y[1]}
    assert all(c.digest(track) == meta[key] for key, track in tracks.items())
    return meta, tracks


def parity(x, pair):
    a, b, _ = g.reference(x)
    raw = subprocess.check_output(
        ["node", "tests/conversation_voice.cjs"], input=x.tobytes(), timeout=40, cwd=c.ROOT
    )
    wasm = np.frombuffer(raw, dtype="<f4")
    assert wasm.shape == (c.FRAMES,)
    result = {}
    for k, ref in (("front", a), ("combined", b)):
        metrics = challenge.compare(ref, pair[k])
        assert metrics["max_abs"] < 1e-4 and metrics["error"] < metrics["signal"] * 1e-6
        result[k] = metrics
    # The offline player flushes the final 64 frames. The guest mixer
    # consumes a delayed candidate. Compare their exact shared interval.
    browser = challenge.compare(pair["combined"][64:], wasm[:-64])
    assert browser["max_abs"] < 1e-4 and browser["error"] < browser["signal"] * 1e-6
    result["browser"] = browser
    return result


def angle(program, app, limit):
    raw, manifest = challenge.load()
    previous = [
        json.loads(line) for line in (c.FIELD / "direction_trials.jsonl").read_text().splitlines()
    ]
    assert len(previous) == len(raw) == 180
    rows = []
    for i, (track, row, prior) in enumerate(zip(raw, manifest["rows"], previous, strict=True)):
        if limit and i >= limit:
            break
        x = np.ascontiguousarray(track[:, :2], dtype="<f4")
        assert row["seed"] == prior["seed"] == i + 771043
        assert row["sha256"] == prior["data_sha256"]
        tag = "angle-" + str(row["seed"])
        record, pair = estimates(program, tag, x, app)
        assert record["front"] == prior["qnx_sha256"]
        scores = challenge.snr(track[:-64, 2], pair["combined"][64:])
        result = {
            "seed": row["seed"],
            "kind": row["kind"],
            "source": row["sha256"],
            "processing": record,
            "before": prior["before"],
            "front": prior["after"],
            "combined": scores.tolist(),
        }
        if i < 6:
            result["parity"] = parity(x, pair)
        c.write_once(c.OUT / tag / "angle.json", result)
        rows.append(result)
        if i % 10 == 9 or i < 6:
            print(
                i + 1, "/180", row["kind"], "seconds", round(record["request_ns"] / 1e9, 3), flush=True
            )
    return rows


def validate(take, expected):
    saved = c.read(take / "capture.json")
    assert all(saved[k] == v for k, v in expected.items())
    assert c.digest((take / "trace.jsonl.gz").read_bytes()) == saved["trace"]
    x, rate = sf.read(take / "out.wav", dtype="float32")
    assert rate == c.RATE and x.shape == (c.FRAMES, 2) and c.digest(x) == saved["pcm"]
    return saved


def acquire(take, x, candidate, expected):
    before = h.ready()
    assert before["profile"] == "moderate" and before["preset"] == "cafe"
    assert before["g_voice_db"] == 6 and before["g_rest_db"] == -20
    assert not before["tracks"] and not before["horn"]
    offline = expected["arm"] == "fit"
    with h.pause_models(before) if offline else contextlib.nullcontext():
        output, zeros = render(x.tobytes(), None if candidate is None else candidate.tobytes())
        # TCP close precedes the tick that clears streaming. Wait for that
        # tick before pause_models checks the restored workers and idle state.
        deadline = time.monotonic() + 2
        while h.stats()["streaming"]:
            if time.monotonic() >= deadline:
                raise TimeoutError("The guest did not close the recording session")
            time.sleep(0.02)
    after = h.ready()
    assert after["source_sessions"] == before["source_sessions"] + 1
    assert after["source_blocks"] == before["source_blocks"] + c.BLOCKS
    for key in (
        "ai_pid",
        "small_pid",
        "profile",
        "tracks",
        "preset",
        "g_voice_db",
        "g_rest_db",
        "action_serial",
        "trace_lost",
        "tx_drops",
        "invalid_input",
        "horn",
    ):
        assert before[key] == after[key], key
    rows, source = h.trace(before, after, c.BLOCKS)
    assert len({r["session"] for r in rows}) == 1
    result = np.frombuffer(output, dtype="<f4").reshape(c.FRAMES, 2)
    peak = np.max(abs(result.reshape(c.BLOCKS, -1)), axis=1)
    assert np.allclose(peak, [r["peak"] for r in source], rtol=1e-5, atol=1e-8)
    assert zeros == int(np.sum(peak == 0)) and peak.max() <= 10 ** (-6 / 20) + 1e-7
    ladder = np.bincount([r["ladder"] for r in source], minlength=3)
    assert sum(ladder) == c.BLOCKS and (ladder[0] == c.BLOCKS if offline else ladder[2] > 0)
    sf.write(take / "out.wav", result, c.RATE, subtype="FLOAT")
    packed = gzip.compress(
        "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows).encode(),
        compresslevel=2,
        mtime=0,
    )
    c.write_once(take / "trace.jsonl.gz", packed)
    intervals = np.diff([r["finish_ns"] for r in rows])
    meta = dict(
        **expected,
        pcm=c.digest(output),
        trace=c.digest(packed),
        session=rows[0]["session"],
        first_ns=rows[0]["arrival_ns"],
        last_ns=rows[-1]["finish_ns"],
        first_id=rows[0]["id"],
        ladder=ladder.tolist(),
        peak=float(peak.max()),
        zeros=zeros,
        held=len(rows) - c.BLOCKS,
        late=int(np.sum(intervals > 12000000)),
        max_interval_ns=int(max(intervals)),
        warnings=sum(0 < r["safety"] < 6 for r in source),
        missing=sum(r["safety"] == 6 for r in source),
        fit=before["profile"],
        gains=[before["g_voice_db"], before["g_rest_db"]],
    )
    c.write_once(take / "capture.json", meta)


def recording(name, x, arm, pair, identity):
    candidate = pair.get(arm)
    sub = c.OUT / name / arm
    prior = sorted(sub.glob("take-*"))
    errors = []
    for take in prior:
        if (take / "capture.json").exists():
            continue
        failed = take / "interrupted.json"
        errors.append(c.read(failed)["reason"] if failed.is_file() else "interrupted without receipt")
    expected = {
        "scene": name,
        "arm": arm,
        "interrupted": errors,
        "room": c.digest(x),
        "guest": identity["app"],
        "candidate": c.digest(candidate) if candidate is not None else None,
    }
    complete = c.finished(name, arm)
    if complete:
        return validate(complete, expected)
    if len(prior) >= 3:
        raise RuntimeError(f"Inspect incomplete recordings for {name} {arm}")
    take = sub / f"take-{len(prior) + 1}"
    take.mkdir(parents=True)
    try:
        acquire(take, x, candidate, expected)
    except BaseException as exc:
        c.write_once(
            take / "interrupted.json", {"reason": type(exc).__name__, "message": str(exc)[:240]}
        )
        raise
    return validate(take, expected)


def capture(program, app, identity, limit):
    scenes = c.scenes()
    h.configure("moderate", "cafe")
    rows = []
    for i, (name, scene) in enumerate(scenes.items()):
        if limit and i >= limit:
            break
        x = block_data(c.WORLD / name, scene)
        meta, pair = estimates(program, name, x, app)
        takes = []
        for arm in c.order(scene["index"]):
            record = recording(name, x, arm, pair, identity)
            print(
                i + 1,
                "/170",
                name,
                arm,
                "ladder",
                record["ladder"],
                "holds",
                record["held"],
                "warnings",
                record["warnings"],
                flush=True,
            )
            takes.append(record)
        row = dict(**scene, processing=meta, takes=takes)
        c.write_once(c.OUT / name / "room.json", row)
        rows.append(row)
    return rows


def interrupted(*_):
    raise SystemExit("Stopped")


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("stage", choices=("capture", "angle"))
    args.add_argument("--limit", type=int)
    args = args.parse_args()
    if args.limit is not None and args.limit <= 0:
        raise ValueError("Use a positive number")
    if not __debug__:
        raise SystemExit("Assertions required")
    signal.signal(signal.SIGTERM, interrupted)
    assert c.DELAY == h.LATENCY and c.BLOCKS == 1000
    seal = c.read(g.SEAL)
    with audio_network():
        identity = prepared()
        c.write_once(
            c.OUT / "identity.json",
            {"guest": identity, "helper": seal, "plan": c.digest(c.PLAN.read_bytes())},
        )
        try:
            with g.helper() as program:
                if args.stage == "angle":
                    angle(program, seal["app"], args.limit)
                else:
                    capture(program, seal["app"], identity, args.limit)
        finally:
            h.configure("normal", "cafe")


if __name__ == "__main__":
    main()
