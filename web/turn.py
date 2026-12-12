"""Pack the unchanged stereo inputs, isolated references and verified QNX returns."""

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "direction"))
from turn_examples import DEST, LABELS, choices
from turn_results import FIELD, SUMMARY, digest, read, verify

SITE = ROOT / "site"
ASSETS = SITE / "audio/turn"
INDEX = SITE / "listen/turn-data.json"


def wav(x):
    # IEEE float WAV without a creation timestamp. These are the raw samples.
    assert x.ndim == 2 and x.shape[1] == 2 and not len(x) % 96 and np.isfinite(x).all()
    raw = x.astype("<f4", copy=False).tobytes()
    return (
        struct.pack(
            "<4sI4s4sIHHIIHH4sI",
            b"RIFF",
            len(raw) + 36,
            b"WAVE",
            b"fmt ",
            16,
            3,
            2,
            16000,
            128000,
            8,
            32,
            b"data",
            len(raw),
        )
        + raw
    )


def asset(tag, key, x, check):
    data = wav(x)
    path = ASSETS / f"{tag}-{key}.wav"
    if not check and (not path.exists() or path.read_bytes() != data):
        path.write_bytes(data)
    assert path.read_bytes() == data
    y, sr = sf.read(path, dtype="float32")
    assert sr == 16000 and np.array_equal(y, x)
    return {"path": path.relative_to(SITE).as_posix(), "sha256": digest(data)}


def pack(check):
    report, rows = verify()
    captures = read(FIELD / "turn_qnx.json")
    if not check:
        ASSETS.mkdir(parents=True, exist_ok=True)
    entries = []
    for tag, row, key in choices(rows):
        with np.load(DEST / f"{tag}.npz", allow_pickle=False) as items:
            cue, b, target = items["cue"], items["room"], items["target"]
        assert digest(cue.tobytes()) == row["first"]["room"] and digest(b.tobytes()) == row[key]["room"]
        room = np.concatenate((cue, b))
        pad = (-len(room)) % 96
        x = np.pad(room, ((0, pad), (0, 0)))
        target = np.repeat(np.pad(target, (0, pad))[:, None], 2, axis=1)
        assert x.shape == target.shape and len(cue) == row["scene"]["first"]["frames"]
        files = {"room": asset(tag, "room", x, check), "target": asset(tag, "target", target, check)}
        meta = captures[tag]
        assert set(meta) == ({"ahead"} if row[key]["picks"]["follow"] is None else {"ahead", "follow"})
        for mode, v in meta.items():
            d = DEST / tag / mode
            assert v == read(d / "meta.json") and v["trace"] == digest((d / "trace.jsonl").read_bytes())
            assert v["room"] == digest(x.tobytes()) and v["delay"] == 174 and v["blocks"] * 96 == len(x)
            assert v["profile"] == "moderate" and v["voice_db"] == 0 and v["room_db"] == -14
            assert v["guest"] == digest((FIELD / "build.json").read_bytes()) and v["trials"] == digest(
                SUMMARY.read_bytes()
            )
            y, sr = sf.read(d / "out.wav", dtype="float32")
            assert y.shape == x.shape and sr == 16000 and digest(y.tobytes()) == v["output"]
            files[mode] = asset(tag, mode, y, check)
        title, description = LABELS[tag]
        scene = row["scene"]
        entries.append(
            {
                "id": tag,
                "seed": scene["seed"],
                "title": title,
                "description": description,
                "rotation": scene["rotation_deg"],
                "angles": scene["first"]["angles_deg"],
                "first": len(cue),
                "blocks": len(x) // 96,
                "files": files,
                "absent": key == "absent",
                "helped": tag == "better",
            }
        )
    result = {"clips": entries, "summary": report["summary"]}
    if not check:
        INDEX.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    assert read(INDEX) == result and set(captures) == {e["id"] for e in entries}
    print("Verified", len(entries), "examples and", sum(len(e["files"]) for e in entries), "exact WAVs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    pack(parser.parse_args().check)
