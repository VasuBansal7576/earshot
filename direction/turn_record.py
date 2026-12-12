"""Send both full recordings to the QNX mixer through its optional candidate port."""

import json
import sys
import time

import numpy as np
import soundfile as sf
from guest import helper, infer
from turn_examples import DEST, ROOT, choices
from turn_pcm import align, pack, prep
from turn_results import FIELD, SUMMARY, digest, verify

sys.path[:0] = [str(ROOT / "qnx"), str(ROOT / "bridge")]
import clips
import follow_clip
import hearing_trial as h
from low_delay import audio_network


def write_view(tag, mode, source, candidate):
    folder = DEST / tag / mode
    n = len(source) // 768
    assert len(source) == n * 768 == len(candidate) * 2
    expected = {
        "blocks": n,
        "room": digest(source),
        "hint": digest(candidate),
        "lane": mode,
        "example": tag,
        "guest": digest((FIELD / "build.json").read_bytes()),
        "trials": digest(SUMMARY.read_bytes()),
        "profile": "moderate",
        "voice_db": 0,
        "room_db": -14,
        "delay": h.LATENCY,
    }
    saved = folder / "meta.json"
    if saved.exists():
        meta = json.loads(saved.read_bytes())
        assert all(meta[k] == v for k, v in expected.items())
        assert digest((folder / "trace.jsonl").read_bytes()) == meta["trace"]
        x, sr = sf.read(folder / "out.wav", dtype="float32")
        assert sr == 16000 and x.shape == (n * 96, 2) and digest(x.tobytes()) == meta["output"]
        return meta
    folder.mkdir(parents=True)
    before = h.ready()
    assert (
        before["profile"] == "moderate"
        and not before["tracks"]
        and before["preset"] == "custom"
        and before["g_voice_db"] == 0
        and before["g_rest_db"] == -14
    )
    raw, zeros = clips.render(source, candidate)
    out = np.frombuffer(raw, dtype="<f4").reshape(n * 96, 2)
    sf.write(folder / "out.wav", out, 16000, subtype="FLOAT")
    time.sleep(0.18)
    after = h.ready()
    for k in (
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
    ):
        assert before[k] == after[k]
    assert after["source_blocks"] - before["source_blocks"] == n
    assert after["source_sessions"] - before["source_sessions"] == 1
    rows, fresh = h.trace(before, after, n)
    trace = folder / "trace.jsonl"
    trace.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
    peak = np.max(abs(out.reshape(n, -1)), axis=1)
    assert np.allclose(peak, [r["peak"] for r in fresh], rtol=1.0e-5, atol=1.0e-8)
    assert max(peak) <= 10 ** (-6 / 20) + 1.0e-7 and zeros == int((peak == 0).sum())
    counts = np.bincount([r["ai_candidate"] for r in fresh], minlength=3)
    assert counts[2] > 0 and sum(counts) == n
    meta = dict(
        **expected,
        output=digest(raw),
        trace=digest(trace.read_bytes()),
        session=fresh[0]["session"],
        candidates=dict(zip(("RAW", "SMALL", "BIG"), counts.tolist(), strict=True)),
        peak=float(max(peak)),
        zero=zeros,
        holds=len(rows) - n,
        late=int((np.diff([r["finish_ns"] for r in rows]) > 12e6).sum()),
        missing=sum(r["safety"] == 6 for r in fresh),
        warning=sum(0 < r["safety"] < 6 for r in fresh),
    )
    h.save(saved, meta)
    return meta


def record():
    _, rows = verify()
    assert not h.verify_build()
    records = {}
    with audio_network():
        h.ready()
        try:
            h.configure("moderate", "cafe")
            h.guest('echo "speech=0 rest=-14" > /dev/earshot/mix')
            for tag, row, key in choices(rows):
                print(tag, row["scene"]["seed"], key, flush=True)
                with np.load(DEST / f"{tag}.npz", allow_pickle=False) as samples:
                    a, b = samples["cue"], samples["room"]
                assert (
                    digest(a.tobytes()) == row["first"]["room"]
                    and digest(b.tobytes()) == row[key]["room"]
                )
                with helper() as program:
                    first = align(a, infer(program, prep(a)))
                    after = align(b, infer(program, prep(b)))
                assert digest(first.tobytes()) == row["first"]["front"]
                assert digest(after.tobytes()) == row[key]["front"]
                source, ahead = pack(a, b, first, after)
                selected = row[key]["picks"]["follow"]
                try:
                    expected = row[key]["choices"][selected]["sha256"] if selected is not None else None
                    raw, hint = follow_clip.estimate((a, b), expected_sha256=expected)
                except clips.Uncertain:
                    assert selected is None
                    hint = None
                else:
                    assert source == raw and selected is not None
                records[tag] = {"ahead": write_view(tag, "ahead", source, ahead)}
                if hint is not None:
                    records[tag]["follow"] = write_view(tag, "follow", source, hint)
                print(tag, {k: v["candidates"] for k, v in records[tag].items()}, flush=True)
        finally:
            h.configure("normal", "cafe")
    h.save(FIELD / "turn_qnx.json", records)


if __name__ == "__main__":
    record()
