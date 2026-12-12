"""Reconcile public stereo comparisons with their preselected trials. No guest required."""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "direction"))
from turn_examples import LABELS, choices
from turn_results import FIELD, SUMMARY, digest, read, valid_sha, verify


def pcm(samples):
    return digest(samples.astype("<f4", copy=False).tobytes())


def confirm(files, tag, key, shape, site):
    item = files[key]
    path = site / "audio/turn" / f"{tag}-{key}.wav"
    assert path.resolve() == path and item == {
        "path": path.relative_to(site).as_posix(),
        "sha256": digest(path.read_bytes()),
    }
    samples, sr = sf.read(path, dtype="float32", always_2d=True)
    assert sr == 16000 and samples.shape == shape and np.isfinite(samples).all()
    assert sf.info(path).subtype == "FLOAT"
    return samples


def player(trials, rows, site, captures):
    data = read(site / "listen/turn-data.json")
    assert data["summary"] == trials["summary"]
    presets = list(choices(rows))
    assert set(captures) == {tag for tag, _, _ in presets}
    count = 0
    for item, (tag, row, view) in zip(data["clips"], presets, strict=True):
        scene = row["scene"]
        first = scene["first"]["frames"]
        end = first + scene[view]["frames"]
        n = (end + 95) // 96
        details = {k: v for k, v in item.items() if k != "files"}
        assert details == {
            "id": tag,
            "seed": scene["seed"],
            "title": LABELS[tag][0],
            "description": LABELS[tag][1],
            "rotation": scene["rotation_deg"],
            "angles": scene["first"]["angles_deg"],
            "first": first,
            "blocks": n,
            "absent": view == "absent",
            "helped": tag == "better",
        }
        names = {"ahead"} if row[view]["picks"]["follow"] is None else {"ahead", "follow"}
        files = item["files"]
        assert set(captures[tag]) == names and set(files) == names | {"target", "room"}
        audio = {k: confirm(files, tag, k, (n * 96, 2), site) for k in files}
        x, y = audio["room"], audio["target"]
        assert pcm(x[:first]) == row["first"]["room"] and pcm(x[first:end]) == row[view]["room"]
        assert not x[end:].any() and not y[end:].any() and np.array_equal(y[:, 0], y[:, 1])
        assert y[:first].any() and bool(y[first:end].any()) == (view == "present")
        for key, v in captures[tag].items():
            assert v["example"] == tag and v["blocks"] == n and v["lane"] == key
            assert v["guest"] == digest((FIELD / "build.json").read_bytes()) and v["trials"] == digest(
                SUMMARY.read_bytes()
            )
            assert v["profile"] == "moderate" and (v["voice_db"], v["room_db"], v["delay"]) == (
                0,
                -14,
                174,
            )
            assert valid_sha(v["trace"]) and valid_sha(v["hint"]) and v["session"] > 0
            assert v["room"] == pcm(x) and v["output"] == pcm(audio[key])
            peak = abs(audio[key].reshape(n, -1)).max(axis=1)
            assert v["peak"] == float(max(peak)) <= 10 ** (-6 / 20) + 1e-7 and v["zero"] == int(
                (peak == 0).sum()
            )
            assert sum(v["candidates"].values()) == n and v["candidates"]["BIG"] > 0
            assert 0 <= v["warning"] + v["missing"] <= n and 0 <= v["late"] < n + v["holds"]
            assert min(v["holds"], v["warning"], v["missing"], *v["candidates"].values()) >= 0
        count += len(audio)
    return count


if __name__ == "__main__":
    summary, scenes = verify()
    total = player(summary, scenes, ROOT / "site", read(FIELD / "turn_qnx.json"))
    print(
        "PASS 160 turns, 320 endings, all choices and",
        total,
        "public WAV files including the QNX samples",
    )
